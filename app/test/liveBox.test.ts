import { describe, expect, it, vi } from 'vitest';
import { LiveBox, liveBoxHint } from '../src/ui/LiveBox';
import { hasNoSensors, type Sensor } from '../src/project/sensors';
import { starter } from '../src/project/starter';
import { IDLE_LIVE } from '../src/ui/live';
import { textIn } from './helpers';

vi.mock('../src/ui/BoxModel', () => ({ BoxModel: () => null }));   // the picture keeps state, which needs a browser

describe('liveBoxHint', () => {
  it('tells a team with no box that the screen needs the box', () => {
    expect(liveBoxHint(false, true)).toMatch(/Plug in your box to see its screen change/);
  });

  it('asks for presses on the picture when the pretend box is connected', () => {
    expect(liveBoxHint(true, true)).toBe('Press the pads and keys here, and drag a knob up or down.');
  });

  it('points at the real box when one is plugged in', () => {
    expect(liveBoxHint(true, false)).toBe('Press anything on the box and watch it light up here.');
  });
});

describe('the sensor cards beside the picture', () => {
  const words = (sensors: Sensor[] | null) =>
    textIn(LiveBox({ project: starter(), live: IDLE_LIVE, connected: true, sensors, onPad: () => {} }));

  it('show only what the box has, and both when it has not said', () => {
    expect(words(null)).toMatch(/Tilt.*Hand distance/);
    expect(words(['motion'])).toMatch(/Tilt/);
    expect(words(['motion'])).not.toMatch(/Hand distance/);
    expect(words([])).not.toMatch(/Tilt|Hand distance/);
  });

  it('a box has no sensors only when it said so', () => {
    expect([null, ['motion'], ['hand'], ['motion', 'hand'], []].map((s) => hasNoSensors(s as Sensor[] | null)))
      .toEqual([false, false, false, false, true]);
  });
});
