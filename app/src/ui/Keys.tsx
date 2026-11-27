import { ShowCode } from './ShowCode';

// The words on this page come from docs/box-ux.md section D. Change that page first, then this one.

/** What each key does. One entry per key on the box, in the order they are listed in the spec. */
export const KEYS: [string, string][] = [
  ['SOUND', 'Tap a pad to pick its sound and hear it. The knobs change the sound you picked.'],
  ['PATTERN', 'Tap a pad to jump to that pattern. The pad with a plus starts a new empty pattern. Hold PATTERN and tap two or more patterns and they play in that order, round and round. Tap one pattern to go back to just that one.'],
  ['TEMPO', 'Tap any pad in time to set the speed. Knob 1 also sets the speed and knob 2 adds swing.'],
  ['STEP', 'The pads become the 16 steps of your sound. Pad 1 is step 1. Tap to turn a step on or off.'],
  ['MUTE', 'Tap a pad to silence its sound. Tap it again to bring it back.'],
  ['PLAY', 'Starts and stops the beat. It works in every mode.'],
  ['SHIFT', 'Hold it for the second job of a key, a pad or a knob. The jobs are listed below.'],
  ['LIVE', 'Hold it while the beat plays and hit pads. Each hit lands on the nearest step. On a box with a tilt sensor, tilt moves work while you hold it. Hold a pad down while you hold LIVE and it repeats on every step.'],
];

/** For boxes without the two top keys. docs/box-ux.md "Temporary controls without shoulder switches". */
export const NO_SHOULDERS: [string, string][] = [
  ['No SHIFT or LIVE key?', 'Some boxes don\'t have them yet. Press SOUND and PATTERN together to turn SHIFT on or off. Press STEP and MUTE together to turn LIVE on or off.'],
];

export const PADS_COPY: [string, string][] = [
  ['Pads', 'Pad 1 is bottom left. Pads count left to right, then up a row. In code, pad 1 is n = 0.'],
];

/** The second job of each key, a pad and the knobs while SHIFT is held. */
export const SHIFT_COMBOS: [string, string][] = [
  ['SHIFT + PLAY', 'Hold PLAY for half a second while holding SHIFT to save your work to the box.'],
  ['SHIFT + STEP', 'Clear the picked sound from this pattern.'],
  ['SHIFT + PATTERN', 'Copy this pattern into a new one and go there.'],
  ['SHIFT + MUTE', 'Turn every sound back on.'],
  ['SHIFT + SOUND', 'Put the picked sound back the way it was saved.'],
  ['SHIFT + TEMPO', 'Put the speed and swing back the way they were saved.'],
  ['SHIFT + LIVE', 'Undo the last big change, like a clear or a recording. Press it again to bring it back.'],
  ['SHIFT + pad', 'Pick that pad\'s sound without playing it.'],
  ['SHIFT + knobs', 'Knob 1 bends the pitch (PITCH), knob 2 sets how loud the sound is (LEVEL), and knob 3 does the job you picked for it in Controls, then Knobs.'],
];

export const MORE: [string, string][] = [
  ['Knobs', 'Knob 3, on the right, is the box volume. After you pick a new sound, a knob waits until it reaches that sound\'s setting. The arrow shows which way to turn. With MIDI on, each knob also sends a controller message as you turn it.'],
  ['Demo lock', 'Only the pads, PLAY and the volume knob work. Your code keeps running.'],
  ['Your code', 'on_pad runs when a pad plays a sound. It does not run while a key like STEP is on.'],
];

function Rows(props: { rows: [string, string][] }) {
  return (
    <dl class="keys">
      {props.rows.map(([name, text]) => (
        <div class="card" key={name}><dt>{name}</dt><dd>{text}</dd></div>
      ))}
    </dl>
  );
}

export function Keys() {
  return (
    <>
      <h1>Keys</h1>
      <p class="hint">
        Every mode key works two ways. Tap it to stay in that mode. Hold it, use the pads, then let go to go back.
        The pads on the screen show what the pads do.
      </p>
      <Rows rows={PADS_COPY} />
      <h2 style={{ margin: '20px 0 8px' }}>The keys</h2>
      <Rows rows={KEYS} />
      <h2 style={{ margin: '20px 0 8px' }}>With SHIFT held</h2>
      <Rows rows={SHIFT_COMBOS} />
      <Rows rows={NO_SHOULDERS} />
      <h2 style={{ margin: '20px 0 8px' }}>Knobs, demo lock and your code</h2>
      <Rows rows={MORE} />
      <ShowCode lines={['@box.on_key', 'def pressed(name):', '    if name == "MUTE":', '        box.screen.text("SHH")']} />
    </>
  );
}
