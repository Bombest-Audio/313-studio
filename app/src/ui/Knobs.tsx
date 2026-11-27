import type { Project } from '../project/types';
import { MappingEditor } from './MappingEditor';
import { ShowCode } from './ShowCode';

// Knobs go by number, from the left. Each has a name in project.json and a name in my_box.py.
const KNOBS = [['tone', 'Knob 1', 'one'], ['decay', 'Knob 2', 'two'], ['fx', 'Knob 3 with SHIFT', 'three']] as const;

export function Knobs(props: { project: Project; onChange: (path: string, value: unknown) => void }) {
  return (
    <>
      <h1>Knobs</h1>
      <p class="hint">Choose what each knob changes. Knob 1 is the one on the far left. On the board they are marked TONE, DECAY and FX. Knob 3 alone is the box volume: hold SHIFT to use it for the job you pick here. Turn a knob on the box to try it.</p>
      <div class="grid2">
        {KNOBS.map(([key, title]) => (
          <MappingEditor
            key={key} title={title} mapping={props.project.knobs[key]}
            onChange={(m) => props.onChange(`knobs.${key}`, m)}
          />
        ))}
      </div>
      <ShowCode
        lines={KNOBS.map(([key, , name]) => `box.knobs.${name}   # 0.0 to 1.0, now set to change ${props.project.knobs[key].target}`)}
      />
    </>
  );
}
