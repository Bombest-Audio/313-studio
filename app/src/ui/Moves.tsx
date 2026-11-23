import type { Action, Project } from '../project/types';
import { ACTIONS, actionCode } from '../project/options';
import { MappingEditor } from './MappingEditor';
import type { Sensor } from '../project/sensors';
import { sensorNote } from './sensorNote';
import { ShowCode } from './ShowCode';

export function ActionPicker(props: { label: string; value: Action; onChange: (a: Action) => void }) {
  return (
    <label class="slider">
      <span>{props.label}</span>
      <select value={props.value} onChange={(e) => props.onChange((e.target as HTMLSelectElement).value as Action)}>
        {ACTIONS.map((a) => <option key={a.value} value={a.value}>{a.label}</option>)}
      </select>
    </label>
  );
}

export function Moves(props: { project: Project; onChange: (path: string, value: unknown) => void; sensors?: Sensor[] | null }) {
  const { moves } = props.project;
  const note = sensorNote(props.sensors ?? null, 'motion');
  return (
    <>
      <h1>Moves</h1>
      <p class="hint">Tilt, shake and tap the box.</p>
      {note && <p class="hint" role="status">{note}</p>}
      <div class="seg" role="group" aria-label="When do moves work">
        <button aria-pressed={moves.when === 'live'} onClick={() => props.onChange('moves.when', 'live')}>
          While holding LIVE
        </button>
        <button aria-pressed={moves.when === 'always'} onClick={() => props.onChange('moves.when', 'always')}>Always</button>
      </div>
      <div class="grid2">
        <MappingEditor
          title="Tilt left and right" tilt mapping={moves.tilt_x}
          onChange={(m) => props.onChange('moves.tilt_x', m)}
        />
        <MappingEditor
          title="Tilt back and forward" tilt mapping={moves.tilt_y}
          onChange={(m) => props.onChange('moves.tilt_y', m)}
        />
        <ActionPicker label="Shake does" value={moves.shake} onChange={(a) => props.onChange('moves.shake', a)} />
        <ActionPicker label="Tap does" value={moves.tap} onChange={(a) => props.onChange('moves.tap', a)} />
      </div>
      <ShowCode lines={[
        '@box.on_shake',
        'def shaken():',
        `    ${actionCode(moves.shake)}`,
        '',
        '@box.on_tap',
        'def tapped():',
        `    ${actionCode(moves.tap)}`,
      ]} />
    </>
  );
}
