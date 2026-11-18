import type { Project } from '../project/types';
import { MappingEditor } from './MappingEditor';
import { ShowCode } from './ShowCode';

const KNOBS = [['tone', 'TONE knob'], ['decay', 'DECAY knob'], ['fx', 'FX knob']] as const;

export function Knobs(props: { project: Project; onChange: (path: string, value: unknown) => void }) {
  return (
    <>
      <h1>Knobs</h1>
      <p class="hint">Choose what each knob changes. Turn the knob on the box to try it.</p>
      <div class="grid2">
        {KNOBS.map(([key, title]) => (
          <MappingEditor
            key={key} title={title} mapping={props.project.knobs[key]}
            onChange={(m) => props.onChange(`knobs.${key}`, m)}
          />
        ))}
      </div>
      <ShowCode
        lines={KNOBS.map(([key]) => `box.knobs.${key}   # 0.0 to 1.0, now set to change ${props.project.knobs[key].target}`)}
      />
    </>
  );
}
