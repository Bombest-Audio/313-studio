import type { Project } from '../project/types';
import type { Hand } from '../serial/link';
import { BoxModel } from './BoxModel';
import { lacksSensor, type Sensor } from '../project/sensors';
import { KNOB_IDS, knobLabel } from './knobLabel';
import type { Live } from './live';

/** The line above the picture, short enough for one line at 125 percent zoom on a Chromebook. With no box nothing drives the picture's screen, so it stays still: say so. */
export function liveBoxHint(connected: boolean, pressable: boolean, realBox = false): string {
  if (realBox) return 'Press a pad here, or use the letter keys: it plays on this computer and on the box. The box plays its own pads too.';
  if (!connected) return `${pressable ? 'Press the pads, or use the letter keys.' : 'Press the pads here.'} Plug in your box to see its screen change.`;
  if (pressable) return 'Press the pads and keys, drag the knobs, or use the letter keys.';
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
  realBox?: boolean;                 // a real box is plugged in: pads here play on this computer
}) {
  const { project, live } = props;
  return (
    <>
      <div class="row" style={{ justifyContent: 'space-between' }}>
        <h1>Your box, live</h1>
        <span class="hint" role="status" aria-live="polite">{liveBoxHint(props.connected, !!props.onHand, props.realBox)}</span>
      </div>
      <div class="row" style={{ alignItems: 'flex-start', gap: '28px' }}>
        <BoxModel project={project} live={live} onPad={props.onPad} onHand={props.onHand} />
        <div style={{ display: 'grid', gap: '12px', width: '260px' }}>
          {KNOB_IDS.map((k, i) => (
            <div class="card" key={k}>
              <div class="row" style={{ justifyContent: 'space-between' }}>
                <b>Knob {knobLabel(i, project.knobs?.[k])}</b>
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
          {props.onHand && (
            <div class="card">
              <b>Letter keys</b>
              <div class="hint">Z X C V play pads 1 to 4. A S D F, Q W E R and 1 2 3 4 play the rows above.</div>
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
