// 313 Studio shell: connection, project state, and the panels. Panels live in src/ui/.
import { useEffect, useRef, useState } from 'preact/hooks';
import { BoxConnection, serialSupported } from './serial/connection';
import { simUrl } from './serial/simUrl';
import type { BoxMessage, Hand } from './serial/link';
import { saveFiles, type BoxFile } from './serial/rawRepl';
import { setPath, starter, STARTER_MY_BOX } from './project/starter';
import type { Project, SoundRecipe } from './project/types';
import { VirtualBox } from './audio/virtualBox';
import { explain, type FriendlyError } from './errors/friendly';
import { load, loadBig, store, storeBig } from './storage';
import { Connect } from './ui/Connect';
import type { Live } from './ui/LiveBox';
import { PanelView, PANELS, type Panel } from './ui/PanelView';
import { MissionsRail } from './ui/MissionsRail';
import { asView } from './ui/Oled';
import type { AiLogEntry } from './gemini/promptPack';
import { acceptedCount, exportAiLog } from './ai/aiLog';
import { upgradeProject } from './project/upgrade';
import { exportProject, fileNameFor, importProject } from './project/projectFile';
import { lastWorking, remember, type Version } from './project/history';
import { sensorWasUsed, type MissionState } from './missions/missions';
import { downloadText } from './download';
import splashUrl from '../../firmware/CIRCUITPY/splash.bin?url';
import { parseSplash, splashFrameAt, SPLASH_TOTAL_MS, type Splash } from './ui/splash';

const RUN_CHECK_MS = 3000;     // a run counts as "worked" if no error shows up this long after the restart

const virtualBox = new VirtualBox();

export function App() {
  const [conn, setConn] = useState<BoxConnection | null>(null);
  const [virtual, setVirtual] = useState(false);
  const [hello, setHello] = useState<{ engine: string; project: string; addons: string[] } | null>(null);
  const [project, setProject] = useState<Project>(() => upgradeProject(load('project', starter())));
  const [code, setCode] = useState<string>(() => load('my_box', STARTER_MY_BOX));
  const [panel, setPanel] = useState<Panel>('play');
  const [consoleText, setConsoleText] = useState('');
  const [error, setError] = useState<FriendlyError & { traceback: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [live, setLive] = useState<Live>({ lit: [], knobs: [0, 0, 0], tilt: [0, 0], prox: 0, light: 0, last: '', step: -1, keys: [], screen: null, splash: null });
  const [aiLog, setAiLog] = useState<AiLogEntry[]>(() => load('ailog', []));
  const [history, setHistory] = useState<Version[]>([]);
  const historyLoaded = useRef(false);
  const [clips, setClips] = useState<Record<string, Uint8Array>>({});
  const [seen, setSeen] = useState({ pads: [] as number[], knob: false, sensor: false, saved: false, ran: false });
  const projectRef = useRef(project);
  projectRef.current = project;
  const errorCount = useRef(0);
  const [boxNote, setBoxNote] = useState('');
  const splashFile = useRef<Splash | null>(null);
  const splashTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    fetch(splashUrl)
      .then((r) => r.arrayBuffer())
      .then((b) => { splashFile.current = parseSplash(new Uint8Array(b)); })
      .catch(() => { /* no animation file: the picture of the box just skips the boot */ });
    return () => window.clearInterval(splashTimer.current);
  }, []);

  /** Play the boot animation on the picture of the box, the way the box plays it when it starts. */
  function playBoot() {
    const file = splashFile.current;
    window.clearInterval(splashTimer.current);
    if (!file) return;
    const started = performance.now();
    const show = (frame: Uint8Array | null) => setLive((live) => ({ ...live, splash: frame }));
    show(file.frames[0]);
    splashTimer.current = window.setInterval(() => {
      const t = performance.now() - started;
      if (t >= SPLASH_TOTAL_MS) {
        window.clearInterval(splashTimer.current);
        show(null);
      } else {
        show(file.frames[splashFrameAt(file, t)]);
      }
    }, file.msPerFrame);
  }

  useEffect(() => store('project', project), [project]);
  useEffect(() => store('my_box', code), [code]);
  useEffect(() => store('ailog', aiLog), [aiLog]);
  useEffect(() => {
    loadBig<Version[]>('history', []).then((saved) => {
      historyLoaded.current = true;
      setHistory((now) => (now.length ? now : saved));
    });
  }, []);
  useEffect(() => {
    if (historyLoaded.current) storeBig('history', history);
  }, [history]);

  const addLog = (entry: AiLogEntry) => setAiLog((log) => [...log, entry]);
  const mark = (part: Partial<typeof seen>) => setSeen((seen) => ({ ...seen, ...part }));

  function recordOnBox(name: string) {
    setBoxNote('Recording on the box for 2 seconds...');
    conn?.send({ cmd: 'record', name });
  }

  function logSoundIdea(request: string, accepted: boolean) {
    addLog({ at: new Date().toISOString(), kind: 'sound', request, accepted, added: 0, removed: 0 });
  }

  function onPad(message: { n: number; on: boolean }) {
    if (message.on) setSeen((seen) => (seen.pads.includes(message.n) ? seen : { ...seen, pads: [...seen.pads, message.n] }));
    const soundName = projectRef.current.pads[message.n] ?? 'empty';
    setLive((live) => ({
      ...live,
      lit: message.on ? [...live.lit, message.n] : live.lit.filter((n) => n !== message.n),
      last: message.on ? `Pad ${message.n + 1} · ${soundName}` : live.last,
    }));
  }

  function onKey(message: { name: string; on: boolean }) {
    setLive((live) => ({
      ...live,
      keys: message.on ? [...live.keys, message.name] : live.keys.filter((name) => name !== message.name),
      last: message.on ? `${message.name} key` : live.last,
    }));
  }

  /** With no box connected, the picture of the box is the box: its pads, keys and knobs change what the page shows. */
  function virtualHand(hand: Hand) {
    if ('pad' in hand) {
      const sound = projectRef.current.pads[hand.pad];
      setLive((live) => ({
        ...live,
        lit: hand.on ? [...live.lit, hand.pad] : live.lit.filter((n) => n !== hand.pad),
        last: hand.on ? `Pad ${hand.pad + 1} · ${sound ?? 'empty'}` : live.last,
      }));
      if (hand.on && sound) playSound(sound);
    } else if ('key' in hand) onKey({ name: hand.key, on: hand.on });
    else setLive((live) => ({ ...live, knobs: live.knobs.map((v, i) => (i === hand.knob ? hand.v : v)) as Live['knobs'] }));
  }

  function onRecorded(message: Extract<BoxMessage, { recorded: unknown }>) {
    if (message.ok && message.recorded) {
      const clip = `${message.recorded}.wav`;
      addSound(message.recorded, { wave: 'clip', pitch: 220, decay_ms: 1000, volume: 0.8, clip });
      setBoxNote(`Recorded on the box: ${message.recorded}. It is on the box already; Save to box keeps the project.`);
    } else setBoxNote(message.error ?? 'The box could not record.');
  }

  function onGesture(message: { ev: 'swipe' | 'shake' | 'tap'; dir?: string }) {
    mark({ sensor: true });
    const words = { swipe: `Swipe ${message.dir}`, shake: 'Shake', tap: 'Tap' };
    setLive((live) => ({ ...live, last: words[message.ev] }));
  }

  function onSensors(sensors: Extract<BoxMessage, { s: unknown }>['s']) {
    if (sensorWasUsed(sensors)) mark({ sensor: true });
    setLive((live) => ({ ...live, knobs: sensors.knobs, tilt: sensors.tilt, prox: sensors.prox, light: sensors.light }));
  }

  function onBoxError(text: string) {
    errorCount.current++;
    mark({ ran: false });
    setError({ ...explain(text), traceback: text });
    setConsoleText((t) => t + text + '\n');
  }

  function onMessage(m: BoxMessage) {
    if ('hello' in m) {
      setHello({ engine: m.hello.engine, project: m.hello.project, addons: m.hello.addons });
      playBoot();
    }
    else if ('ev' in m && m.ev === 'pad') onPad(m);
    else if ('ev' in m && m.ev === 'key') onKey(m);
    else if ('ev' in m && m.ev === 'knob') mark({ knob: true });
    else if ('ev' in m && (m.ev === 'swipe' || m.ev === 'shake' || m.ev === 'tap')) onGesture(m);
    else if ('recorded' in m) onRecorded(m);
    else if ('s' in m) onSensors(m.s);
    else if ('step' in m) setLive((live) => ({ ...live, step: m.step }));
    else if ('screen' in m) setLive((live) => ({ ...live, screen: asView(m.screen.view) }));
    else if ('err' in m) onBoxError(m.err.text);
    else if ('log' in m) setConsoleText((t) => t + m.log + '\n');
  }

  const simulatorUrl = simUrl(location.search);

  async function connect(open: () => Promise<BoxConnection> = BoxConnection.request) {
    try {
      const c = await open();
      c.onMessage = onMessage;
      c.onConsole = (text) => setConsoleText((t) => (t + text).slice(-20000));
      c.onClose = () => {
        setConn(null);
        setHello(null);
      };
      setConn(c);
      setVirtual(false);
      await c.send({ cmd: 'hello' });
      await c.send({ cmd: 'watch', on: true });
    } catch (e) {
      if ((e as Error).name !== 'NotFoundError') alert((e as Error).message);   // NotFoundError = picker cancelled
    }
  }

  function change(path: string, value: unknown) {
    try {
      setProject((p) => setPath(p, path, value));
      conn?.send({ set: path, v: value });
    } catch (e) {
      console.warn(e);
    }
  }

  function playSound(name: string, where: 'box' | 'here' = conn ? 'box' : 'here') {
    if (where === 'box' && conn) conn.send({ cmd: 'play', sound: name });
    else virtualBox.play(project.sounds[name]);
  }


  async function writeToBox(files: BoxFile[], label: string, effects: { saved?: boolean; ranCode?: boolean }) {
    if (!conn) return;
    setBusy(label);
    setError(null);
    const errorsBefore = errorCount.current;
    try {
      await saveFiles(conn, files);
      setConsoleText((t) => t + `\n--- ${label}: done, box restarting ---\n`);
      mark({ ...(effects.saved ? { saved: true } : {}), ...(effects.ranCode ? { ran: true } : {}) });
      if (effects.ranCode) rememberIfWorked(code, errorsBefore);
    } catch (e) {
      setConsoleText((t) => t + `\n--- ${label} failed: ${(e as Error).message} ---\n`);
    } finally {
      setBusy(null);
      setTimeout(() => conn.send({ cmd: 'watch', on: true }), 2500);
    }
  }

  /** After a run, wait a moment. If no error came back, this version of my_box.py goes in the history. */
  function rememberIfWorked(ranCode: string, errorsBefore: number) {
    setTimeout(() => {
      if (errorCount.current === errorsBefore) setHistory((h) => remember(h, ranCode, new Date().toISOString()));
    }, RUN_CHECK_MS);
  }

  const clipFiles = (): BoxFile[] =>
    Object.entries(clips).map(([name, wav]) => ({ path: `/sounds/${name}.wav`, data: wav }));

  const saveAll = () =>
    writeToBox(
      [...clipFiles(), { path: '/project.json', data: JSON.stringify(project, null, 1) }, { path: '/my_box.py', data: code }],
      'Save to box',
      { saved: true, ranCode: true },
    );
  const runCode = () => writeToBox([{ path: '/my_box.py', data: code }], 'Run', { ranCode: true });

  function addSound(name: string, recipe: SoundRecipe) {
    setProject((p) => ({ ...p, sounds: { ...p.sounds, [name]: recipe } }));
  }

  function importFile(text: string): string | null {
    const result = importProject(text);
    if (!result.ok) return result.message;
    setProject(result.file.project);
    if (result.file.code) setCode(result.file.code);
    setAiLog(result.file.aiLog);
    return null;
  }

  const goBack = () => {
    const version = lastWorking(history);
    if (version) setCode(version.code);
  };

  const missionState: MissionState = {
    project,
    starter: starter(),
    code,
    starterCode: STARTER_MY_BOX,
    padsSeen: seen.pads,
    knobMoved: seen.knob,
    sensorMoved: seen.sensor,
    savedToBox: seen.saved,
    hookRan: seen.ran,
    aiAnswersUsed: acceptedCount(aiLog),
  };

  if (!conn && !virtual) {
    return (
      <Connect
        supported={serialSupported()} onConnect={() => connect()} onVirtual={() => { setVirtual(true); setLive((live) => ({ ...live, knobs: [0.5, 0.5, 0.5] })); }}
        onSimulator={simulatorUrl ? () => connect(() => BoxConnection.simulated(simulatorUrl)) : undefined}
      />
    );
  }

  const lastGood = lastWorking(history);
  const canGoBack = !!lastGood && lastGood.code !== code;

  return (
    <div class="shell">
      <header class="top">
        <div class="brand"><span class="mark"><i /><i /><i /><i /></span>313 STUDIO</div>
        <strong>{project.name}</strong>
        <span class="spacer" />
        {conn ? (
          <span class="pill ok"><span class="dot" />Box connected{hello ? ` · engine ${hello.engine}` : ''}</span>
        ) : (
          <button class="pill off" onClick={() => connect()}><span class="dot" />Virtual box · connect a real one</button>
        )}
        <button class="btn primary" disabled={!conn || !!busy} onClick={saveAll}>{busy ?? 'Save to box'}</button>
      </header>
      <div class="body">
        <nav class="nav" aria-label="Panels">
          {PANELS.map(([id, label]) => (
            <button key={id} aria-current={panel === id ? 'page' : undefined} onClick={() => setPanel(id)}>{label}</button>
          ))}
          <MissionsRail state={missionState} />
        </nav>
        <main>
          <PanelView
            panel={panel} project={project} live={live} code={code} connected={!!conn}
            pluggedAddons={hello?.addons ?? []} boxNote={boxNote} consoleText={consoleText} error={error}
            busy={busy} aiLog={aiLog} canGoBack={canGoBack}
            onChange={change} onPlay={playSound} onCode={setCode} onRun={runCode} onGoBack={goBack}
            onClearError={() => setError(null)} onLog={addLog} onRecordOnBox={recordOnBox}
            onAddSound={addSound} onClip={(name, wav) => setClips((c) => ({ ...c, [name]: wav }))}
            onAskSound={logSoundIdea}
            onBeatTransport={(action) => conn?.send({ cmd: 'beat', action })}
            onHand={conn ? (conn.simulated ? (hand) => conn.send({ hand }) : undefined) : virtualHand}
            onExportProject={() => downloadText(fileNameFor(project), exportProject(project, code, aiLog))}
            onImportProject={importFile}
            onExportAiLog={() => downloadText('ai-log.txt', exportAiLog(project.name, aiLog), 'text/plain')}
          />
        </main>
      </div>
    </div>
  );
}
