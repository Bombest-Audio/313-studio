import { ShowCode } from './ShowCode';

/** What each key does in the beat machine. These meanings are fixed in the engine (lib/box/controls.py). */
export const KEYS: [string, string][] = [
  ['SOUND', 'Then tap a pad: that pad\'s sound is the one the knobs change.'],
  ['PATTERN', 'Then tap a pad: switch to pattern 1 to 16. With SHIFT, copy this pattern into a new one.'],
  ['TEMPO', 'Tap any pad in time to set the speed. While it is on, TONE sets the speed and DECAY the swing.'],
  ['STEP', 'Pads become the 16 steps of the selected sound. With SHIFT, clear that sound from the pattern.'],
  ['MUTE', 'Tap a pad to silence its sound in the beat. With SHIFT, turn every sound back on.'],
  ['PLAY', 'Start or stop the beat. With SHIFT, save what you played in.'],
  ['SHIFT', 'Hold it for tilt moves and the SHIFT moves above. Knobs then: TONE bends pitch, DECAY sets level, FX sets volume.'],
  ['LIVE', 'Hold it and tap pads while the beat plays: they are recorded on the nearest step.'],
];

export function Keys() {
  return (
    <>
      <h1>Keys</h1>
      <p class="hint">In the beat machine the keys always do this. Other starting points can change them in code.</p>
      <dl class="keys">
        {KEYS.map(([name, text]) => (
          <div class="card" key={name}><dt>{name}</dt><dd>{text}</dd></div>
        ))}
      </dl>
      <ShowCode lines={['@box.on_key', 'def pressed(name):', '    if name == "MUTE":', '        box.screen.text("SHH")']} />
    </>
  );
}
