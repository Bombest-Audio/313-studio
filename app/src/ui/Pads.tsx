import { useState } from 'preact/hooks';
import type { Project } from '../project/types';
import { padGridOrder } from './boxLayout';
import { ShowCode } from './ShowCode';

export function Pads(props: {
  project: Project;
  onChange: (path: string, value: unknown) => void;
  onPlay: (name: string, where?: 'box' | 'here') => void;
}) {
  const [sel, setSel] = useState(0);
  const names = Object.keys(props.project.sounds);
  const current = props.project.pads[sel];

  return (
    <>
      <h1>Pads</h1>
      <p class="hint">Pick a pad, then pick the sound it plays.</p>
      <div class="row" style={{ alignItems: 'flex-start', gap: '28px' }}>
        <div class="pads" role="group" aria-label="Pads">
          {padGridOrder().map((n) => [n, props.project.pads[n]] as const).map(([n, s]) => (
            <button
              key={n} class={'pad' + (n === sel ? ' lit' : '')} aria-pressed={n === sel}
              aria-label={`Pad ${n + 1}: ${s ?? 'empty'}`} onClick={() => setSel(n)}
            >
              <small>{n + 1}</small> {(s ?? '').replace(/_/g, ' ').toUpperCase()}
            </button>
          ))}
        </div>
        <div style={{ display: 'grid', gap: '10px', minWidth: '240px' }}>
          <h2>Pad {sel + 1}</h2>
          <div class="soundlist" role="group" aria-label="Sound for this pad">
            <button aria-pressed={current === null} onClick={() => props.onChange(`pads.${sel}`, null)}>empty</button>
            {names.map((n) => (
              <button key={n} aria-pressed={n === current} onClick={() => props.onChange(`pads.${sel}`, n)}>
                {n.replace(/_/g, ' ')}
              </button>
            ))}
          </div>
          <button class="btn" disabled={!current} onClick={() => current && props.onPlay(current, 'here')}>Hear it</button>
        </div>
      </div>
      <ShowCode lines={[`box.pads.assign(${sel}, ${current ? `"${current}"` : 'None'})`]} />
    </>
  );
}
