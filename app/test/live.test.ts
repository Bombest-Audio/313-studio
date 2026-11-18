import { describe, expect, it } from 'vitest';
import { IDLE_LIVE, withKey, withKnob, withPad } from '../src/ui/live';

describe('the live picture of the box', () => {
  it('lights a pad while it is down and names its sound', () => {
    const down = withPad(IDLE_LIVE, 3, true, 'snare');
    expect(down.lit).toEqual([3]);
    expect(down.last).toBe('Pad 4 · snare');
    const up = withPad(down, 3, false, 'snare');
    expect(up.lit).toEqual([]);
    expect(up.last).toBe('Pad 4 · snare');
  });

  it('says an empty pad is empty', () => {
    expect(withPad(IDLE_LIVE, 0, true, null).last).toBe('Pad 1 · empty');
  });

  it('holds a key while it is down', () => {
    const down = withKey(IDLE_LIVE, 'SHIFT', true);
    expect(down.keys).toEqual(['SHIFT']);
    expect(down.last).toBe('SHIFT key');
    expect(withKey(down, 'SHIFT', false).keys).toEqual([]);
  });

  it('turns one knob and leaves the others', () => {
    expect(withKnob(IDLE_LIVE, 1, 0.7).knobs).toEqual([0, 0.7, 0]);
  });

  it('never changes the state it was given', () => {
    withPad(IDLE_LIVE, 1, true, 'kick');
    withKey(IDLE_LIVE, 'PLAY', true);
    expect(IDLE_LIVE.lit).toEqual([]);
    expect(IDLE_LIVE.keys).toEqual([]);
  });
});
