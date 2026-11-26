import { describe, expect, it } from 'vitest';
import { FLASH_MS, freshFlash, IDLE_LIVE, withKey, withKnob, withPad } from '../src/ui/live';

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

  it('names the pressed sound beside the grid for a second, and again on the next press', () => {
    const one = withPad(IDLE_LIVE, 1, true, 'hat_closed', 1000);
    expect(one.flash).toEqual({ id: 1, pad: 1, name: 'hat closed', at: 1000 });
    const up = withPad(one, 1, false, 'hat_closed', 1100);
    expect(up.flash).toBe(one.flash);                       // letting go keeps the name up
    const two = withPad(up, 1, true, 'hat_closed', 1200);
    expect(two.flash?.id).toBe(2);                          // a new id, so the same name fades in again
    expect(freshFlash(two.flash, 1200 + FLASH_MS - 1)).toBe(two.flash);
    expect(freshFlash(two.flash, 1200 + FLASH_MS)).toBeNull();
    expect(withPad(IDLE_LIVE, 0, true, null, 0).flash?.name).toBe('empty');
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
