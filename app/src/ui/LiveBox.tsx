import type { Project } from '../project/types';
import type { Hand } from '../serial/link';
import { BoxModel } from './BoxModel';
import type { View } from './Oled';

export interface Live {
  lit: number[];
  knobs: [number, number, number];
  tilt: [number, number];
  prox: number;
  light: number;
  last: string;
  step: number;
  keys: string[];
  screen: View | null;       // what the OLED shows, or null before the box has sent it
  splash: Uint8Array | null;       // the boot animation frame to show on the screen, while it plays
}

/** The live picture of the box: press a real pad and it lights here. Clicking a pad plays it (virtual or real). */
export function LiveBox(props: { project: Project; live: Live; onPad: (n: number) => void; onHand?: (hand: Hand) => void }) {
  const { project, live } = props;
  return (
    <>
      <div class="row" style={{ justifyContent: 'space-between' }}>
        <h1>Your box, live</h1>
        <span class="hint">
          {props.onHand
            ? 'Press the pads and keys here, and drag a knob up or down.'
            : 'Press anything on the box and watch it light up here.'}
        </span>
      </div>
      <div class="row" style={{ alignItems: 'flex-start', gap: '28px' }}>
        <BoxModel project={project} live={live} onPad={props.onPad} onHand={props.onHand} />
        <div style={{ display: 'grid', gap: '12px', minWidth: '260px' }}>
          {(['TONE', 'DECAY', 'FX'] as const).map((k, i) => (
            <div class="card" key={k}>
              <div class="row" style={{ justifyContent: 'space-between' }}>
                <b>{k}</b>
                <span class="hint">{Math.round(live.knobs[i] * 100)}%</span>
              </div>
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
