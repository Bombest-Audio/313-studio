// 313 Studio shell: connection, project state, and the panels. Panels live in src/ui/.
import { useEffect, useRef, useState } from 'preact/hooks';
import { holdReload } from './updateBar';
import { BoxConnection, serialSupported } from './serial/connection';
import { simUrl } from './serial/simUrl';
import { helloSensors, helloSerial, type BoxMessage, type Hand } from './serial/link';
import type { Sensor } from './project/sensors';
import { saveFiles, type BoxFile } from './serial/rawRepl';
import { chooseStartingPoint, isUntouched, REPLACE_QUESTION, setPath, starter, starterCodeFor, starterFor, STARTER_MY_BOX } from './project/starter';
import { shownBox, shownName } from './project/boxes';
import { boxWork, engineIsOld, isBoxProject, mustAsk, OLD_ENGINE_NOTE, pressAgain, readSaves, saveNote, withSave, withTry, type BoxWork } from './project/boxWork';
import type { Project, SoundRecipe } from './project/types';
import { briefOf, importedHere, newTeamId, withTeam, type Brief } from './project/brief';
import { VirtualBox } from './audio/virtualBox';
import { clipFilesForBox } from './audio/wav';
import { explain, type FriendlyError } from './errors/friendly';
import { Connect } from './ui/Connect';
import { IDLE_LIVE, withKey, withKnob, withPad, type Live } from './ui/live';
import { PanelView, PANELS, type Panel } from './ui/PanelView';
import { EMPTY_CHAT, EMPTY_CODE_CHAT, type ChatDraft, type CodeChatDraft } from './ai/chatDraft';
import { MissionsRail } from './ui/MissionsRail';
import { asView } from './ui/oledView';
import type { AiLogEntry } from './ai/promptPack';
import { adoptFromBox, beatChanges, newerBeat, readBeat, takeBoxBeat, waitsForSave } from './project/adopt';
import { rowsAfter, type Click } from './project/pattern';
import { acceptedCount, exportAiLog, markUsed, readAiLog, type UsedAnswer } from './ai/aiLog';
import { upgradeProject } from './project/upgrade';
import { exportProject, fileNameFor, importProject, missingClips } from './project/projectFile';
import { forget, lastWorking, remember, type Version } from './project/history';
import { demoDetails, earnedIds, sensorWasUsed, teamSoundOnPad, type MissionState } from './missions/missions';
import { downloadText } from './download';
import { useBootSplash } from './state/useBootSplash';
import { useStored, useStoredBig } from './state/useStored';
import { useClips } from './state/useClips';
import { CLEAR_QUESTION, clearAll, load, store } from './storage';
import { hitOf } from './sim/heard';
import type { BoxDisk } from './sim/messages';
import { openPretendBox, PRETEND_WORKS } from './sim/pretendBox';
import { STUCK_MS } from './sim/workerWire';

const WROTE_MS = 8000;         // how long the page says a save or a run reached the box
const RUN_CHECK_MS = 3000;     // a run counts as "worked" if no error shows up this long after the restart
const QUIET_MS = 400;          // the box's beat is fetched once nothing changed in it for this long
const FETCH_GAP_MS = 3000;     // and not more often than this: sending the whole project takes a box a moment
const FETCH_TRIES = 5;         // a set whose answer got lost (the box was restarting) holds up the fetch this many times at most
const STEPPING_MS = 1200;      // a step every 250 ms at the slowest tempo: with none for this long the beat is stopped
const ASK_GAP_MS = 1500;       // a box that has not said whose work it holds is asked again this often at most
const CLICK_WAIT_MS = 1500;    // a click on the Beat page waits this long at most for the box's newer beat

const virtualBox = new VirtualBox();

/** How long after a box says hello to ask for its project again: its boot screen and the team's on_start are done. */
const AFTER_START_MS = 3500;

/** The sounds on one step of one pattern ("x" marks a hit in a sound's 16-step string). */
export function soundsOnStep(beat: { patterns?: unknown } | undefined, pattern: number, step: number): string[] {
  const patterns = Array.isArray(beat?.patterns) ? beat!.patterns : [];
  const row = patterns[pattern];
  if (!row || typeof row !== 'object' || !Number.isInteger(step)) return [];
  return Object.entries(row as Record<string, unknown>)
    .filter(([, steps]) => typeof steps === 'string' && steps[step] !== undefined && steps[step] !== '.' && steps[step] !== ' ')
    .map(([name]) => name);
}

/** Why a save or run did not reach the box, in words a team can act on. A read-only disk means the box started in
 *  recovery mode (MUTE held at power-on, boot.py), so it cannot write its files. */
export function saveFailureWords(message: string): string {
  if (/read-only filesystem|errno 30/i.test(message)) {
    return 'The box started in recovery mode, so it cannot save. Unplug it, plug it back in without holding MUTE, then try again. '
      + 'If it happens again, the MUTE key may be stuck: ask a mentor.';
  }
  return message;
}

/** Does the box have this sound yet? null: it has not said, so try. A sound made here plays here until Save to box. */
export function boxHasSound(boxSounds: string[] | null, name: string): boolean {
  return !boxSounds || boxSounds.includes(name);
}

/** Does a pad press play its sound with the box screen showing this mode label (lib/box/view.py)? "" is the home
 *  screen; SOUND, LIVE and REC play. STEP, "PAT 3", "120BPM", MUTE and MIC use the pads for something else. */
export function padPlays(label: string): boolean {
  return !/^(STEP|PAT|MUTE|MIC)|BPM$/.test(label.trim());
}

export function App() {
  const [conn, setConn] = useState<BoxConnection | null>(null);
  const [virtual, setVirtual] = useState(false);           // the simple virtual box, for when the pretend one can't load
  const [virtualNote, setVirtualNote] = useState('');
  const [starting, setStarting] = useState(false);         // the pretend box is loading
  const [hello, setHello] = useState<{ engine: string; project: string; addons: string[]; sensors: Sensor[] | null; serial: string | null } | null>(null);
  const [project, setProject] = useStored<Project>('project', starter, upgradeProject);
  const [code, setCode] = useStored<string>('my_box', () => STARTER_MY_BOX);
  const [panel, setPanel] = useState<Panel>('play');
  const mainPart = useRef<HTMLElement>(null);
  const [consoleText, setConsoleText] = useState('');
  const [error, setError] = useState<FriendlyError & { traceback: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  useEffect(() => {          // a new deploy never reloads the tab in the middle of a box save or run
    if (!busy) return;
    holdReload(true);
    return () => holdReload(false);
  }, [busy]);
  const writing = useRef(false);
  const [writeError, setWriteError] = useState<string | null>(null);
  const [wroteNote, setWroteNote] = useState('');
  const wroteTimer = useRef<ReturnType<typeof setTimeout>>();
  const writeGeneration = useRef(0);
  const [lastSavedDemo, setLastSavedDemo] = useState<string | null>(null);
  const [verifiedCode, setVerifiedCode] = useState<string | null>(null);
  const [replacementOnLoad] = useState(() => load<unknown>('project_replaced', false) === true);
  const replacedProject = useRef(replacementOnLoad);
  const [replaced, setReplaced] = useState(replacementOnLoad);   // the same, for what the page shows
  const [holds, setHolds] = useState<BoxWork>('ours');           // whose work the connected box holds
  const holdsRef = useRef<BoxWork>('ours');
  const boxSaid = useRef<unknown>(null);                         // the project this connection's box sent, once it did
  // What the computer plays for a real box (its pads and its beat) follows the box: its code may have changed a sound
  // (box.sounds.make in on_start) that this page never changed. Until the next dump, a sound or beat this page changes
  // live is newer than the dump, so those are taken from the page instead.
  const editedSinceDump = useRef(new Set<string>());
  const stepTimer = useRef<ReturnType<typeof setTimeout>>();     // takes the playhead away when the steps stop coming
  const wantPattern = useRef(false);                             // the box was asked which pattern it is on
  const patternTimer = useRef<ReturnType<typeof setTimeout>>();
  const steppedAt = useRef(-STEPPING_MS);                        // when the box last said which step it plays
  const held = useRef(new Map<string, unknown>());               // changes made before the box said whose work it holds
  const askedAt = useRef(-ASK_GAP_MS);
  const silent = useRef(false);                                  // Save to box asked this box, and it did not answer
  const saves = useRef<string[] | null>(null);                   // ids of the last save from here (readSaves)
  saves.current ??= readSaves(load<unknown>('box_saves', []));
  const savedBeat = useRef<Project['beat'] | null>(null);        // the beat of the last save from here to a real box
  savedBeat.current ??= readBeat(load<unknown>('box_beat', null));
  const beatNews = useRef(false);                                // the box's beat changed and this page has not fetched it yet
  const fetchTimer = useRef<ReturnType<typeof setTimeout>>();
  const fetchedAt = useRef(-FETCH_GAP_MS);
  const fetchTries = useRef(0);
  const clicksWaiting = useRef<Click[]>([]);                     // squares clicked while a newer beat is on its way
  const clickTimer = useRef<ReturnType<typeof setTimeout>>();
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
  const liveRef = useRef(live);
  liveRef.current = live;
  const errorCount = useRef(0);
  const running = useRef<{ code: string; box: string } | null>(null);      // the code the box was last given from here
  const connRef = useRef<BoxConnection | null>(null);      // box messages arrive through a handler made at connect time, so it reads the connection here
  const sentSets = useRef<Record<string, number>>({});       // paths this page sent that the box has not answered yet; an ack for anything else is ignored
  const dumpWaiters = useRef(new Set<(boxProject: unknown) => void>());      // Save to box and Print wait here for the box's project
  const refusedPaths = useRef<string[]>([]);               // sets the box refused, waiting for its project to copy the real values from
  const boxSounds = useRef<string[] | null>(null);          // the sounds the box says it has: null until it says
  const [boxNote, setBoxNote] = useState('');
  const [carried, setCarried] = useState(() => load<unknown>('pretend_work', false) === true);   // work made with no real box: the next real box needs all of it
  const carriedRef = useRef(carried);                      // the same, also when nothing can be stored
  const pretendBase = useRef<{ project: Project; code: string } | null>(null);      // what the pretend box started with
  const playBoot = useBootSplash((frame) => setLive((live) => ({ ...live, splash: frame })));

  const addLog = (entry: AiLogEntry) => setAiLog((log) => [...log, entry]);
  const mark = (part: Partial<typeof seen>) => setSeen((seen) => ({ ...seen, ...part }));

  function recordOnBox(name: string) {
    if (writing.current) return;
    if (holdsRef.current !== 'ours') return setBoxNote('This box does not have your work yet. Press Save to box, then record.');
    setBoxNote('Recording on the box for 2 seconds...');
    conn?.send({ cmd: 'record', name });
  }

  function openPanel(id: Panel) {
    setPanel(id);
    mainPart.current?.scrollTo(0, 0);                       // each page opens at its top
    window.scrollTo(0, 0);
  }

  const markAnswerUsed = (id: string | null, used: UsedAnswer) => setAiLog((log) => markUsed(log, id, used));

  function onPad(message: { n: number; on: boolean }) {
    if (message.on) setSeen((seen) => (seen.pads.includes(message.n) ? seen : { ...seen, pads: [...seen.pads, message.n] }));
    const sound = projectRef.current.pads[message.n];
    setLive((live) => withPad(live, message.n, message.on, sound));
    // A real box's pad also plays through this computer, so a room hears it. Not while a mode key uses the pads
    // (STEP, PATTERN, TEMPO, MUTE): there a press edits, it does not play. The virtual box already plays here.
    const real = connRef.current && !connRef.current.simulated;
    if (real && message.on && sound && padPlays(liveRef.current.screen?.label[0] ?? '')) playLikeBox(sound);
  }

  function onKnob(knob: keyof Project['knobs'], target?: string, mapped?: boolean) {
    const mapping = projectRef.current.knobs[knob];
    const path = `knobs.${knob}`;
    if (!mapping || appWins() || sentSets.current[path] > 0 || refusedPaths.current.includes(path)) return;
    // Fixed jobs do not prove the project mapping ran. Older firmware omits both fields.
    if (mapped === false || (target !== undefined && target !== mapping.target)) return;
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

  /** A real box is plugged in: the picture's pads (and the letter keys) play through this computer's speakers, so a
   *  team can try sounds out loud here. Its keys and knobs change nothing: the real box's own controls do that. */
  function hereHand(hand: Hand) {
    if (!('pad' in hand)) return;
    const sound = projectRef.current.pads[hand.pad];
    setLive((live) => withPad(live, hand.pad, hand.on, sound));
    if (!hand.on || !sound) return;
    playSound(sound, 'here');
    // The real box plays it too, so a pad pressed on the screen sounds on both. A play command is not a pad press, so
    // the box does not send it back and the computer does not play it twice.
    const box = connRef.current;
    if (box && !box.simulated && boxHasSound(boxSounds.current, sound)) void box.send({ cmd: 'play', sound }).catch(() => undefined);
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
    const ran = running.current;                            // it went wrong, however late: not the code to go back to
    if (ran) setHistory((h) => forget(h, ran.code, ran.box));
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
    if (!isBoxProject(boxProject)) return;       // it says nothing: whoever waits for it gives up on time
    const first = boxSaid.current === null;
    boxSaid.current = boxProject;
    editedSinceDump.current.clear();
    markHolds(workOn(projectRef.current, boxProject));
    if (first && !appWins()) meetBeat(boxProject);
    if (!writing.current) sendHeld();            // a save under way puts them in itself
    const on = (boxProject as Project).beat.current;
    if (wantPattern.current && Number.isInteger(on) && !appWins()) setBoxPattern(on);
    wantPattern.current = false;
    for (const take of dumpWaiters.current) take(boxProject);
    dumpWaiters.current.clear();
    const paths = refusedPaths.current;
    refusedPaths.current = [];
    if (paths.length && !appWins()) setProject((p) => paths.reduce((next, path) => adoptFromBox(next, path, boxProject), p));
    takeNews(boxProject);
  }

  /** The first word from a box that holds our work. Its beat may be newer (made on the box), or older: a box that lost
   *  power is back at its last save, and the page may hold changes made since. */
  function meetBeat(boxProject: unknown) {
    const project = projectRef.current;
    const base = savedBeat.current ?? starterFor(project).beat;
    const newer = connRef.current?.simulated ? 'box' : newerBeat(project, boxProject, base, boxSounds.current);
    const changes = newer === 'page' && !writing.current ? beatChanges(project, boxProject) : null;
    if (changes) for (const [path, value] of changes) sendChange(path, value);
    else if (newer === 'page' || newer === 'both') setReplacement(true);       // the note says to press Save to box
    else beatNews.current = true;
  }

  const workOn = (project: Project, boxProject: unknown) => boxWork(project, boxProject, saves.current!, !!connRef.current?.simulated);

  /** Ask the box for its project, to learn whose work it holds. */
  function askWhose() {
    if (performance.now() - askedAt.current < ASK_GAP_MS) return;
    askedAt.current = performance.now();
    void connRef.current?.send({ cmd: 'dump' });
  }

  /** The box said whose work it holds: changes that waited for that go to a box that is ours, and to no other. */
  function sendHeld() {
    const changes = [...held.current];
    held.current.clear();
    for (const [path, value] of changes) sendChange(path, value);
  }

  /** STEP, LIVE, a chain or the tempo changed the beat on the box: fetch it once the hands are still. */
  function onBeatChanged(field: string) {
    if (field === 'current') return followPattern();
    if (!['patterns', 'tempo', 'chain'].includes(field) || appWins()) return;
    if (field === 'tempo' && sentSets.current['beat.tempo'] > 0) return;      // our own change, said back
    beatNews.current = true;
    fetchSoon(Math.max(QUIET_MS, fetchedAt.current + FETCH_GAP_MS - performance.now()));
  }

  /** Another pattern was picked on the box. While the beat plays each step says which; with it stopped, ask. Nothing in
   *  the beat changed, so this is no news to wait for. */
  function followPattern() {
    if (appWins() || performance.now() - steppedAt.current < STEPPING_MS) return;
    clearTimeout(patternTimer.current);
    patternTimer.current = setTimeout(() => {
      if (!connRef.current || appWins() || writing.current) return;
      wantPattern.current = true;
      void connRef.current.send({ cmd: 'dump' });
    }, QUIET_MS);
  }

  function fetchSoon(ms: number) {
    clearTimeout(fetchTimer.current);
    fetchTimer.current = setTimeout(fetchBeat, ms);
  }

  function fetchBeat() {
    clearTimeout(fetchTimer.current);
    if (!beatNews.current || !connRef.current || appWins() || writing.current) return;
    fetchedAt.current = performance.now();
    void connRef.current.send({ cmd: 'dump' });
  }

  /** The box sent its project and its beat is newer than the page's: the page takes it. */
  function takeNews(boxProject: unknown) {
    if (!beatNews.current || appWins() || writing.current) return;
    const onTheWay = Object.entries(sentSets.current).some(([path, waiting]) => waiting > 0 && path.startsWith('beat.'));
    if (onTheWay && ++fetchTries.current < FETCH_TRIES) {
      fetchSoon(QUIET_MS);                 // a click here has not reached the box yet, so this copy is too old
      return;
    }
    fetchTries.current = 0;
    beatNews.current = false;
    const next = takeBoxBeat(projectRef.current, boxProject, boxSounds.current);
    if (next) {
      setProject((p) => takeBoxBeat(p, boxProject, boxSounds.current) ?? p);
      setBoxPattern(next.beat.current);
    }
    applyClicks(next ?? projectRef.current);
  }

  /** A square on the Beat page. If the box has a newer beat, the click waits for it: a click sends the whole row, so
   *  from an old copy it would wipe what was recorded on the box. */
  function clickStep(click: Click) {
    clicksWaiting.current.push(click);
    const asking = holdsRef.current === 'unknown' && !replacedProject.current;      // its beat may be newer too
    if (!connRef.current || writing.current || !(asking || (beatNews.current && !appWins()))) return applyClicks(projectRef.current);
    if (clicksWaiting.current.length > 1) return;
    clickTimer.current = setTimeout(() => applyClicks(projectRef.current), CLICK_WAIT_MS);
    if (asking) askWhose();
    else fetchBeat();
  }

  function applyClicks(project: Project) {
    clearTimeout(clickTimer.current);
    const clicks = clicksWaiting.current;
    clicksWaiting.current = [];
    for (const [path, row] of rowsAfter(project.beat.patterns, clicks)) change(path, row);
  }

  /** The beat played a step. A pattern made on the box is fetched once, so the Beat page can show it. */
  function onStep(message: { step: number; pattern: number }) {
    setLive((live) => ({ ...live, step: message.step }));
    const real = connRef.current && !connRef.current.simulated;
    if (real) for (const name of soundsOnStep(beatLikeBox(), message.pattern, message.step)) playLikeBox(name);
    steppedAt.current = performance.now();
    clearTimeout(stepTimer.current);
    stepTimer.current = setTimeout(() => setLive((live) => ({ ...live, step: -1 })), STEPPING_MS);
    if (appWins() || !Number.isInteger(message.pattern)) return;     // the box is on its old project: nothing to follow
    setBoxPattern(message.pattern);
    const isNew = message.pattern >= projectRef.current.beat.patterns.length;
    if (!isNew || askedForPattern.current === message.pattern || writing.current) return;
    askedForPattern.current = message.pattern;
    beatNews.current = true;
    fetchBeat();
  }

  function onMessage(m: BoxMessage) {
    if ('hello' in m) {
      boxSounds.current = Array.isArray(m.hello.sounds) ? m.hello.sounds : null;
      setHello({ engine: m.hello.engine, project: m.hello.project, addons: m.hello.addons, sensors: helloSensors(m.hello), serial: helloSerial(m.hello) });
      setLive((live) => ({ ...live, lit: [], keys: [] }));       // a box that just started has nothing held down
      playBoot(projectRef.current.screen.boot_text, projectRef.current.screen.logo);
      // Whose work is on this box? Asked once per connection, when the engine says it is up, so a box that was still starting answers too.
      if (boxSaid.current === null) {
        askedAt.current = performance.now();
        void connRef.current?.send({ cmd: 'dump' });
      }
      const started = connRef.current;
      if (started && !started.simulated) {
        setTimeout(() => { if (connRef.current === started && !writing.current) void started.send({ cmd: 'dump' }); }, AFTER_START_MS);
      }
    }
    else if ('ev' in m && m.ev === 'pad') onPad(m);
    else if ('ev' in m && m.ev === 'key') onKey(m);
    else if ('ev' in m && m.ev === 'knob') onKnob(m.k, m.t, m.mapped);
    else if ('ev' in m && (m.ev === 'swipe' || m.ev === 'shake' || m.ev === 'tap')) onGesture(m);
    else if ('recorded' in m) onRecorded(m);
    else if ('ack' in m) onAck(m);
    else if ('project' in m) onBoxProject(m.project);
    else if ('s' in m) onSensors(m.s);
    else if ('step' in m) onStep(m);
    else if ('beat' in m) onBeatChanged(m.beat);
    else if ('let_go' in m) {
      if (connRef.current?.simulated && typeof m.let_go.pad === 'number') virtualBox.letGoPad(m.let_go.pad);
      else if (connRef.current?.simulated && typeof m.let_go.sound === 'string') virtualBox.stop(m.let_go.sound);
    }
    else if ('heard' in m) { if (connRef.current?.simulated) virtualBox.play(m.heard.recipe, hitOf(m.heard, performance.timeOrigin + performance.now(), clipsRef.current)); }
    else if ('screen' in m) setLive((live) => ({ ...live, screen: asView((m.screen as { view?: unknown } | null)?.view) ?? live.screen }));
    else if ('err' in m) onBoxError(m.err.text);
    else if ('log' in m) setConsoleText((t) => (t + m.log + '\n').slice(-20000));
  }

  const simulatorUrl = simUrl(location.search);

  async function connect(open: () => Promise<BoxConnection> = BoxConnection.request, onFail = (e: Error) => alert(e.message)) {
    virtualBox.unlock();                                  // the click that connects also lets the pads here make sound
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
        for (const take of dumpWaiters.current) take(null);
        dumpWaiters.current.clear();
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
      } else if (carriedRef.current) setReplacement(true);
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
    boxSaid.current = null;
    running.current = null;                                // its errors are not about code run from here
    held.current.clear();
    askedAt.current = -ASK_GAP_MS;
    silent.current = false;
    markHolds(connRef.current && !connRef.current.simulated ? 'unknown' : 'ours');     // the virtual box starts with this page's project
    forgetNews();
    forgetPattern();
  }

  /** Nothing on the box is newer than the page. */
  function forgetNews() {
    beatNews.current = false;
    fetchTries.current = 0;
    clicksWaiting.current = [];
    clearTimeout(fetchTimer.current);
    clearTimeout(clickTimer.current);
  }

  function forgetPattern() {
    askedForPattern.current = null;
    wantPattern.current = false;
    clearTimeout(patternTimer.current);
    setBoxPattern(null);
  }

  function markHolds(work: BoxWork) {
    holdsRef.current = work;
    setHolds(work);
  }

  /** The ids of the saves a box may hold and still be the one this Chromebook saved to. */
  function rememberSaves(ids: string[]) {
    saves.current = ids;
    store('box_saves', ids);
  }

  /** True when Save to box writes this page's whole project: it was replaced here, or the box does not hold its last save
   *  (or has not said yet). Nothing on such a box is the page's, and it does not hear changes made here. */
  const appWins = () => replacedProject.current || holdsRef.current !== 'ours';

  /** The project with its team id, made here the first time a box or a file needs one. */
  function ensureTeam(): Project {
    const before = projectRef.current;
    const after = withTeam(before, newTeamId());
    if (after === before) return before;
    projectRef.current = after;
    if (pretendBase.current?.project === before) pretendBase.current = { ...pretendBase.current, project: after };   // an id is not work
    setProject((p) => (p === before ? after : withTeam(p, briefOf(after).team)));
    return after;
  }

  /** Remember that work was made with no real box, so Save to box writes all of it to the next one. */
  function keepForRealBox(yes: boolean) {
    store('pretend_work', yes);
    carriedRef.current = yes;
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
      setVirtualNote(error ? `The full virtual box could not start: ${error.message}.` : 'The full virtual box needs WebAssembly and workers.');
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
      sendChange(path, value);
    } catch (e) {
      console.warn(e);
    }
  }

  /** A change on this page, for the box. Until the box says whose work it holds, the change waits here. */
  function sendChange(path: string, value: unknown) {
    if (holdsRef.current === 'unknown') {
      held.current.delete(path);                           // the newest change goes last
      held.current.set(path, value);
      return askWhose();
    }
    if (holdsRef.current !== 'ours' && path.startsWith('beat.')) setReplacement(true);     // this box never hears it, so no box's beat may replace it
    if (appWins() || waitsForSave(path, value, boxSounds.current)) return;
    const box = connRef.current;                           // not conn: clicks that waited come through the box's message handler
    if (box) sentSets.current[path] = (sentSets.current[path] ?? 0) + 1;
    editedSinceDump.current.add(path.startsWith('sounds.') ? `sounds.${path.split('.')[1]}` : path.startsWith('beat.') ? 'beat' : path);
    void box?.send({ set: path, v: value });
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
      forgetNews();
      held.current.clear();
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
    const next = chooseStartingPoint(id, project, code, confirm, beatNews.current);
    if (!next) return;
    setReplacement(true);
    setProject(next.project);
    setCode(next.code);
    replaceClips({});
    startOver();
  }

  /** Start over for a new team: clear what this Chromebook keeps, then load Studio fresh. */
  function clearEverything() {
    if (writing.current) {
      alert('Wait for the box to finish saving before you start over.');
      return;
    }
    if (!confirm(CLEAR_QUESTION)) return;
    void clearAll().then(() => location.reload());
  }

  /** What missions 2, 4 and 7 remember is about the project that was just replaced. */
  function startOver() {
    mark({ soundSaved: false, knobTargets: {} });
    setLastSavedDemo(null);
    forgetPattern();
  }

  /** A sound as the real box has it: its own copy (from its last dump) unless this page changed it since. */
  function recipeLikeBox(name: string): Project['sounds'][string] | undefined {
    const box = boxSaid.current as Project | null;
    const fromBox = !editedSinceDump.current.has(`sounds.${name}`) ? box?.sounds?.[name] : undefined;
    return fromBox ?? projectRef.current.sounds[name];
  }

  /** The beat as the real box plays it: its own copy unless this page changed the beat since its last dump. */
  function beatLikeBox(): Project['beat'] {
    const box = boxSaid.current as Project | null;
    return !editedSinceDump.current.has('beat') && box?.beat?.patterns ? box.beat : projectRef.current.beat;
  }

  /** Play through this computer what the real box just played (a pad or a beat step). */
  function playLikeBox(name: string) {
    const recipe = recipeLikeBox(name);
    if (!recipe) return;
    virtualBox.play(recipe, { name, clip: clipsRef.current[recipe.clip?.replace(/\.wav$/, '') ?? ''] });
  }

  function playSound(name: string, where: 'box' | 'here' = conn ? 'box' : 'here') {
    const onBox = !boxSounds.current || boxSounds.current.includes(name);     // a new sound plays here until it is saved
    if (where === 'box' && conn && onBox) conn.send({ cmd: 'play', sound: name });
    else virtualBox.play(project.sounds[name], { name, clip: clipsRef.current[project.sounds[name]?.clip?.replace(/\.wav$/, "") ?? ""] });
  }

  /** Play here while a button is held: a sound that holds rings until the button comes up. */
  function holdSound(name: string, down: boolean) {
    const recipe = project.sounds[name];
    if (!recipe) return;
    if (down) virtualBox.play(recipe, { name, held: true, clip: clipsRef.current[recipe.clip?.replace(/\.wav$/, '') ?? ''] });
    else if (recipe.wave !== 'clip') virtualBox.stop(name);          // a recording plays to its end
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
    setWroteNote('');
    const errorsBefore = errorCount.current;
    try {
      const files = await prepare(active);
      if (connRef.current !== active) throw new Error('The box disconnected. Connect it and try again.');
      setVerifiedCode(null);
      const preserved = await saveFiles(active, files);
      sentSets.current = {};                 // the box restarts: what it has not answered it never will
      if (connRef.current !== active) throw new Error('The box disconnected. Connect it and try again.');
      setConsoleText((t) => t + `\n--- ${label}: done, box restarting ---\n`);
      running.current = { code, box };
      const recordingNote = preserved.length ? ' Kept recordings changed on the box.' : '';
      setWroteNote(`${label === 'Run' ? 'Your code is on the box.' : 'Saved.'} ${active.simulated ? 'Open Play to see it start.' : 'The box is starting.'}${recordingNote}`);
      clearTimeout(wroteTimer.current);
      wroteTimer.current = setTimeout(() => setWroteNote(''), WROTE_MS);
      onSaved?.();
      if (preserved.length) setBoxNote('Kept recordings changed on the box. This Chromebook may have older copies.');
      setTimeout(() => {
        if (connRef.current === active && writeGeneration.current === generation && errorCount.current === errorsBefore) {
          setVerifiedCode(code);
          setHistory((h) => remember(h, code, new Date().toISOString(), box));
        }
      }, active.simulated ? STUCK_MS + RUN_CHECK_MS : RUN_CHECK_MS);
    } catch (e) {
      const message = saveFailureWords((e as Error).message);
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

  async function requestBoxProject(active: BoxConnection): Promise<unknown> {
    let timer: ReturnType<typeof setTimeout> | undefined;
    let take = (_boxProject: unknown) => {};
    const reply = new Promise<unknown>((resolve) => {
      take = resolve;
      dumpWaiters.current.add(resolve);
      timer = setTimeout(() => resolve(null), 1500);
    });
    try {
      await active.send({ cmd: 'dump' });
      return await reply;
    } finally {
      clearTimeout(timer);
      dumpWaiters.current.delete(take);
    }
  }

  function writeProject(label: 'Save to box' | 'Run') {
    if (!clipsLoaded) return;
    let saved: Project;
    let onBox: object;
    const save = newTeamId();
    return writeToBox(label, async (active) => {
      const before = ensureTeam();
      const shown = holdsRef.current;                      // what the page says the box holds, before it is asked again
      const reply = await requestBoxProject(active);
      const work = workOn(before, reply);
      // Run gets code off the box that is stuck in a loop and can't answer: what it holds was said when it was plugged in.
      const stuck = label === 'Run' && work === 'unknown' && shown === 'ours' && reply === null;
      const ask = !stuck && mustAsk(work, shown, replacedProject.current, silent.current);
      silent.current = work === 'unknown';
      if (ask && work !== 'ours') throw new Error(pressAgain(work));       // nothing is written yet
      if (replacedProject.current || work !== 'ours') {
        saved = projectRef.current;
      } else {
        if (projectRef.current !== before) throw new Error('The project changed while reading the box. Try again.');
        const taken = takeBoxBeat(before, reply, boxSounds.current);
        if (!taken) throw new Error('The box did not send its beat. Press Save to box again.');
        saved = [...held.current].reduce((p, [path, value]) => (path.startsWith('beat.') ? setPath(p, path, value) : p), taken);
      }
      setProject((current) => current === before ? saved : current);
      held.current.clear();                                // they are in this save
      if (!active.simulated) rememberSaves(withTry(saves.current!, save));
      setReplacement(true);                                // if this breaks off, the box starts with its old project: the next try writes ours
      onBox = active.simulated ? saved : withSave(saved, save);
      const boxRecording: BoxFile['boxRecording'] = work === 'other' || work === 'none' ? 'replace' : 'preserve';
      const recordings = clipFilesForBox(saved.sounds, clipsRef.current).map((file) => ({ ...file, boxRecording }));
      return [...recordings, { path: '/project.json', data: JSON.stringify(onBox, null, 1) }, { path: '/my_box.py', data: code }];
    }, () => {
      setReplacement(false);
      markHolds('ours');
      boxSaid.current = onBox;
      forgetNews();
      forgetPattern();
      if (!connRef.current?.simulated) {
        rememberSaves([save]);
        savedBeat.current = saved.beat;
        store('box_beat', saved.beat);
        keepForRealBox(false);
      }
      setLastSavedDemo(demoDetails(saved));
      if (teamSoundOnPad(saved, starterFor(saved))) mark({ soundSaved: true });
    });
  }
  const saveAll = () => writeProject('Save to box');
  // The whole project too: the box restarts from its disk, so a beat that was never saved would be gone.
  const runCode = () => writeProject('Run');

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
    if (!isUntouched(project, code) && !confirm(REPLACE_QUESTION)) return null;
    const imported = importedHere(result.file.project, projectRef.current);
    setReplacement(true);
    if (boxSaid.current !== null) markHolds(workOn(imported, boxSaid.current));     // it may be this box's own team after all
    setProject(imported);
    replaceClips(result.clips);
    if (result.file.code) setCode(result.file.code);
    setAiLog(result.file.aiLog);
    startOver();
    return null;
  }

  // With nothing remembered, the code the team's box starts with: it always works.
  const goBackTo = lastWorking(history, project.personality)?.code ?? starterCodeFor(project);
  const goBack = () => {
    setCode(goBackTo);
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

  const canGoBack = goBackTo !== code;
  const note = saveNote({ connected: !!conn, simulated: !!conn?.simulated, holds, carried, replaced: replaced && !busy });
  const kind = shownBox(project);

  return (
    <div class="shell">
      <header class="top">
        <div class="brand"><span class="mark"><i /><i /><i /><i /></span>313 STUDIO</div>
        <strong>{shownName(project)}</strong>
        {kind && <span class="hint">{kind}</span>}
        <span class="spacer" />
        {/* In the header, so nothing on the page moves under a mouse when it goes away. */}
        <span class="hint" role="status"><b>{wroteNote}</b></span>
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
            <button key={id} aria-current={panel === id ? 'page' : undefined} onClick={() => openPanel(id)}>{label}</button>
          ))}
          <a class="nav-link" href="lessons/index.html" target="_blank" rel="noopener">Lessons (opens a new tab)</a>
          <MissionsRail state={missionState} earned={earnedNow} />
        </nav>
        <main ref={mainPart}>
          {note && <p class="hint" role="status"><b>{note.lead}</b> {note.next}</p>}
          {conn && !conn.simulated && hello && engineIsOld(hello.engine) && <p class="hint" role="status"><b>{OLD_ENGINE_NOTE}</b></p>}
          {virtual && <p class="hint" role="status">{virtualNote} You can still play the pads.</p>}
          {writeError && <div class="errcard" role="alert">{writeError}</div>}
          {clipNote && <p class="hint" role="alert">{clipNote}</p>}
          <PanelView
            panel={panel} project={project} live={live} boxPattern={boxPattern} code={code} connected={!!conn}
            pluggedAddons={hello?.addons ?? []} sensors={sensors} serial={conn ? (hello?.serial ?? null) : null} boxNote={boxNote} consoleText={consoleText} error={error}
            busy={busy} aiLog={aiLog} aiDraft={aiDraft} canGoBack={canGoBack}
            earned={earnedNow} onStartFrom={startFrom}
            onChange={change} onClickStep={clickStep} onBrief={changeBrief} onPlay={playSound} onHold={holdSound} onCode={setCode} onRun={runCode} onGoBack={goBack}
            onClearError={() => setError(null)} onLog={addLog} onRecordOnBox={recordOnBox}
            onAiDraft={(change) => setAiDraft((d) => ({ ...d, ...(typeof change === 'function' ? change(d) : change) }))}
            soundDraft={soundDraft}
            onSoundDraft={(change) => setSoundDraft((d) => ({ ...d, ...(typeof change === 'function' ? change(d) : change) }))}
            onAddSound={addSound} onClip={addClip}
            onBoxProject={conn && !appWins() && !busy ? () => requestBoxProject(conn) : undefined}
            onUsed={markAnswerUsed}
            onBeatTransport={(action) => conn?.send({ cmd: 'beat', action })}
            onHand={conn ? (conn.simulated ? (hand) => conn.send({ hand }) : hereHand) : virtualHand}
            realBox={!!conn && !conn.simulated}
            onExportProject={exportFile}
            onImportProject={importFile}
            onExportAiLog={() => downloadText('ai-log.txt', exportAiLog(shownName(project), aiLog), 'text/plain')}
            onClearAll={clearEverything}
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
