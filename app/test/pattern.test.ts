import { describe, expect, it } from 'vitest';
import { clicked, grip, HOLD_MS, patternKey, rowsAfter, shownPattern } from '../src/project/pattern';

describe('the pattern the Beat page shows', () => {
  const beat = { current: 0, patterns: [{}, {}, {}] };

  it('is the one the box is on, or the project\'s until the box says', () => {
    expect(shownPattern(beat, null, null, 0)).toBe(0);
    expect(shownPattern({ ...beat, current: 2 }, null, null, 0)).toBe(2);
    expect(shownPattern(beat, 1, null, 0)).toBe(1);
  });

  it('is never one this page does not have', () => {
    for (const n of [3, 99, -1]) expect(shownPattern(beat, n, null, 0)).toBe(0);
  });

  it('stays where the team clicked for a moment, then follows the box again', () => {
    const hold = clicked(null, 0, 1000);
    expect(shownPattern(beat, 1, hold, 1000)).toBe(0);
    expect(shownPattern(beat, 1, hold, 999 + HOLD_MS)).toBe(0);
    expect(shownPattern(beat, 1, hold, 1000 + HOLD_MS)).toBe(1);
    expect(shownPattern({ ...beat, patterns: [{}] }, 0, clicked(null, 2, 0), 0)).toBe(0);   // that pattern is gone
  });

  it('never changes under a mouse, a finger or the keyboard, before the first click too', () => {
    for (const part of ['over', 'keys'] as const) {
      const hold = grip(null, 0, part, true, 0);
      expect(shownPattern(beat, 1, hold, 9e9)).toBe(0);
      expect(shownPattern(beat, 1, grip(hold, 0, part, false, 9e9), 9e9)).toBe(1);
    }
  });

  it('a click keeps its moment after the hand leaves, and the keyboard holds on when the mouse leaves', () => {
    let hold = grip(null, 0, 'over', true, 0);
    hold = clicked(hold, 0, 1000);
    expect(shownPattern(beat, 1, hold, 9e9)).toBe(0);                       // still over the squares
    expect(shownPattern(beat, 1, grip(hold, 0, 'over', false, 1500), 2000)).toBe(0);
    expect(shownPattern(beat, 1, grip(hold, 0, 'over', false, 1500), 1000 + HOLD_MS)).toBe(1);
    const both = grip(grip(null, 2, 'keys', true, 0), 2, 'over', true, 0);
    expect(shownPattern(beat, 1, grip(both, 2, 'over', false, 0), 0)).toBe(2);
  });

  it('a hand that comes back holds what is shown then, not what it held before', () => {
    const old = clicked(null, 0, 1000);
    expect(shownPattern(beat, 2, grip(old, 1, 'over', true, 9000), 9000)).toBe(1);
  });
});

describe('squares clicked', () => {
  it('flip the row as it is, and two clicks in one row both count', () => {
    const patterns: Record<string, string>[] = [{ kick: 'x...............' }, {}];
    expect(rowsAfter(patterns, [{ pattern: 0, sound: 'kick', step: 1 }, { pattern: 0, sound: 'kick', step: 0 }, { pattern: 1, sound: 'clap', step: 15 }]))
      .toEqual([['beat.patterns.0.kick', '.x..............'], ['beat.patterns.1.clap', '...............x']]);
    expect(rowsAfter(patterns, [])).toEqual([]);
  });
});

describe('two patterns that sound the same', () => {
  it('have the same key, whatever order their rows are in', () => {
    expect(patternKey({ a: 'x...', b: '.x..' })).toBe(patternKey({ b: '.x..', c: '....', a: 'x...............' }));
    expect(patternKey({ a: 'x...' })).not.toBe(patternKey({ b: 'x...' }));
  });
});
