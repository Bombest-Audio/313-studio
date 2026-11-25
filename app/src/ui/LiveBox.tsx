import type { Project } from '../project/types';
import type { Hand } from '../serial/link';
import { BoxModel } from './BoxModel';
import { lacksSensor, type Sensor } from '../project/sensors';
import type { Live } from './live';

/** The line above the picture. With no box nothing drives the picture's screen, so it stays still: say so. */
export function liveBoxHint(connected: boolean, pressable: boolean): string {
  if (!connected) return 'Press the pads and keys here. Plug in your box to see its screen change.';
  if (pressable) return 'Press the pads and keys here, and drag a knob up or down.';
  return 'Press anything on the box and watch it light up here.';
}

/** The live picture of the box: press a real pad and it lights here. Clicking a pad plays it (virtual or real). */
export function LiveBox(props: {
  project: Project;
  live: Live;
  connected: boolean;
  sensors: Sensor[] | null;         // what the box says it has, null when it has not said
  onPad: (n: number) => void;
  onHand?: (hand: Hand) => void;
}) {
  const { project, live } = props;
  return (
    <>
      <div class="row" style={{ justifyContent: 'space-between' }}>
        <h1>Your box, live</h1>
        <span class="hint" role="status" aria-live="polite">{liveBoxHint(props.connected, !!props.onHand)}</span>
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
          {!lacksSensor(props.sensors, 'motion') && (
            <div class="card">
              <b>Tilt</b>
              <div class="hint">Right {live.tilt[0].toFixed(2)} · Forward {live.tilt[1].toFixed(2)}</div>
            </div>
          )}
          {!lacksSensor(props.sensors, 'hand') && (
            <div class="card">
              <b>Hand distance</b>
              <div class="row" style={{ justifyContent: 'space-between' }}>
                <span class="hint">Near</span>
                <span class="hint">{Math.round(live.prox * 100)}%</span>
              </div>
              <div class="meter"><i style={{ width: `${live.prox * 100}%` }} /></div>
            </div>
          )}
          <div class="card">
            <span class="hint">Last thing you did</span>
            <div style={{ fontWeight: 700 }}>{live.last || '-'}</div>
          </div>
        </div>
      </div>
    </>
  );
}
