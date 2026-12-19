import { useRef, useState } from 'preact/hooks';
import type { Project } from '../project/types';
import { hasNoSensors, type Sensor } from '../project/sensors';
import { starterCodeFor } from '../project/starter';
import { BOXES, MORE_POINTS, shownName, type StartingPoint } from '../project/boxes';
import { ShowCode } from './ShowCode';
import { checkedOf, textOf } from './fromEvent';
import { briefOf, type Brief } from '../project/brief';
import { BriefFields } from './BriefFields';
import { Sparks } from './Sparks';
import { KEPT_FIELD_ID, LogEntryForm } from './LogEntryForm';
import { PitchHelp } from './PitchHelp';
import { outsideEntry } from '../ai/aiLog';
import type { AiLogEntry } from '../ai/promptPack';

interface BoxParts {
  sensors?: Sensor[] | null;       // built-in sensors the box reported; null when not known
  pluggedAddons?: string[];
  serial?: string | null;          // the serial number burned into the connected box; null when there is none
}

/** The add-on card stays away on a box with no sensors, unless one is plugged in or the team already picked it. */
export function pointsFor(project: Project, { sensors = null, pluggedAddons = [] }: BoxParts) {
  const addons = !hasNoSensors(sensors) || pluggedAddons.length > 0;
  return MORE_POINTS.filter(({ id }) => id !== 'addon_mod' || addons || project.personality === id);
}

/** One group of starting point cards. Clicking the card a team already has keeps its work and counts as picked. Plain
 *  buttons, not radio buttons: an arrow key must never switch boxes. No card is marked until the team picks one. */
export function StartingPoints(props: {
  label: string;
  points: readonly StartingPoint[];
  columns: number;
  project: Project;
  onBrief: (brief: Brief) => void;
  onStartFrom: (id: string) => void;
}) {
  const brief = briefOf(props.project);
  function pick(id: string) {
    if (props.project.personality !== id) {
      props.onStartFrom(id);
      return;
    }
    if (!brief.picked) props.onBrief({ ...brief, picked: true });   // mission 6, even when it stays the same box
  }
  return (
    <div
      class="grid2" role="group" aria-label={props.label}
      style={{ gridTemplateColumns: `repeat(${props.columns}, minmax(0, 1fr))` }}
    >
      {props.points.map(({ id, title, text, sign }) => {
        const picked = brief.picked && props.project.personality === id;
        return (
          <button key={id} class="card choice" aria-pressed={picked} onClick={() => pick(id)}>
            <b>{title}</b>
            <span class="hint">{text}</span>
            {sign && <span class="hint">Table sign {sign}</span>}
            {picked && <b>Picked</b>}
          </button>
        );
      })}
    </div>
  );
}

/** Missions a team finishes before it may wipe the starter the workshops teach with. */
const UNLOCK_AFTER = [1, 2, 3, 4, 5];

/** The last starting point. It replaces the project, so it opens only after mission 5. */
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

export function Box(props: BoxParts & {
  project: Project;
  aiCount: number;
  onChange: (path: string, value: unknown) => void;
  /** The brief is app data: it changes here and reaches the box only with Save to box. */
  onBrief: (brief: Brief) => void;
  onExport: () => string | null;
  onImport: (text: string) => string | null;
  onExportAiLog: () => void;
  onClearAll: () => void;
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
      {props.serial && <p class="hint">This is box <b>{props.serial}</b>.</p>}
      <h2>Pick your box</h2>
      <p class="hint">Click your own box any time: it keeps your work. Another box replaces your sounds, pads and code. It asks first if you changed something.</p>
      <StartingPoints label="Pick your box" points={BOXES} columns={2} project={project} onBrief={props.onBrief} onStartFrom={props.onStartFrom} />
      <details>
        <summary style={{ minHeight: '44px', padding: '12px 0', cursor: 'pointer' }}>More starting points</summary>
        <div style={{ display: 'grid', gap: '12px' }}>
          <StartingPoints label="More starting points" points={pointsFor(project, props)} columns={2} project={project} onBrief={props.onBrief} onStartFrom={props.onStartFrom} />
          <div class="grid2">
            <StartFromNothing earned={props.earned} onStart={() => props.onStartFrom('toolkit')} />
          </div>
        </div>
      </details>
      <div class="row">
        <button class="btn" onClick={() => props.onLoadCode(starterCodeFor(project))}>
          Load the my_box.py this box started with
        </button>
        <span class="hint">
          This replaces the code on the Code page. Your last working version stays in "Back to last working".
        </span>
      </div>

      <label class="slider" style={{ maxWidth: '320px' }}>
        <span>Team or product name</span>
        <input
          type="text"
          maxLength={30}
          value={shownName(project)}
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
      {!hasNoSensors(props.sensors ?? null) && <p class="hint">On batteries the box plays at half of this volume at most.</p>}

      <BriefFields brief={brief} onBrief={props.onBrief} />
      <PitchHelp project={project} onAddToLog={startLogEntry} />

      <Sparks sensors={props.sensors ?? null} />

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
      <h2>Start over</h2>
      <div class="row">
        <button class="btn" onClick={props.onClearAll}>Clear missions and start over</button>
        <span class="hint">For a new team on this Chromebook. Export your project first if you want to keep it.</span>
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
