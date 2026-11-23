import { ShowCode } from './ShowCode';

/** Plug-in sensors the box can find on its STEMMA QT port, and the read each one has. Names and reads match
 * box.addons in docs/box-api.md (firmware/CIRCUITPY/lib/box/addonread.py). Untested on real sensors so far. */
export const ADDONS: [string, string, string, string][] = [
  ['touch', 'Touch pads', 'Sense a finger on a metal pad.', 'touched()   # e.g. [0, 3]'],
  ['distance', 'Distance sensor', 'How far away something is.', 'mm()   # None if nothing is near'],
  ['weather', 'Weather sensor', 'Temperature and humidity.', 'temp_c()   # also .humidity()'],
  ['nfc', 'NFC reader', 'Read the id of a tag or card.', 'tag()   # None if no card'],
  ['gamepad', 'Gamepad', 'Buttons and a stick.', 'buttons()   # also .stick()'],
  ['heart', 'Pulse sensor', 'Light through your finger rises and falls with each beat.', 'ir()'],
];

/** The add-on library opens at 3:30. The box finds plugged-in sensors by itself; this page shows which. */
export function Addons(props: { plugged: string[]; connected: boolean }) {
  return (
    <>
      <h1>Add-ons</h1>
      <p class="hint">Plug a sensor into the box, then press Run to detect it.</p>
      {!props.connected && <p class="hint" role="status">Connect a box to see which add-ons are plugged in.</p>}
      <div class="grid2">
        {ADDONS.map(([id, title, text, read]) => {
          const on = props.plugged.includes(id);
          return (
            <div class="card" key={id}>
              <div class="row">
                <b>{title}</b>
                <span class="spacer" />
                <span class={'pill ' + (on ? 'ok' : 'off')}>{on ? 'Plugged in' : 'Not found'}</span>
              </div>
              <span class="hint">{text}</span>
              <pre class="code">{`if "${id}" in box.addons:\n    value = box.addons["${id}"].${read}`}</pre>
            </div>
          );
        })}
      </div>
      <ShowCode lines={['box.addons["touch"].touched()   # only there if detected at startup', '# None (or []) until the sensor has measured once']} />
    </>
  );
}
