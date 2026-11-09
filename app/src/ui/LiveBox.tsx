import type { Project } from '../project/types';

export interface Live {
  lit: number[];
  knobs: [number, number, number];
  tilt: [number, number];
  prox: number;
  light: number;
  last: string;
  step: number;
}

const label = (s: string | null) => (s ?? '').replace(/_/g, ' ').toUpperCase();

/** The live picture of the box: press a real pad and it lights here. Clicking a pad plays it (virtual or real). */
export function LiveBox(props: { project: Project; live: Live; onPad: (n: number) => void }) {
  const { project, live } = props;
  return (
    <>
      <div class="row" style={{ justifyContent: 'space-between' }}>
        <h1>Your box, live</h1>
        <span class="hint">Press anything on the box and watch it light up here.</span>
      </div>
      <div class="row" style={{ alignItems: 'flex-start', gap: '28px' }}>
        <div class="pads" role="group" aria-label="Pads">
          {project.pads.map((s, n) => (
            <button key={n} class={'pad' + (live.lit.includes(n) ? ' lit' : '')} aria-label={`Pad ${n + 1}: ${s ?? 'empty'}`} onClick={() => props.onPad(n)}>
              {label(s)}
            </button>
          ))}
        </div>
        <div style={{ display: 'grid', gap: '12px', minWidth: '260px' }}>
          {(['TONE', 'DECAY', 'FX'] as const).map((k, i) => (
            <div class="card" key={k}>
              <div class="row" style={{ justifyContent: 'space-between' }}><b>{k}</b><span class="hint">{Math.round(live.knobs[i] * 100)}%</span></div>
              <div class="meter"><i style={{ width: `${live.knobs[i] * 100}%` }} /></div>
            </div>
          ))}
          <div class="card">
            <b>Tilt</b>
            <div class="hint">Right {live.tilt[0].toFixed(2)} · Forward {live.tilt[1].toFixed(2)}</div>
          </div>
          <div class="card">
            <b>Hand distance</b>
            <div class="meter"><i style={{ width: `${live.prox * 100}%`, background: 'var(--blue)' }} /></div>
          </div>
          <div class="card">
            <span class="hint">Last thing you did</span>
            <div style={{ color: 'var(--amber)', fontWeight: 700 }}>{live.last || '-'}</div>
          </div>
        </div>
      </div>
    </>
  );
}
