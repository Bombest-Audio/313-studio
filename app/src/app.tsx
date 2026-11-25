// 313 Studio shell: connection, project state, and the panels. Panels live in src/ui/.
import { useEffect, useRef, useState } from 'preact/hooks';
import { BoxConnection, serialSupported } from './serial/connection';
import { simUrl } from './serial/simUrl';
import { helloSensors, type BoxMessage, type Hand } from './serial/link';
import type { Sensor } from './project/sensors';
import { saveFiles, type BoxFile } from './serial/rawRepl';
import { chooseStartingPoint, setPath, starter, starterCodeFor, starterFor, STARTER_MY_BOX } from './project/starter';
import { shownBox, shownName } from './project/boxes';
import { engineIsOld, isOtherTeams, OLD_ENGINE_NOTE, saveNote } from './project/boxWork';
import type { Project, SoundRecipe } from './project/types';
import { briefOf, newTeamId, withTeam, type Brief } from './project/brief';
import { VirtualBox } from './audio/virtualBox';
import { explain, type FriendlyError } from './errors/friendly';
import { Connect } from './ui/Connect';
import { IDLE_LIVE, withKey, withKnob, withPad, type Live } from './ui/live';
import { PanelView, PANELS, type Panel } from './ui/PanelView';
import { EMPTY_CHAT, EMPTY_CODE_CHAT, type ChatDraft, type CodeChatDraft } from './ai/chatDraft';
import { MissionsRail } from './ui/MissionsRail';
import { asView } from './ui/oledView';
import type { AiLogEntry } from './ai/promptPack';
import { adoptFromBox, keepNewRows, waitsForSave, withBoxBeat, withNewPatterns } from './project/adopt';
import { acceptedCount, exportAiLog, markUsed, readAiLog, type UsedAnswer } from './ai/aiLog';
import { upgradeProject } from './project/upgrade';
import { exportProject, fileNameFor, importProject, missingClips } from './project/projectFile';
import { lastWorking, remember, type Version } from './project/history';
import { demoDetails, earnedIds, sensorWasUsed, teamSoundOnPad, type MissionState } from './missions/missions';
import { downloadText } from './download';
import { useBootSplash } from './state/useBootSplash';
import { useStored, useStoredBig } from './state/useStored';
import { useClips } from './state/useClips';
import { load, store } from './storage';
import { hitOf } from './sim/heard';
import type { BoxDisk } from './sim/messages';
import { openPretendBox, PRETEND_WORKS } from './sim/pretendBox';
import { STUCK_MS } from './sim/workerWire';

const RUN_CHECK_MS = 3000;     // a run counts as "worked" if no error shows up this long after the restart

const virtualBox = new VirtualBox();

export function App() {
  const [conn, setConn] = useState<BoxConnection | null>(null);
  const [virtual, setVirtual] = useState(false);           // the simple virtual box, for when the pretend one can't load
  const [virtualNote, setVirtualNote] = useState('');
  const [starting, setStarting] = useState(false);         // the pretend box is loading
  const [hello, setHello] = useState<{ engine: string; project: string; addons: string[]; sensors: Sensor[] | null } | null>(null);
  const [project, setProject] = useStored<Project>('project', starter, upgradeProject);
  const [code, setCode] = useStored<string>('my_box', () => STARTER_MY_BOX);
  const [panel, setPanel] = useState<Panel>('play');
  const [consoleText, setConsoleText] = useState('');
  const [error, setError] = useState<FriendlyError & { traceback: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const writing = useRef(false);
  const [writeError, setWriteError] = useState<string | null>(null);
  const writeGeneration = useRef(0);
  const [lastSavedDemo, setLastSavedDemo] = useState<string | null>(null);
  const [verifiedCode, setVerifiedCode] = useState<string | null>(null);
  const [replacementOnLoad] = useState(() => load<unknown>('project_replaced', false) === true);
  const replacedProject = useRef(replacementOnLoad);
  const [replaced, setReplaced] = useState(replacementOnLoad);   // the same, for what the page shows
  const [otherTeam, setOtherTeam] = useState(false);             // the connected box holds another team's work
  const otherTeamRef = useRef(false);
  const teamChecked = useRef(false);                             // this connection's box has said whose work it holds
  const [boxPattern, setBoxPattern] = useState<number | null>(null);   // the pattern the box says it is on
  const askedForPattern = useRef<number | null>(null);           // the pattern we last asked the box to send
  const [live, setLive] = useState<Live>(IDLE_LIVE);
  const [aiLog, setAiLog] = useStored<AiLogEntry[]>('ailog', () => [], readAiLog);
  const [earned, setEarned] = useStored<number[]>('missions_earned', () => [], fixEarned);
  // What a team typed and pasted for its AI chat lives here, not in the Code and Sounds panels, so opening another panel
  // (say, to look something up) loses nothing.
  const [aiDraft, setAiDraft] = useState<CodeChatDraft>(EMPTY_CODE_CHAT);
  const [soundDraft, setSoundDraft] = useState<ChatDraft>(EMPTY_CHAT);
  const [history, setHistory] = useStoredBig<Version[]>('history', []);
  const { clips, loaded: clipsLoaded, addClip, replaceClips, note: clipNote } = useClips(project.sounds);   // kept in IndexedDB
  const [seen, setSeen] = useState({ pads: [] as number[], knobTargets: {} as MissionState['knobTargets'], sensor: false, soundSaved: false });
  const clipsRef = useRef(clips);
  clipsRef.current = clips;
  const projectRef = useRef(project);
  projectRef.current = project;
  const errorCount = useRef(0);
  const connRef = useRef<BoxConnection | null>(null);      // box messages arrive through a handler made at connect time, so it reads the connection here
  const sentSets = useRef<Record<string, number>>({});       // paths this page sent that the box has not answered yet; an ack for anything else is ignored
  const dumpWaiter = useRef<((boxProject: unknown) => void) | null>(null);   // Save to box waits here for the box's project
  const refusedPaths = useRef<string[]>([]);               // sets the box refused, waiting for its project to copy the real values from
  const boxSounds = useRef<string[] | null>(null);          // the sounds the box says it has: null until it says
  const [boxNote, setBoxNote] = useState('');
  const [carried, setCarried] = useState(() => load<unknown>('pretend_work', false) === true);   // work made with no real box: the next real box needs all of it
  const pretendBase = useRef<{ project: Project; code: string } | null>(null);      // what the pretend box started with
  const playBoot = useBootSplash((frame) => setLive((live) => ({ ...live, splash: frame })));

  const addLog = (entry: AiLogEntry) => setAiLog((log) => [...log, entry]);
  const mark = (part: Partial<typeof seen>) => setSeen((seen) => ({ ...seen, ...part }));

  function recordOnBox(name: string) {
    if (writing.current) return;
    setBoxNote('Recording on the box for 2 seconds...');
    conn?.send({ cmd: 'record', name });
  }

  const markAnswerUsed = (id: string | null, used: UsedAnswer) => setAiLog((log) => markUsed(log, id, used));

  function onPad(message: { n: number; on: boolean }) {
    if (message.on) setSeen((seen) => (seen.pads.includes(message.n) ? seen : { ...seen, pads: [...seen.pads, message.n] }));
    const sound = projectRef.current.pads[message.n];
    setLive((live) => withPad(live, message.n, message.on, sound));
  }

  function onKnob(knob: keyof Project['knobs']) {
    const mapping = projectRef.current.knobs[knob];
    const path = `knobs.${knob}`;
    if (!mapping || appWins() || sentSets.current[path] > 0 || refusedPaths.current.includes(path)) return;
    setSeen((seen) => seen.knobTargets[knob] === mapping.target ? seen : ({
      ...seen, knobTargets: { ...seen.knobTargets, [knob]: mapping.target },
    }));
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
    setVerifiedCode(null);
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
    if (!teamChecked.current) {
      teamChecked.current = true;
      markOtherTeam(isOtherTeams(projectRef.current, boxProject));
    }
    dumpWaiter.current?.(boxProject);
    dumpWaiter.current = null;
    const paths = refusedPaths.current;
    refusedPaths.current = [];
    if (paths.length && !appWins()) setProject((p) => paths.reduce((next, path) => adoptFromBox(next, path, boxProject), p));
    if (askedForPattern.current !== null && !appWins() && !writing.current) setProject((p) => withNewPatterns(p, boxProject));
  }

  /** The beat played a step. A pattern made on the box is fetched once, so the Beat page can show it. */
  function onStep(message: { step: number; pattern: number }) {
    setLive((live) => ({ ...live, step: message.step }));
    if (appWins() || !Number.isInteger(message.pattern)) return;     // the box is on its old project: nothing to follow
    setBoxPattern(message.pattern);
    const isNew = message.pattern >= projectRef.current.beat.patterns.length;
    if (!isNew || askedForPattern.current === message.pattern || writing.current) return;
    askedForPattern.current = message.pattern;
    connRef.current?.send({ cmd: 'dump' });
  }

  function onMessage(m: BoxMessage) {
    if ('hello' in m) {
      boxSounds.current = Array.isArray(m.hello.sounds) ? m.hello.sounds : null;
      setHello({ engine: m.hello.engine, project: m.hello.project, addons: m.hello.addons, sensors: helloSensors(m.hello) });
      playBoot();
      // Whose work is on this box? Asked once per connection, when the engine says it is up, so a box that was still starting answers too.
      if (!teamChecked.current) connRef.current?.send({ cmd: 'dump' });
    }
    else if ('ev' in m && m.ev === 'pad') onPad(m);
    else if ('ev' in m && m.ev === 'key') onKey(m);
    else if ('ev' in m && m.ev === 'knob') onKnob(m.k);
    else if ('ev' in m && (m.ev === 'swipe' || m.ev === 'shake' || m.ev === 'tap')) onGesture(m);
    else if ('recorded' in m) onRecorded(m);
    else if ('ack' in m) onAck(m);
    else if ('project' in m) onBoxProject(m.project);
    else if ('s' in m) onSensors(m.s);
    else if ('step' in m) onStep(m);
    else if ('heard' in m) { if (connRef.current?.simulated) virtualBox.play(m.heard.recipe, hitOf(m.heard, performance.timeOrigin + performance.now(), clipsRef.current)); }
    else if ('screen' in m) setLive((live) => ({ ...live, screen: asView((m.screen as { view?: unknown } | null)?.view) ?? live.screen }));
    else if ('err' in m) onBoxError(m.err.text);
    else if ('log' in m) setConsoleText((t) => (t + m.log + '\n').slice(-20000));
  }

  const simulatorUrl = simUrl(location.search);

  async function connect(open: () => Promise<BoxConnection> = BoxConnection.request, onFail = (e: Error) => alert(e.message)) {
    try {
      const c = await open();
      const old = connRef.current;
      connRef.current = null;
      void old?.close();
      c.onMessage = (message) => { if (connRef.current === c) onMessage(message); };
      c.onConsole = (text) => { if (connRef.current === c) setConsoleText((t) => (t + text).slice(-20000)); };
      c.onClose = () => {
        if (connRef.current !== c) return;       // this box was already swapped for another
        connRef.current = null;
        refusedPaths.current = [];
        sentSets.current = {};
        dumpWaiter.current?.(null);
        dumpWaiter.current = null;
        setVerifiedCode(null);
        setLastSavedDemo(null);
        setConn(null);
        setHello(null);
        forgetBox();
        setLive((live) => ({ ...live, screen: null, step: -1 }));   // the box is gone: drop its last screen
      };
      connRef.current = c;
      boxSounds.current = null;
      forgetBox();
      mark({ knobTargets: {}, sensor: false });
      setConsoleText('');
      setError(null);
      setVerifiedCode(null);
      setLastSavedDemo(null);
      if (c.simulated) {
        if (replacedProject.current) keepForRealBox(true);
        setReplacement(false);                    // it starts with this project on its disk
        pretendBase.current = { project: projectRef.current, code };
      } else if (load<unknown>('pretend_work', false) === true) setReplacement(true);
      setConn(c);
      setVirtual(false);
      await c.send({ cmd: 'hello' });
      await c.send({ cmd: 'watch', on: true });
    } catch (e) {
      if ((e as Error).name !== 'NotFoundError') onFail(e as Error);   // NotFoundError = picker cancelled
    }
  }

  /** The box on the other end may be a different one next time: what it said about its work does not carry over. */
  function forgetBox() {
    teamChecked.current = false;
    markOtherTeam(false);
    forgetPattern();
  }

  function forgetPattern() {
    askedForPattern.current = null;
    setBoxPattern(null);
  }

  function markOtherTeam(yes: boolean) {
    otherTeamRef.current = yes;
    setOtherTeam(yes);
  }

  /** True when Save to box writes this page's whole project: it was replaced here, or the box holds another team's work. */
  const appWins = () => replacedProject.current || otherTeamRef.current;

  /** The project with its team id, made here the first time a box or a file needs one. */
  function ensureTeam(): Project {
    const before = projectRef.current;
    const after = withTeam(before, newTeamId());
    if (after === before) return before;
    projectRef.current = after;
    setProject((p) => (p === before ? after : withTeam(p, briefOf(after).team)));
    return after;
  }

  /** Remember that work was made with no real box, so Save to box writes all of it to the next one. */
  function keepForRealBox(yes: boolean) {
    store('pretend_work', yes);
    setCarried(yes);
  }

  /** The pretend box's disk: this project, its recordings, and the last code that worked on this kind of box. */
  function pretendDisk(safe: boolean): BoxDisk {
    const text = new TextEncoder();
    const box = projectRef.current.personality;
    const working = safe ? undefined : lastWorking(history, box)?.code;
    return {
      '/project.json': text.encode(JSON.stringify(projectRef.current)),
      '/my_box.py': text.encode(working ?? starterCodeFor(projectRef.current)),
      ...Object.fromEntries(Object.entries(clipsRef.current).map(([name, wav]) => [`/sounds/${name}.wav`, wav])),
    };
  }

  /** No box here: run the real engine in the page. If it can't load, the simple virtual box still plays the pads. */
  async function startVirtual() {
    if (starting) return;
    const simple = (error?: Error) => {
      setVirtualNote(error ? `The full virtual box could not start: ${error.message}` : 'The full virtual box needs WebAssembly and workers.');
      setVirtual(true);
      setLive((live) => ({ ...live, knobs: [0.5, 0.5, 0.5] }));
    };
    virtualBox.unlock();
    if (!PRETEND_WORKS) return simple();
    setStarting(true);
    await connect(() => openPretendBox(pretendDisk), simple);
    setStarting(false);
  }

  // Work made with no real box must reach the next real one, so a save there writes the whole project.
  useEffect(() => {
    if (!virtual && !conn?.simulated) return;
    pretendBase.current ??= { project, code };
    const base = pretendBase.current;
    if (project !== base.project || code !== base.code) keepForRealBox(true);
  }, [project, code, conn, virtual]);

  function change(path: string, value: unknown) {
    if (writing.current) {
      setWriteError('Wait for the box to finish saving before changing its settings.');
      return;
    }
    try {
      setProject((p) => setPath(p, path, value));
      if (otherTeamRef.current) setReplacement(true);      // this box never hears it, so the next save must write it, on any box
      if (appWins() || waitsForSave(path, value, boxSounds.current)) return;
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

  // Keep the app's replacement beat across reloads until a complete save reaches the box.
  function setReplacement(pending: boolean) {
    replacedProject.current = pending;
    setReplaced(pending);
    store('project_replaced', pending);
    if (pending) {
      refusedPaths.current = [];
      sentSets.current = {};
    }
  }

  /** Switch to another starting point (or start from nothing): it replaces the project and code here, and asks first
   *  if the team made something. The team's name, id, card and pitch stay, and so do earned missions. */
  function startFrom(id: string) {
    if (writing.current) {
      alert('Wait for the box to finish saving before switching projects.');
      return;
    }
    const next = chooseStartingPoint(id, project, code, confirm);
    if (!next) return;
    setReplacement(true);
    setProject(next.project);
    setCode(next.code);
    replaceClips({});
    startOver();
  }

  /** What missions 2, 4 and 7 remember is about the project that was just replaced. */
  function startOver() {
    mark({ soundSaved: false, knobTargets: {} });
    setLastSavedDemo(null);
    forgetPattern();
  }

  function playSound(name: string, where: 'box' | 'here' = conn ? 'box' : 'here') {
    const onBox = !boxSounds.current || boxSounds.current.includes(name);     // a new sound plays here until it is saved
    if (where === 'box' && conn && onBox) conn.send({ cmd: 'play', sound: name });
    else virtualBox.play(project.sounds[name], { name, clip: clipsRef.current[project.sounds[name]?.clip?.replace(/\.wav$/, "") ?? ""] });
  }

  async function writeToBox(label: string, prepare: (active: BoxConnection) => Promise<BoxFile[]> | BoxFile[], onSaved?: () => void) {
    if (!conn || writing.current) return;
    const active = conn;
    const box = project.personality;
    writing.current = true;
    const generation = ++writeGeneration.current;
    setBusy(label);
    setError(null);
    setWriteError(null);
    const errorsBefore = errorCount.current;
    try {
      const files = await prepare(active);
      if (connRef.current !== active) throw new Error('The box disconnected. Connect it and try again.');
      setVerifiedCode(null);
      await saveFiles(active, files);
      if (connRef.current !== active) throw new Error('The box disconnected. Connect it and try again.');
      setConsoleText((t) => t + `\n--- ${label}: done, box restarting ---\n`);
      onSaved?.();
      setTimeout(() => {
        if (connRef.current === active && writeGeneration.current === generation && errorCount.current === errorsBefore) {
          setVerifiedCode(code);
          setHistory((h) => remember(h, code, new Date().toISOString(), box));
        }
      }, active.simulated ? STUCK_MS + RUN_CHECK_MS : RUN_CHECK_MS);
    } catch (e) {
      const message = (e as Error).message;
      setWriteError(`${label} failed: ${message}`);
      setConsoleText((t) => t + `\n--- ${label} failed: ${message} ---\n`);
    } finally {
      writing.current = false;
      setBusy(null);
      setTimeout(() => {
        if (connRef.current === active && writeGeneration.current === generation) {
          void active.send({ cmd: 'watch', on: true }).catch(() => undefined);
        }
      }, 2500);
    }
  }

  const clipFiles = (): BoxFile[] =>
    Object.entries(clips).map(([name, wav]) => ({ path: `/sounds/${name}.wav`, data: wav }));

  async function requestBoxProject(active: BoxConnection): Promise<unknown> {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const reply = new Promise<unknown>((resolve) => {
      dumpWaiter.current = resolve;
      timer = setTimeout(() => resolve(null), 1500);
    });
    try {
      await active.send({ cmd: 'dump' });
      return await reply;
    } finally {
      clearTimeout(timer);
      dumpWaiter.current = null;
    }
  }

  function writeProject(label: string) {
    if (!clipsLoaded) return;
    let saved: Project;
    return writeToBox(label, async (active) => {
      const before = ensureTeam();
      if (appWins()) {
        saved = before;
      } else {
        const reply = await requestBoxProject(active);
        if (isOtherTeams(before, reply)) {        // the box did not say so when it connected: warn before writing over it
          markOtherTeam(true);
          throw new Error("this box has another team's work. Press Save to box again to put yours on it.");
        }
        if (projectRef.current !== before) throw new Error('The project changed while reading the box. Press Save to box again.');
        saved = withBoxBeat(before, reply, false);
        if (saved === before) throw new Error('The box did not send its beat. Press Save to box again.');
        saved = keepNewRows(before, saved, boxSounds.current);
      }
      setProject((current) => current === before ? saved : current);
      return [...clipFiles(), { path: '/project.json', data: JSON.stringify(saved, null, 1) }, { path: '/my_box.py', data: code }];
    }, () => {
      setReplacement(false);
      markOtherTeam(false);
      forgetPattern();
      if (!connRef.current?.simulated) keepForRealBox(false);
      setLastSavedDemo(demoDetails(saved));
      if (teamSoundOnPad(saved, starterFor(saved))) mark({ soundSaved: true });
    });
  }
  const saveAll = () => writeProject('Save to box');
  const runCode = () => appWins()
    ? writeProject('Run')
    : writeToBox('Run', () => [{ path: '/my_box.py', data: code }]);

  function addSound(name: string, recipe: SoundRecipe) {
    setProject((p) => ({ ...p, sounds: { ...p.sounds, [name]: recipe } }));
  }

  /** Download the project file and report any recorded audio missing from the export. */
  function exportFile(): string | null {
    if (!clipsLoaded) return 'Wait for your recordings to load, then export again.';
    const named = ensureTeam();
    downloadText(fileNameFor(named), exportProject(named, code, aiLog, clips));
    return missingClips(named, clips).length
      ? 'Saved. Some recordings are missing from this file. Record them here to include their audio.'
      : null;
  }

  function importFile(text: string): string | null {
    if (writing.current) return 'Wait for the box to finish saving, then import again.';
    const result = importProject(text);
    if (!result.ok) return result.message;
    setReplacement(true);
    const { team } = briefOf(projectRef.current);      // a file with no team id keeps this Chromebook's
    setProject(team ? withTeam(result.file.project, team) : result.file.project);
    replaceClips(result.clips);
    if (result.file.code) setCode(result.file.code);
    setAiLog(result.file.aiLog);
    startOver();
    return null;
  }

  const goBack = () => {
    const version = lastWorking(history, project.personality);
    if (version) setCode(version.code);
  };

  // The virtual box has no sensors. A real box says which it has; one from before that field, or no hello yet, is not known.
  const sensors: Sensor[] | null = conn ? (hello?.sensors ?? null) : virtual ? [] : null;
  const missionState: MissionState = {
    project,
    starter: starterFor(project),
    code,
    starterCode: starterCodeFor(project),
    padsSeen: seen.pads,
    knobTargets: seen.knobTargets,
    sensorMoved: seen.sensor,
    sensors,
    soundSaved: seen.soundSaved,
    hookRan: code === verifiedCode,
    demoSaved: lastSavedDemo === demoDetails(project),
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
        supported={serialSupported()} starting={starting} onConnect={() => connect()} onVirtual={() => void startVirtual()}
        onSimulator={simulatorUrl ? () => connect(() => BoxConnection.simulated(simulatorUrl)) : undefined}
      />
    );
  }

  const lastGood = lastWorking(history, project.personality);
  const canGoBack = !!lastGood && lastGood.code !== code;
  const note = saveNote({ connected: !!conn, simulated: !!conn?.simulated, otherTeam, carried, replaced });
  const kind = shownBox(project);

  return (
    <div class="shell">
      <header class="top">
        <div class="brand"><span class="mark"><i /><i /><i /><i /></span>313 STUDIO</div>
        <strong>{shownName(project)}</strong>
        {kind && <span class="hint">{kind}</span>}
        <span class="spacer" />
        {conn && !conn.simulated ? (
          <span class="pill ok"><span class="dot" />Box connected{hello ? ` · engine ${hello.engine}` : ''}</span>
        ) : (
          <button class="pill off" onClick={() => connect()}><span class="dot" />Virtual box · connect a real one</button>
        )}
        <button class="btn primary" disabled={!conn || !!busy || !clipsLoaded} onClick={saveAll}>{busy ?? 'Save to box'}</button>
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
          {note && <p class="hint" role="status"><b>{note.lead}</b> {note.next}</p>}
          {conn && !conn.simulated && hello && engineIsOld(hello.engine) && <p class="hint" role="status"><b>{OLD_ENGINE_NOTE}</b></p>}
          {virtual && <p class="hint" role="status">{virtualNote} You can still play the pads.</p>}
          {writeError && <div class="errcard" role="alert">{writeError}</div>}
          {clipNote && <p class="hint" role="alert">{clipNote}</p>}
          <PanelView
            panel={panel} project={project} live={live} boxPattern={boxPattern} code={code} connected={!!conn}
            pluggedAddons={hello?.addons ?? []} sensors={sensors} boxNote={boxNote} consoleText={consoleText} error={error}
            busy={busy} aiLog={aiLog} aiDraft={aiDraft} canGoBack={canGoBack}
            earned={earnedNow} onStartFrom={startFrom}
            onChange={change} onBrief={changeBrief} onPlay={playSound} onCode={setCode} onRun={runCode} onGoBack={goBack}
            onClearError={() => setError(null)} onLog={addLog} onRecordOnBox={recordOnBox}
            onAiDraft={(change) => setAiDraft((d) => ({ ...d, ...(typeof change === 'function' ? change(d) : change) }))}
            soundDraft={soundDraft}
            onSoundDraft={(change) => setSoundDraft((d) => ({ ...d, ...(typeof change === 'function' ? change(d) : change) }))}
            onAddSound={addSound} onClip={addClip}
            onUsed={markAnswerUsed}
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
  return Array.isArray(stored) ? [...new Set(stored.filter((n): n is number => Number.isInteger(n) && n >= 1 && n <= 7))] : [];
}
