import { describe, expect, it, vi } from 'vitest';
import { LiveBox, liveBoxHint } from '../src/ui/LiveBox';
import { hasNoSensors, type Sensor } from '../src/project/sensors';
import { starter } from '../src/project/starter';
import { IDLE_LIVE } from '../src/ui/live';
import { textIn } from './helpers';

vi.mock('../src/ui/BoxModel', () => ({ BoxModel: () => null }));   // the picture keeps state, which needs a browser

describe('liveBoxHint', () => {
  it('with a real box, says the pads here play on this computer', () => {
    expect(liveBoxHint(true, true, true)).toMatch(/plays on this computer and on the box/);
    for (const sentence of liveBoxHint(true, true, true).split(/(?<=\.)\s+/)) expect(sentence.split(/\s+/).length).toBeLessThan(25);
  });
  it('tells a team with no box that the screen needs the box', () => {
    expect(liveBoxHint(false, true)).toMatch(/Plug in your box to see its screen change/);
  });

  it('asks for presses on the picture when the pretend box is connected', () => {
    expect(liveBoxHint(true, true)).toMatch(/^Press the pads and keys, drag the knobs, /);
  });

  it('names the letter keys only where they work', () => {
    for (const connected of [true, false]) expect(liveBoxHint(connected, true)).toMatch(/letter keys/);
    expect(liveBoxHint(true, false)).not.toMatch(/letter keys/);
    expect(liveBoxHint(false, false)).not.toMatch(/letter keys/);
  });

  it('keeps every sentence under 25 words', () => {
    for (const [connected, pressable] of [[true, true], [true, false], [false, true]]) {
      for (const sentence of liveBoxHint(connected, pressable).split(/(?<=\.)\s+/)) expect(sentence.split(/\s+/).length).toBeLessThan(25);
    }
  });

  it('stays short, so it fits beside the heading and does not push the pads down', () => {
    for (const [connected, pressable] of [[true, true], [true, false], [false, true]]) expect(liveBoxHint(connected, pressable).length).toBeLessThan(90);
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
