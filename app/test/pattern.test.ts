import { describe, expect, it } from 'vitest';
import { HOLD_MS, patternKey, shownPattern } from '../src/project/pattern';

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
    const held = { pattern: 0, until: 1000 + HOLD_MS };
    expect(shownPattern(beat, 1, held, 1000)).toBe(0);
    expect(shownPattern(beat, 1, held, 999 + HOLD_MS)).toBe(0);
    expect(shownPattern(beat, 1, held, 1000 + HOLD_MS)).toBe(1);
    expect(shownPattern({ ...beat, patterns: [{}] }, 0, { pattern: 2, until: 9e9 }, 0)).toBe(0);   // that pattern is gone
  });
});

describe('two patterns that sound the same', () => {
  it('have the same key, whatever order their rows are in', () => {
    expect(patternKey({ a: 'x...', b: '.x..' })).toBe(patternKey({ b: '.x..', c: '....', a: 'x...............' }));
    expect(patternKey({ a: 'x...' })).not.toBe(patternKey({ b: 'x...' }));
  });
});
