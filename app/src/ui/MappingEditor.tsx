import type { Mapping } from '../project/types';
import { findTarget, mappingFor, TARGETS } from '../project/options';

/** Pick what something controls, and how far. Used by the Knobs, Moves and Hand panels. */
export function MappingEditor(props: {
  title: string;
  mapping: Mapping;
  tilt?: boolean;
  onChange: (m: Mapping) => void;
}) {
  const { mapping } = props;
  const option = findTarget(mapping.target);
  const lo = props.tilt && mapping.target.endsWith('.pitch') ? -12 : option?.min ?? 0;
  const hi = props.tilt && mapping.target.endsWith('.pitch') ? 12 : option?.max ?? 1;
  const step = hi - lo > 20 ? 1 : 0.01;
  const unit = props.tilt && mapping.target.endsWith('.pitch') ? ' semitones' : '';

  return (
    <div class="card" role="group" aria-label={props.title} style={{ display: 'grid', gap: '10px' }}>
      <h2>{props.title}</h2>
      <label class="slider">
        <span>Changes</span>
        <select
          value={mapping.target}
          onChange={(e) => props.onChange(mappingFor((e.target as HTMLSelectElement).value, props.tilt))}
        >
          {TARGETS.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
        </select>
      </label>
      {mapping.target !== 'none' && (
        <div class="grid2">
          <label class="slider">
            <span><span>Lowest</span><b>{mapping.min}{unit}</b></span>
            <input type="range" min={lo} max={hi} step={step} value={mapping.min}
              onInput={(e) => props.onChange({ ...mapping, min: Number((e.target as HTMLInputElement).value) })} />
          </label>
          <label class="slider">
            <span><span>Highest</span><b>{mapping.max}{unit}</b></span>
            <input type="range" min={lo} max={hi} step={step} value={mapping.max}
              onInput={(e) => props.onChange({ ...mapping, max: Number((e.target as HTMLInputElement).value) })} />
          </label>
        </div>
      )}
    </div>
  );
}
