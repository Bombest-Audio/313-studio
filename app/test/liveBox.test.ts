import { describe, expect, it } from 'vitest';
import { liveBoxHint } from '../src/ui/LiveBox';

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
