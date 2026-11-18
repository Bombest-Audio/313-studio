import { ShowCode } from './ShowCode';

/** Plug-in sensors the box can find on its STEMMA QT port. Names match box.addons in docs/box-api.md. */
export const ADDONS: [string, string, string][] = [
  ['touch', 'Touch pads', 'Sense a finger on a metal pad.'],
  ['distance', 'Distance sensor', 'How far away something is.'],
  ['weather', 'Weather sensor', 'Temperature and humidity.'],
  ['nfc', 'NFC reader', 'Read a tag or card.'],
  ['gamepad', 'Gamepad', 'Buttons and a stick.'],
];

/** The add-on library opens at 3:30. The box finds plugged-in sensors by itself; this page shows which. */
export function Addons(props: { plugged: string[]; connected: boolean }) {
  return (
    <>
      <h1>Add-ons</h1>
      <p class="hint">Plug a sensor into the box. It shows up here by itself.</p>
      {!props.connected && <p class="hint" role="status">Connect a box to see which add-ons are plugged in.</p>}
      <div class="grid2">
        {ADDONS.map(([id, title, text]) => {
          const on = props.plugged.includes(id);
          return (
            <div class="card" key={id}>
              <div class="row">
                <b>{title}</b>
                <span class="spacer" />
                <span class={'pill ' + (on ? 'ok' : 'off')}>{on ? 'Plugged in' : 'Not found'}</span>
              </div>
              <span class="hint">{text}</span>
              <pre class="code">{`if "${id}" in box.addons:\n    sensor = box.addons["${id}"]`}</pre>
            </div>
          );
        })}
      </div>
      <ShowCode lines={['box.addons["touch"]   # only there if it is plugged in']} />
    </>
  );
}
