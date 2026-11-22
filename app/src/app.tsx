// 313 Studio shell: connection, project state, and the panels. Panels live in src/ui/.
import { useEffect, useRef, useState } from 'preact/hooks';
import { BoxConnection, serialSupported } from './serial/connection';
import { simUrl } from './serial/simUrl';
import type { BoxMessage, Hand } from './serial/link';
import { saveFiles, type BoxFile } from './serial/rawRepl';
import { setPath, starter, STARTER_MY_BOX, STARTING_CODE, toolkitProject } from './project/starter';
import type { Project, SoundRecipe } from './project/types';
import { briefOf, type Brief } from './project/brief';
import { VirtualBox } from './audio/virtualBox';
import { explain, type FriendlyError } from './errors/friendly';
import { Connect } from './ui/Connect';
import { IDLE_LIVE, withKey, withKnob, withPad, type Live } from './ui/live';
import { PanelView, PANELS, type Panel } from './ui/PanelView';
import { EMPTY_DRAFT, type HelperDraft } from './ai/helperDraft';
import { MissionsRail } from './ui/MissionsRail';
import { asView } from './ui/oledView';
import type { AiLogEntry } from './ai/promptPack';
import { adoptFromBox, withBoxBeat } from './project/adopt';
import { acceptedCount, exportAiLog, readAiLog } from './ai/aiLog';
import { upgradeProject } from './project/upgrade';
import { exportProject, fileNameFor, importProject, missingClips } from './project/projectFile';
import { lastWorking, remember, type Version } from './project/history';
import { earnedIds, sensorWasUsed, type MissionState } from './missions/missions';
import { downloadText } from './download';
import { useBootSplash } from './state/useBootSplash';
import { useStored, useStoredBig } from './state/useStored';

const RUN_CHECK_MS = 3000;     // a run counts as "worked" if no error shows up this long after the restart

const virtualBox = new VirtualBox();

export function App() {
  const [conn, setConn] = useState<BoxConnection | null>(null);
  const [virtual, setVirtual] = useState(false);
  const [hello, setHello] = useState<{ engine: string; project: string; addons: string[] } | null>(null);
  const [project, setProject] = useStored<Project>('project', starter, upgradeProject);
  const [code, setCode] = useStored<string>('my_box', () => STARTER_MY_BOX);
  const [panel, setPanel] = useState<Panel>('play');
  const [consoleText, setConsoleText] = useState('');
  const [error, setError] = useState<FriendlyError & { traceback: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [live, setLive] = useState<Live>(IDLE_LIVE);
  const [aiLog, setAiLog] = useStored<AiLogEntry[]>('ailog', () => [], readAiLog);
  const [earned, setEarned] = useStored<number[]>('missions_earned', () => [], fixEarned);
  // The helper's text and answers live here, not in the Code and Sounds panels, so opening another panel loses nothing
  // and an ask that finishes while its panel is closed still lands.
  const [aiDraft, setAiDraft] = useState<HelperDraft>(EMPTY_DRAFT);
  const [soundDraft, setSoundDraft] = useState<HelperDraft>(EMPTY_DRAFT);
  const [history, setHistory] = useStoredBig<Version[]>('history', []);
  const [clips, setClips] = useState<Record<string, Uint8Array>>({});
  const [seen, setSeen] = useState({ pads: [] as number[], knob: false, sensor: false, saved: false, ran: false });
  const projectRef = useRef(project);
  projectRef.current = project;
  const errorCount = useRef(0);
  const connRef = useRef<BoxConnection | null>(null);      // box messages arrive through a handler made at connect time, so it reads the connection here
  const sentSets = useRef<Record<string, number>>({});       // paths this page sent that the box has not answered yet; an ack for anything else is ignored
  const dumpWaiter = useRef<((boxProject: unknown) => void) | null>(null);   // Save to box waits here for the box's project
  const refusedPaths = useRef<string[]>([]);               // sets the box refused, waiting for its project to copy the real values from
  const [boxNote, setBoxNote] = useState('');
  const playBoot = useBootSplash((frame) => setLive((live) => ({ ...live, splash: frame })));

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
    const sound = projectRef.current.pads[message.n];
    setLive((live) => withPad(live, message.n, message.on, sound));
  }

  function onKey(message: { name: string; on: boolean }) {
    setLive((live) => withKey(live, message.name, message.on));
  }

  /** With no box connected, the picture of the box is the box: its pads, keys and knobs change what the page shows. */
  function virtualHand(hand: Hand) {
    if ('pad' in hand) {
      const sound = projectRef.current.pads[hand.pad];
      setLive((live) => withPad(live, hand.pad, hand.on, sound));
      if (hand.on && sound) playSound(sound);
    } else if ('key' in hand) onKey({ name: hand.key, on: hand.on });
    else setLive((live) => withKnob(live, hand.knob, hand.v));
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

  function onAck(m: Extract<BoxMessage, { ack: string }>) {
    if (typeof m.ack !== 'string' || !(sentSets.current[m.ack] > 0)) return;     // only answers to what we asked
    sentSets.current[m.ack]--;
    if (m.ok) return;
    setBoxNote(`The box did not take that change (${m.ack}): ${m.error ?? 'refused'}. The page now shows what the box has.`);
    refusedPaths.current.push(m.ack);
    connRef.current?.send({ cmd: 'dump' });
  }

  function onBoxProject(boxProject: unknown) {
    dumpWaiter.current?.(boxProject);
    dumpWaiter.current = null;
    const paths = refusedPaths.current;
    refusedPaths.current = [];
    if (paths.length) setProject((p) => paths.reduce((next, path) => adoptFromBox(next, path, boxProject), p));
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
    else if ('ack' in m) onAck(m);
    else if ('project' in m) onBoxProject(m.project);
    else if ('s' in m) onSensors(m.s);
    else if ('step' in m) setLive((live) => ({ ...live, step: m.step }));
    else if ('screen' in m) setLive((live) => ({ ...live, screen: asView((m.screen as { view?: unknown } | null)?.view) ?? live.screen }));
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
        connRef.current = null;
        refusedPaths.current = [];
        sentSets.current = {};
        setConn(null);
        setHello(null);
        setLive((live) => ({ ...live, screen: null, step: -1 }));   // the box is gone: drop its last screen
      };
      connRef.current = c;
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
      if (conn) sentSets.current[path] = (sentSets.current[path] ?? 0) + 1;
      conn?.send({ set: path, v: value });
    } catch (e) {
      console.warn(e);
    }
  }

  /** The brief is app data, so it is not sent to the box on every key press: Save to box carries it. */
  function changeBrief(brief: Brief) {
    setProject((p) => ({ ...p, brief }));
  }

  /** The sixth starting point. It replaces the project and code here, so it asks first. The card and pitch stay. */
  function startFromNothing() {
    const ok = confirm('This replaces your project and code on this Chromebook. Back to last working still has your code. Export your project first if you want to keep it.');
    if (!ok) return;
    replacedProject.current = true;
    setProject((p) => ({ ...toolkitProject(), brief: { ...briefOf(p), picked: true } }));
    setCode(STARTING_CODE.toolkit);
  }

  function playSound(name: string, where: 'box' | 'here' = conn ? 'box' : 'here') {
    if (where === 'box' && conn) conn.send({ cmd: 'play', sound: name });
    else virtualBox.play(project.sounds[name]);
  }

  /** True when the files reached the box. */
  async function writeToBox(files: BoxFile[], label: string, effects: { saved?: boolean; ranCode?: boolean }): Promise<boolean> {
    if (!conn) return false;
    setBusy(label);
    setError(null);
    const errorsBefore = errorCount.current;
    try {
      await saveFiles(conn, files);
      setConsoleText((t) => t + `\n--- ${label}: done, box restarting ---\n`);
      mark({ ...(effects.saved ? { saved: true } : {}), ...(effects.ranCode ? { ran: true } : {}) });
      if (effects.ranCode) rememberIfWorked(code, errorsBefore);
      return true;
    } catch (e) {
      setConsoleText((t) => t + `\n--- ${label} failed: ${(e as Error).message} ---\n`);
      return false;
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

  /** Edits made on the box (steps, LIVE takes, new patterns, chains) exist only there until the box is asked.
   *  Ask for its project and take its beat, or Save to box would write the page's older beat over them. */
  // True after the app replaced the whole project (start from nothing, import) until the next Save to box: the box
  // still holds the old project then, so its beat must not be copied back.
  const replacedProject = useRef(false);

  async function projectWithBoxBeat(p: Project): Promise<Project> {
    if (!conn) return p;
    if (replacedProject.current) return withBoxBeat(p, null, true);
    const reply = new Promise<unknown>((resolve) => {
      dumpWaiter.current = resolve;
      setTimeout(() => resolve(null), 1500);
    });
    await conn.send({ cmd: 'dump' });
    const boxProject = await reply;
    dumpWaiter.current = null;
    return withBoxBeat(p, boxProject, false);
  }

  async function saveAll() {
    const saved = await projectWithBoxBeat(projectRef.current);
    setProject(saved);
    const ok = await writeToBox(
      [...clipFiles(), { path: '/project.json', data: JSON.stringify(saved, null, 1) }, { path: '/my_box.py', data: code }],
      'Save to box',
      { saved: true, ranCode: true },
    );
    if (ok) replacedProject.current = false;
  }
  const runCode = () => writeToBox([{ path: '/my_box.py', data: code }], 'Run', { ranCode: true });

  function addSound(name: string, recipe: SoundRecipe) {
    setProject((p) => ({ ...p, sounds: { ...p.sounds, [name]: recipe } }));
  }

  /** Download the project file. Returns a note when a recorded sound's audio is not in this app, so not in the file. */
  function exportFile(): string | null {
    downloadText(fileNameFor(project), exportProject(project, code, aiLog, clips));
    const missing = missingClips(project, clips);
    if (!missing.length) return null;
    return `Saved. The audio for ${missing.join(', ')} is only on the box, so it is not in this file. Record it again here to keep it.`;
  }

  function importFile(text: string): string | null {
    const result = importProject(text);
    if (!result.ok) return result.message;
    replacedProject.current = true;
    setProject(result.file.project);
    setClips(result.clips);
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
  // A mission ticks once and stays ticked on this Chromebook, even if a later change (like a new starting point)
  // would make its check false again.
  const earnedNow = earnedIds(missionState, earned);
  useEffect(() => {
    if (earnedNow.length !== earned.length) setEarned(earnedNow);
  }, [earnedNow.join()]);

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
        <nav class="nav" aria-label="Pages">
          {PANELS.map(([id, label]) => (
            <button key={id} aria-current={panel === id ? 'page' : undefined} onClick={() => setPanel(id)}>{label}</button>
          ))}
          <a class="nav-link" href="/lessons/index.html" target="_blank" rel="noopener">Lessons (opens a new tab)</a>
          <MissionsRail state={missionState} earned={earnedNow} />
        </nav>
        <main>
          <PanelView
            panel={panel} project={project} live={live} code={code} connected={!!conn}
            pluggedAddons={hello?.addons ?? []} boxNote={boxNote} consoleText={consoleText} error={error}
            busy={busy} aiLog={aiLog} aiDraft={aiDraft} canGoBack={canGoBack}
            earned={earnedNow} onStartFromNothing={startFromNothing}
            onChange={change} onBrief={changeBrief} onPlay={playSound} onCode={setCode} onRun={runCode} onGoBack={goBack}
            onClearError={() => setError(null)} onLog={addLog} onRecordOnBox={recordOnBox}
            onAiDraft={(change) => setAiDraft((d) => ({ ...d, ...change }))}
            soundDraft={soundDraft}
            onSoundDraft={(change) => setSoundDraft((d) => ({ ...d, ...change }))}
            onAddSound={addSound} onClip={(name, wav) => setClips((c) => ({ ...c, [name]: wav }))}
            onAskSound={logSoundIdea}
            onBeatTransport={(action) => conn?.send({ cmd: 'beat', action })}
            onHand={conn ? (conn.simulated ? (hand) => conn.send({ hand }) : undefined) : virtualHand}
            onExportProject={exportFile}
            onImportProject={importFile}
            onExportAiLog={() => downloadText('ai-log.txt', exportAiLog(project.name, aiLog), 'text/plain')}
          />
        </main>
      </div>
    </div>
  );
}

/** A stored earned list from any version: whole mission numbers only. */
function fixEarned(stored: unknown): number[] {
  return Array.isArray(stored) ? stored.filter((n): n is number => Number.isInteger(n) && n >= 1 && n <= 7) : [];
}
