import { describe, expect, it } from 'vitest';
import { adoptFromBox } from '../src/project/adopt';
import { starter } from '../src/project/starter';

describe('adopting what the box holds after it refuses a change', () => {
  it('copies the box value for the refused path and touches nothing else', () => {
    const mine = starter();
    const wrong = { ...mine, sounds: { ...mine.sounds, kick: { ...mine.sounds.kick, pitch: 'high' as unknown as number } } };
    const box = structuredClone(mine);
    const out = adoptFromBox(wrong, 'sounds.kick.pitch', box);
    expect(out.sounds.kick.pitch).toBe(mine.sounds.kick.pitch);
    expect(out.name).toBe(wrong.name);
    expect(wrong.sounds.kick.pitch).toBe('high');            // the input is not changed
  });

  it('takes the whole section when the box has nothing at that path', () => {
    const mine = starter();
    const app = { ...mine, beat: { ...mine.beat, patterns: [...mine.beat.patterns, { kick: 'x...............' }] } };
    const box = structuredClone(mine);
    const out = adoptFromBox(app, 'beat.patterns.5.kick', box);
    expect(out.beat.patterns).toEqual(mine.beat.patterns);
  });

  it('leaves the project alone when the box sent nothing usable', () => {
    const mine = starter();
    expect(adoptFromBox(mine, 'volume', null)).toBe(mine);
    expect(adoptFromBox(mine, 'nope.x', {})).toBe(mine);
  });
});
