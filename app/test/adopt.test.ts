import { describe, expect, it } from 'vitest';
import { adoptFromBox } from '../src/project/adopt';
import { setPath, starter } from '../src/project/starter';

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

  it('never writes through __proto__, prototype or constructor', () => {
    const mine = starter();
    const box = JSON.parse('{"__proto__": {"polluted": 1}, "name": "x"}');
    for (const path of ['__proto__.polluted', 'constructor.prototype.polluted', 'sounds.__proto__.polluted']) {
      expect(adoptFromBox(mine, path, box)).toBe(mine);
    }
    expect(({} as Record<string, unknown>).polluted).toBeUndefined();
    expect(() => setPath(mine, '__proto__.polluted', 1)).toThrow();
    expect(({} as Record<string, unknown>).polluted).toBeUndefined();
  });

  it('leaves the project alone when the box sent nothing usable', () => {
    const mine = starter();
    expect(adoptFromBox(mine, 'volume', null)).toBe(mine);
    expect(adoptFromBox(mine, 'nope.x', {})).toBe(mine);
  });
});

describe('the beat that Save to box writes', () => {
  it('takes the box beat, since STEP edits on the box are the newest', async () => {
    const { withBoxBeat } = await import('../src/project/adopt');
    const { starter } = await import('../src/project/starter');
    const app = starter();
    const box = { beat: { ...app.beat, tempo: 150 } };
    expect(withBoxBeat(app, box, false).beat.tempo).toBe(150);
  });

  it('keeps the app beat once the app replaced the whole project (start from nothing, import)', async () => {
    const { withBoxBeat } = await import('../src/project/adopt');
    const { toolkitProject, starter } = await import('../src/project/starter');
    const toolkit = toolkitProject();
    const box = { beat: starter().beat };
    expect(withBoxBeat(toolkit, box, true).beat).toEqual(toolkit.beat);
  });

  it('keeps the app beat when the box sends nothing usable', async () => {
    const { withBoxBeat } = await import('../src/project/adopt');
    const { starter } = await import('../src/project/starter');
    const app = starter();
    for (const box of [null, 'x', {}, { beat: null }, { beat: [] }, { beat: {} }, { beat: { tempo: 120, patterns: [{ kick: 42 }] } }]) expect(withBoxBeat(app, box, false).beat).toEqual(app.beat);
  });
});
