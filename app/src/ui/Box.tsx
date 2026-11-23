import { useRef, useState } from 'preact/hooks';
import type { Project } from '../project/types';
import { hasStartingProject, STARTING_CODE } from '../project/starter';
import { ShowCode } from './ShowCode';
import { checkedOf, textOf } from './fromEvent';
import { getTeamCode, setTeamCode } from '../ai/teamCode';
import { briefOf, type Brief } from '../project/brief';
import { BriefFields } from './BriefFields';
import { Sparks } from './Sparks';
import { KEPT_FIELD_ID, LogEntryForm } from './LogEntryForm';
import { PitchHelp } from './PitchHelp';
import { outsideEntry } from '../ai/aiLog';
import type { AiLogEntry } from '../ai/promptPack';

export const STARTING_POINTS = [
  ['beat_machine', 'Beat machine', 'Ships on the box. Pads, beat, knobs.'],
  ['pocket_synth', 'Pocket synth', 'Play a scale with the pads and bend notes with tilt.'],
  ['midi_controller', 'MIDI controller', 'Play other instruments from the box.'],
  ['rhythm_game', 'Rhythm game', 'Hit the pad the screen shows before the bar ends.'],
  ['addon_mod', 'Add-on mods', 'The screen says which sensor is plugged in. The library opens at 3:30.'],
] as const;

/** The starting point cards. The beat machine only counts as picked. Every other card loads its own project and
 *  code, and onStartFrom asks the team first. */
export function StartingPoints(props: {
  project: Project;
  onChange: (path: string, value: unknown) => void;
  onBrief: (brief: Brief) => void;
  onStartFrom: (id: string) => void;
}) {
  const brief = briefOf(props.project);
  function pick(id: string) {
    if (hasStartingProject(id)) {
      props.onStartFrom(id);
      return;
    }
    props.onChange('personality', id);
    if (!brief.picked) props.onBrief({ ...brief, picked: true });   // mission 6, even when it stays the beat machine
  }
  return (
    <div class="grid2" role="radiogroup" aria-label="Starting point">
      {STARTING_POINTS.map(([id, title, text]) => (
        <button
          key={id}
          class="card choice"
          role="radio"
          aria-checked={props.project.personality === id}
          onClick={() => pick(id)}
        >
          <b>{title}</b><span class="hint">{text}</span>
        </button>
      ))}
    </div>
  );
}

/** Missions a team finishes before it may wipe the starter the workshops teach with. */
const UNLOCK_AFTER = [1, 2, 3, 4, 5];

/** The sixth starting point. It replaces the project, so it opens only after mission 5. */
export function StartFromNothing(props: { earned: number[]; onStart: () => void }) {
  const open = UNLOCK_AFTER.every((id) => props.earned.includes(id));
  if (!open) {
    return (
      <div class="card choice">
        <b>Start from nothing</b><span class="hint">Opens after mission 5.</span>
      </div>
    );
  }
  return (
    <button class="card choice" onClick={props.onStart}>
      <b>Start from nothing</b><span class="hint">Every pad plays one plain note, and the screen shows what you touch. Build the rest. Then press Save to box.</span>
    </button>
  );
}

export function Box(props: {
  project: Project;
  aiCount: number;
  onChange: (path: string, value: unknown) => void;
  /** The brief is app data: it changes here and reaches the box only with Save to box. */
  onBrief: (brief: Brief) => void;
  onExport: () => string | null;
  onImport: (text: string) => string | null;
  onExportAiLog: () => void;
  onLog: (entry: AiLogEntry) => void;
  onLoadCode: (code: string) => void;
  earned: number[];
  onStartFrom: (id: string) => void;
}) {
  const { project } = props;
  const brief = briefOf(project);
  const picker = useRef<HTMLInputElement>(null);
  const [importError, setImportError] = useState<string | null>(null);
  const [exportNote, setExportNote] = useState<string | null>(null);
  const [teamCode, setCode] = useState(getTeamCode);
  const [logRequest, setLogRequest] = useState('');
  const [logKept, setLogKept] = useState('');
  const [logNote, setLogNote] = useState<string | null>(null);

  /** From the pitch panel: start an AI log entry with what they asked, and move to "What did you keep". */
  function startLogEntry(request: string) {
    setLogRequest(request);
    setLogNote(null);
    requestAnimationFrame(() => document.getElementById(KEPT_FIELD_ID)?.focus());
  }

  function addLogEntry() {
    props.onLog(outsideEntry(logRequest, logKept));
    setLogRequest('');
    setLogKept('');
    setLogNote('Added to your AI log.');
  }

  async function chosen(e: Event) {
    const file = (e.target as HTMLInputElement).files?.[0];
    if (!file) return;
    setImportError(props.onImport(await file.text()));
    (e.target as HTMLInputElement).value = '';
  }

  return (
    <>
      <h1>Box</h1>
      <label class="slider" style={{ maxWidth: '320px' }}>
        <span>Team or product name</span>
        <input
          type="text"
          maxLength={30}
          value={project.name}
          onInput={(e) => props.onChange('name', textOf(e))}
        />
      </label>
      <label class="slider" style={{ maxWidth: '320px' }}>
        <span><span>Volume</span><b>{Math.round(project.volume * 100)}%</b></span>
        <input
          type="range"
          min={0}
          max={1}
          step={0.01}
          value={project.volume}
          onInput={(e) => props.onChange('volume', Number(textOf(e)))}
        />
      </label>
      <label class="slider" style={{ maxWidth: '320px' }}>
        <span>AI helper team code</span>
        <input
          type="text"
          maxLength={12}
          autocomplete="off"
          value={teamCode}
          onInput={(e) => {
            const code = textOf(e).toUpperCase();
            setCode(code);
            setTeamCode(code);
          }}
        />
      </label>
      <p class="hint">The code is on the card a mentor gave your team. It is saved on this Chromebook and sent with each ask, so the helper counts asks per team.</p>
      <p class="hint">On batteries the box plays at half of this volume at most.</p>

      <BriefFields brief={brief} onBrief={props.onBrief} />
      <PitchHelp project={project} onAddToLog={startLogEntry} />

      <h2>Starting point</h2>
      <p class="hint">Every card but the beat machine loads its own sounds, pads and code. It asks before it replaces yours.</p>
      <StartingPoints project={project} onChange={props.onChange} onBrief={props.onBrief} onStartFrom={props.onStartFrom} />
      <div class="grid2">
        <StartFromNothing earned={props.earned} onStart={() => props.onStartFrom('toolkit')} />
      </div>
      <div class="row">
        <button class="btn" onClick={() => props.onLoadCode(STARTING_CODE[project.personality] ?? STARTING_CODE.beat_machine)}>
          Load the my_box.py for this starting point
        </button>
        <span class="hint">
          This replaces the code on the Code page. Your last working version stays in "Back to last working".
        </span>
      </div>

      <Sparks />

      <label class="row">
        <input
          type="checkbox"
          checked={project.demo_lock === true}
          onChange={(e) => props.onChange('demo_lock', checkedOf(e))}
        />
        Demo lock: only the pads and PLAY work, so nothing changes by accident
      </label>

      <h2>Keep your work</h2>
      <div class="row">
        <button class="btn" onClick={() => setExportNote(props.onExport())}>Export project file</button>
        <button class="btn" onClick={() => picker.current?.click()}>Import project file</button>
        <button class="btn" disabled={props.aiCount === 0} onClick={props.onExportAiLog}>Export AI log ({props.aiCount})</button>
        <input ref={picker} type="file" accept=".json,application/json" hidden onChange={chosen} />
      </div>
      <LogEntryForm
        request={logRequest} kept={logKept} onAdd={addLogEntry}
        onRequest={(t) => { setLogRequest(t); setLogNote(null); }} onKept={setLogKept}
      />
      {logNote && <p class="hint" role="status">{logNote}</p>}
      {importError && <div class="errcard" role="alert">{importError}</div>}
      {exportNote && <p class="hint" role="status">{exportNote}</p>}
      <ShowCode
        lines={[`"name": "${project.name}",`, `"volume": ${project.volume},`, `"demo_lock": ${project.demo_lock === true}`]}
      />
    </>
  );
}
