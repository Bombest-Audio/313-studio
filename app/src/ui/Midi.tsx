import type { Project } from '../project/types';
import { padGridOrder } from './boxLayout';
import { ShowCode } from './ShowCode';
import { checkedOf } from './fromEvent';

const NAMES = ['Knob 1', 'Knob 2', 'Knob 3'];      // from the left

// The box refuses 120 to 127: those are channel mode messages (123 is all notes off).
const MAX_KNOB_CC = 119;

function number(e: Event, lo: number, hi: number): number {
  const v = Math.round(Number((e.target as HTMLInputElement).value));
  return Math.min(hi, Math.max(lo, Number.isFinite(v) ? v : lo));
}

export function Midi(props: { project: Project; onChange: (path: string, value: unknown) => void }) {
  const { midi } = props.project;
  return (
    <>
      <h1>MIDI</h1>
      <p class="hint">Send notes and knob moves to a computer over the USB cable.</p>
      <label class="row">
        <input
          type="checkbox"
          checked={midi.enabled}
          onChange={(e) => props.onChange('midi.enabled', checkedOf(e))}
        />
        Send MIDI
      </label>
      <label class="slider" style={{ maxWidth: '200px' }}>
        <span>Channel (1 to 16)</span>
        <input
          type="number" min={1} max={16} value={midi.channel}
          onChange={(e) => props.onChange('midi.channel', number(e, 1, 16))}
        />
      </label>
      <h2>Note for each pad</h2>
      <div class="pads" role="group" aria-label="Pad notes">
        {padGridOrder().map((n) => [n, midi.pad_notes[n]] as const).map(([n, note]) => (
          <label key={n} class="slider"><span>Pad {n + 1}</span>
            <input type="number" min={0} max={127} value={note}
              onChange={(e) => props.onChange(`midi.pad_notes.${n}`, number(e, 0, 127))} />
          </label>
        ))}
      </div>
      <h2>Controller number for each knob</h2>
      <div class="row">
        {midi.knob_cc.map((cc, i) => (
          <label key={i} class="slider"><span>{NAMES[i]}</span>
            <input
              type="number" min={0} max={MAX_KNOB_CC} value={cc}
              onChange={(e) => props.onChange(`midi.knob_cc.${i}`, number(e, 0, MAX_KNOB_CC))}
            />
          </label>
        ))}
      </div>
      <ShowCode lines={['box.midi.note_on(36)', 'box.midi.note_off(36)', 'box.midi.cc(74, 64)']} />
    </>
  );
}
