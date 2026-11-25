import { describe, expect, it } from 'vitest';
import { liveBoxHint } from '../src/ui/LiveBox';

describe('liveBoxHint', () => {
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
