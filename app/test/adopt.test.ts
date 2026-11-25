import { describe, expect, it } from 'vitest';
import { adoptFromBox, withBoxBeat, withNewPatterns } from '../src/project/adopt';
import { briefOf, withTeam } from '../src/project/brief';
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

describe('a pattern made on the box', () => {
  it('goes after ours, and ours stay as they are', () => {
    const mine = setPath(starter(), 'beat.patterns.0.kick', 'x...............');
    const box = { beat: { ...starter().beat, current: 1, patterns: [...starter().beat.patterns, { clap: '....x...........' }] } };
    const out = withNewPatterns(mine, box);
    expect(out.beat.patterns).toEqual([mine.beat.patterns[0], { clap: '....x...........' }]);
    expect(out.beat.current).toBe(mine.beat.current);
  });

  it('changes nothing when the box has no more patterns than we do, or sent nothing usable', () => {
    const mine = starter();
    for (const box of [null, 'x', {}, { beat: {} }, { beat: starter().beat }]) expect(withNewPatterns(mine, box)).toBe(mine);
  });
});

describe('the team id', () => {
  const mine = () => withTeam(starter(), 'ours1234');
  const box = { ...withTeam(starter(), 'them5678'), beat: { ...starter().beat, tempo: 150 } };

  it('survives taking the box beat, a refused change and a new pattern', () => {
    expect(briefOf(withBoxBeat(mine(), box, false)).team).toBe('ours1234');
    expect(briefOf(withNewPatterns(mine(), box)).team).toBe('ours1234');
    for (const path of ['beat.tempo', 'nope.x', 'sounds.kick.pitch']) expect(briefOf(adoptFromBox(mine(), path, box)).team).toBe('ours1234');
  });

  it('is never taken from a box, whatever path was refused', () => {
    for (const path of ['brief', 'brief.team', 'brief.nope']) expect(adoptFromBox(mine(), path, box)).toEqual(mine());
  });
});

describe('the beat that Save to box writes', () => {
  it('takes the box beat, since STEP edits on the box are the newest', async () => {
    const { starter } = await import('../src/project/starter');
    const app = starter();
    const box = { beat: { ...app.beat, tempo: 150 } };
    expect(withBoxBeat(app, box, false).beat.tempo).toBe(150);
  });

  it('keeps the app beat once the app replaced the whole project (start from nothing, import)', async () => {
    const { toolkitProject, starter } = await import('../src/project/starter');
    const toolkit = toolkitProject();
    const box = { beat: starter().beat };
    expect(withBoxBeat(toolkit, box, true).beat).toEqual(toolkit.beat);
  });

  it('keeps the app beat when the box sends nothing usable', async () => {
    const { starter } = await import('../src/project/starter');
    const app = starter();
    for (const box of [null, 'x', {}, { beat: null }, { beat: [] }, { beat: {} }, { beat: { tempo: 120, patterns: [{ kick: 42 }] } }]) expect(withBoxBeat(app, box, false).beat).toEqual(app.beat);
  });
});
