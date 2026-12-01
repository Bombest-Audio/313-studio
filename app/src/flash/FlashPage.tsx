// The "Flash a box" page (flash.html): puts the event firmware and the box files on one board with one button.
// For the person preparing the boxes, not for teams, so the student app does not link to it.
// Primary path: PICOBOOT over WebUSB (picoboot.ts, flash.ts). Fallback: copy the UF2 onto the RP2350 drive.
import { useEffect, useRef, useState } from 'preact/hooks';
import { BoxConnection, serialSupported } from '../serial/connection';
import { readFacts, restartIntoFlashMode, type BoxFacts } from './boxSerial';
import { checkBootDrive } from './bootDrive';
import { flashRanges as flashBoard, VerifyError, type FlashStep } from './flash';
import {
  BOARD_FOR, checkPickedFile, deviceKind, downloadImage, entryFor, FileProblem, imagePages, loadIndex, MAX_UF2_BYTES,
  type FirmwareEntry, type Model,
} from './firmware';
import { Picoboot, PicobootError, RASPBERRY_PI_VID } from './picoboot';
import { flashRanges, Uf2Error, type FlashRange } from './uf2';

type Phase = 'idle' | 'waiting' | 'found' | 'checking' | 'flashing' | 'restarting' | 'done' | 'copied' | 'failed';

interface Problem {
  what: string;
  next: string;
}

const STEPS: [Phase, string][] = [
  ['waiting', 'Waiting for board'],
  ['found', 'Board found'],
  ['checking', 'Checking file'],
  ['flashing', 'Flashing'],
  ['restarting', 'Restarting'],
  ['done', 'Done'],
];

const STEP_WORDS: Record<FlashStep, string> = { erase: 'erasing', write: 'writing', verify: 'checking', restart: 'restarting' };

function order(phase: Phase): number {
  return STEPS.findIndex(([p]) => p === phase);
}

function claimHelp(): string {
  const ua = navigator.userAgent;
  if (/Windows/.test(ua)) return 'Windows did not hand the board to Chrome. Use "Copy to the RP2350 drive" below.';
  if (/CrOS/.test(ua)) return 'ChromeOS did not hand the board to Chrome. Unplug it, plug it in with BOOTSEL held, and try again. If it fails again, use "Copy to the RP2350 drive" below.';
  if (/Linux/.test(ua)) return 'Linux needs a udev rule before Chrome may use the board (see docs/flashing.md). Or use "Copy to the RP2350 drive" below.';
  return 'Unplug the board, plug it in with BOOTSEL held, and try again. Close any other tab or program using the board first.';
}

export function FlashPage() {
  const [model, setModel] = useState<Model | null>(null);
  const [phase, setPhase] = useState<Phase>('idle');
  const [step, setStep] = useState<FlashStep>('erase');
  const [fraction, setFraction] = useState(0);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [note, setNote] = useState('');
  const [boardName, setBoardName] = useState('');
  const [facts, setFacts] = useState<BoxFacts | null>(null);
  const [index, setIndex] = useState<FirmwareEntry[] | null | undefined>(undefined);
  const [picked, setPicked] = useState<{ bytes: Uint8Array; sha: string } | null>(null);
  const [count, setCount] = useState(0);
  const [active, setActive] = useState(false);
  const activeRef = useRef(false);
  const images = useRef(new Map<string, Uint8Array>());
  const busy = active;

  useEffect(() => {
    void loadIndex().then(setIndex);
  }, []);

  const entry = model && index ? entryFor(index, model) : null;
  const ready = !!model && index !== undefined && (!!entry || !!picked);

  async function run(action: () => Promise<void>) {
    if (activeRef.current) return;
    activeRef.current = true;
    setActive(true);
    try {
      await action();
    } finally {
      activeRef.current = false;
      setActive(false);
    }
  }

  function chooseModel(choice: Model) {
    if (activeRef.current || model === choice) return;
    setModel(choice);
    setPicked(null);
    setFacts(null);
    setNote('');
    setProblem(null);
    setPhase('idle');
  }

  function fail(what: string, next: string) {
    setProblem({ what, next });
    setPhase('failed');
  }

  /** The image for the chosen board: the picked file, or the site's file, downloaded once and checked. */
  async function image(): Promise<Uint8Array> {
    if (!model) throw new FileProblem('Pick the board first.');
    if (picked) {
      if (entry && picked.sha !== entry.sha256) throw new FileProblem('The picked file does not match this release.');
      return picked.bytes;
    }
    if (!entry) throw new FileProblem('This site has no firmware for this board. Pick the .uf2 file from the release below.');
    const have = images.current.get(entry.sha256);
    if (have) return have;
    const bytes = await downloadImage(entry);
    images.current.set(entry.sha256, bytes);
    return bytes;
  }

  async function flashOne() {
    setProblem(null);
    setNote('');
    setFacts(null);
    setFraction(0);
    setBoardName('');
    if (!navigator.usb) {
      fail('This browser cannot reach USB boards.', 'Use Chrome, or use "Copy to the RP2350 drive" below.');
      return;
    }
    setPhase('waiting');
    let device: USBDevice;
    try {
      device = await navigator.usb.requestDevice({ filters: [{ vendorId: RASPBERRY_PI_VID }] });
    } catch {
      setPhase('idle');
      setNote('No board picked. Hold BOOTSEL, plug the board in, then press the button and pick "RP2350 Boot".');
      return;
    }
    const kind = deviceKind(device);
    if (kind === 'rp2040-boot') {
      fail('This is an RP2040 board (Pico, Pico H, Pico W or Pico WH). It cannot run this firmware.', 'Set it aside and use a board whose chip says RP2350.');
      return;
    }
    if (kind !== 'rp2350-boot') {
      fail('This board is not in flash mode.', 'If it is a running box, press "Restart a running box into flash mode". Otherwise hold BOOTSEL while you plug it in.');
      return;
    }
    setBoardName(device.serialNumber ? `RP2350, chip ${device.serialNumber}` : 'RP2350');
    setPhase('found');

    setPhase('checking');
    let ranges: FlashRange[];
    try {
      if (!model) throw new FileProblem('Pick the board first.');
      ranges = flashRanges(imagePages(await image(), model));
    } catch (error) {
      if (error instanceof FileProblem || error instanceof Uf2Error) fail(error.message, 'Nothing was written to the board.');
      else fail(`The file check stopped: ${String(error)}`, 'Nothing was written to the board. Press the button again.');
      return;
    }

    let boot: Picoboot;
    try {
      boot = await Picoboot.connect(device);
    } catch (error) {
      fail(error instanceof PicobootError ? error.message : `Could not open the board: ${String(error)}`, claimHelp());
      return;
    }
    setPhase('flashing');
    try {
      await flashBoard(boot, ranges, (s, f) => {
        setStep(s);
        setFraction(f);
        if (s === 'restart') setPhase('restarting');
      });
    } catch (error) {
      const what = error instanceof VerifyError ? error.message : error instanceof PicobootError ? error.message : `The flash stopped: ${String(error)}`;
      fail(what, 'Keep the board plugged in, hold BOOTSEL if it restarted, and press the button again. A board can be flashed again any time.');
      return;
    } finally {
      await boot.release();
    }
    setCount((n) => n + 1);
    setPhase('done');
  }

  async function restartRunningBox() {
    setProblem(null);
    setNote('');
    if (!serialSupported()) {
      fail('This browser has no Web Serial.', 'Use Chrome, or hold BOOTSEL while you plug the board in.');
      return;
    }
    let conn: BoxConnection;
    try {
      conn = await BoxConnection.request();
    } catch {
      setNote('No box picked. Pick "313 Box" in Chrome\'s list.');
      return;
    }
    try {
      await restartIntoFlashMode(conn);
      setPhase('idle');
      setNote('The box is restarting into flash mode. Wait 3 seconds, then press "Flash this board" and pick "RP2350 Boot".');
    } catch (error) {
      fail(`The box did not answer: ${error instanceof Error ? error.message : String(error)}`, 'Unplug it, hold BOOTSEL while you plug it in, then press "Flash this board".');
    }
  }

  async function checkBox() {
    setNote('');
    setFacts(null);
    let conn: BoxConnection;
    try {
      conn = await BoxConnection.request();
    } catch {
      setNote('No box picked. Pick "313 Box" in Chrome\'s list.');
      return;
    }
    try {
      setFacts(await readFacts(conn));
    } catch (error) {
      setNote(`The box did not answer: ${error instanceof Error ? error.message : String(error)}. Wait until the screen shows the pad grid and check again.`);
    } finally {
      await conn.close();
    }
  }

  async function copyToDrive() {
    setPhase('idle');
    setFacts(null);
    setProblem(null);
    setNote('');
    if (!window.showDirectoryPicker) {
      setNote('This browser cannot write to drives. Use "Download the file" and drag it onto the RP2350 drive.');
      return;
    }
    let dir: FileSystemDirectoryHandle;
    try {
      // The browser requires the click's activation, so open the picker before any download.
      dir = await window.showDirectoryPicker({ mode: 'readwrite', id: 'rp2350' });
    } catch {
      setNote('No drive opened. If Chrome blocks the boot drive, download the file and copy it with your file manager.');
      return;
    }
    let bytes: Uint8Array;
    try {
      await checkBootDrive(dir);
      if (!model) throw new FileProblem('Pick the board first.');
      bytes = await image();
      imagePages(bytes, model);
    } catch (error) {
      fail(error instanceof Error ? error.message : 'The drive or image could not be checked.', 'Nothing was written to the board.');
      return;
    }
    setBoardName('');
    setFacts(null);
    setPhase('flashing');
    setStep('write');
    setFraction(0);
    let writer: FileSystemWritableFileStream | undefined;
    try {
      const file = await dir.getFileHandle('313box.uf2', { create: true });
      writer = await file.createWritable();
      await writer.write(bytes as Uint8Array<ArrayBuffer>);
      await writer.close();
    } catch {
      await writer?.abort().catch(() => undefined);
      fail('The browser could not confirm the file was copied.', 'If the box restarted, check its firmware. Otherwise, use your file manager to copy the release file.');
      return;
    }
    setFraction(1);
    setPhase('copied');
    setNote('The file copy finished. Use “Check the box” after it restarts to read its firmware versions.');
  }

  async function pickFile(file: File) {
    if (!model) return;
    setPhase('idle');
    setFacts(null);
    setProblem(null);
    try {
      if (file.size > MAX_UF2_BYTES) throw new FileProblem('This file is too large for a 313 Box.');
      const bytes = new Uint8Array(await file.arrayBuffer());
      imagePages(bytes, model);
      const sha = await checkPickedFile(file.name, bytes, model, index ?? null);
      setPicked({ bytes, sha });
      setNote(`Using ${file.name}, sha256 ${sha.slice(0, 16)}... Check it against the release manifest.`);
    } catch (error) {
      setPicked(null);
      setNote(error instanceof Error ? error.message : String(error));
    }
  }

  const pct = Math.round(fraction * 100);
  const at = order(phase === 'copied' ? 'flashing' : phase);
  const expected = model ? BOARD_FOR[model] : '';

  return (
    <main class="flashpage">
      <div class="brand"><span class="mark"><i /><i /><i /><i /></span>313 STUDIO</div>
      <h1>Flash a box</h1>
      <p class="hint">
        Flashing replaces the firmware and files on CIRCUITPY. Back up any project and code you want to keep.
        Use Chrome and connect one board at a time.
      </p>

      <section aria-labelledby="which">
        <h2 id="which">1. Which board?</h2>
        <p class="hint">Look at the board. A Pico 2 W has a small silver metal can on it (the radio). A Pico 2 has none.</p>
        <div class="row">
          <button class="choice" aria-pressed={model === 'pico2'} disabled={busy} onClick={() => chooseModel('pico2')}>
            <b>Pico 2</b><span class="hint">No metal can. Also the RP2350-Plus.</span>
          </button>
          <button class="choice" aria-pressed={model === 'pico2w'} disabled={busy} onClick={() => chooseModel('pico2w')}>
            <b>Pico 2 W</b><span class="hint">Has the silver metal can.</span>
          </button>
        </div>
      </section>

      <section aria-labelledby="mode">
        <h2 id="mode">2. Put it in flash mode</h2>
        <p class="hint">Hold the white BOOTSEL button, plug the board in, then let go.</p>
        <p class="hint">A box that already runs the event firmware needs no button:</p>
        <div class="row">
          <button class="btn" disabled={busy} onClick={() => void run(restartRunningBox)}>Restart a running box into flash mode</button>
        </div>
      </section>

      <section aria-labelledby="go">
        <h2 id="go">3. Flash</h2>
        <button class="btn primary big" disabled={busy || !ready} onClick={() => void run(flashOne)}>
          {phase === 'done' ? 'Flash the next board' : 'Flash this board'}
        </button>
        {!model && <p class="hint">Pick the board first.</p>}
        {model && index === null && !picked && (
          <p class="hint">This site has no firmware files yet. Pick the .uf2 file from the release under "Other ways".</p>
        )}
        {model && index && !entry && <p class="hint">This site has no firmware for this board.</p>}
        <p class="hint">Chrome shows a list: pick <b>RP2350 Boot</b>, then <b>Connect</b>.</p>

        <ol class="flashsteps" aria-label="Progress">
          {STEPS.map(([p, words], i) => (
            <li key={p} class={i < at ? 'past' : i === at ? 'now' : ''} aria-current={i === at ? 'step' : undefined}>
              {p === 'flashing' && phase === 'flashing' ? `Flashing ${pct}% (${STEP_WORDS[step]})` : p === 'found' && boardName && i <= at ? `Board found: ${boardName}` : words}
            </li>
          ))}
        </ol>
        {(phase === 'flashing' || phase === 'restarting' || phase === 'done' || phase === 'copied') && (
          <progress max={100} value={pct} aria-label="Flash progress">{pct}%</progress>
        )}
        <p role="status" class="hint">{note}</p>

        {phase === 'failed' && problem && (
          <div class="errcard" role="alert">
            <strong>STOPPED</strong>
            <span>{problem.what}</span>
            <span>{problem.next}</span>
          </div>
        )}

        {(phase === 'done' || phase === 'copied') && (
          <div class="donecard">
            <p>
              <b>{phase === 'done' ? 'Flash verified.' : 'File copied.'}</b>{' '}
              {phase === 'done' && count > 1 ? `${count} boards verified in this tab. ` : ''}
              Label and log the board after checking it (sections 7 and 8 of the flashing runbook).
            </p>
            <p class="hint">To be sure, wait for the box to start, then check it. A bare board has no screen: wait 10 seconds.</p>
          </div>
        )}
        <button class="btn" disabled={busy} onClick={() => void run(checkBox)}>Check the box</button>
        {facts && (
          <p class={expected && facts.board !== expected ? 'bad' : ''}>
            {expected && facts.board !== expected ? 'Unexpected firmware board ID: ' : ''}
            board {facts.board}, engine {facts.engine}, CircuitPython {facts.circuitpython}.
          </p>
        )}
      </section>

      <details>
        <summary>Other ways</summary>
        <p class="hint">If Chrome cannot use the board directly (often on Windows), copy the file onto the RP2350 drive instead.</p>
        <div class="row">
          <button class="btn" disabled={busy || !ready} onClick={() => void run(copyToDrive)}>Copy to the RP2350 drive</button>
          {entry && <a class="btn linkbtn" href={`firmware/${entry.file}`} download>Download the file</a>}
        </div>
        <label class="hint">
          Use a combined -full.uf2 file from this computer:{' '}
          <input type="file" accept=".uf2" disabled={busy || !model || index === undefined} onChange={(e) => {
            const file = e.currentTarget.files?.[0];
            e.currentTarget.value = '';
            if (file) void run(() => pickFile(file));
          }} />
        </label>
        {entry && <p class="hint mono">{entry.file}<br />sha256 {entry.sha256}</p>}
      </details>
    </main>
  );
}
