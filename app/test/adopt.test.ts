import { describe, expect, it } from 'vitest';
import { adoptFromBox, beatChanges, newerBeat, readBeat, takeBoxBeat, withBoxBeat } from '../src/project/adopt';
import { briefOf, withTeam } from '../src/project/brief';
import { setPath, starter, startingProject } from '../src/project/starter';
import type { Project } from '../src/project/types';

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

describe('the beat the page takes from its own box', () => {
  const boxWith = (beat: Partial<Project['beat']>) => ({ beat: { ...starter().beat, ...beat } });

  it('is the box beat: tempo, recorded rows and patterns made there', () => {
    const box = boxWith({ tempo: 133, current: 1, patterns: [{ kick: 'xxxx............' }, { clap: '....x...........' }] });
    const out = takeBoxBeat(starter(), box, null)!;
    expect(out.beat).toEqual(box.beat);
    expect(out.sounds).toEqual(starter().sounds);
  });

  it('is the same object when nothing differs, however the rows are written', () => {
    const mine = starter();
    const patterns = [{ ...mine.beat.patterns[0], clap: '................' }];
    expect(takeBoxBeat(mine, boxWith({ patterns }), null)).toBe(mine);
  });

  it('leaves out rows of sounds this project does not have', () => {
    const synth = startingProject('melodic_synth')!;
    const out = takeBoxBeat(synth, boxWith({ patterns: [{ kick: 'x...............', n1: 'x...............', constructor: 'x' }] }), null)!;
    expect(out.beat.patterns).toEqual([{ n1: 'x...............' }]);
  });

  it('keeps the rows of sounds the box does not have yet', () => {
    const base = setPath(starter(), 'sounds.mine', { wave: 'saw', pitch: 100, decay_ms: 100, volume: 1 });
    const mine = setPath(base, 'beat.patterns.0.mine', 'x.x.............');
    const out = takeBoxBeat(mine, boxWith({ patterns: [{ kick: 'xx..............' }] }), Object.keys(starter().sounds))!;
    expect(out.beat.patterns).toEqual([{ kick: 'xx..............', mine: 'x.x.............' }]);
  });

  it('is nothing when the box sent no beat', () => {
    for (const box of [null, 'x', {}, { beat: {} }]) expect(takeBoxBeat(starter(), box, null)).toBeNull();
  });
});

describe('the team id', () => {
  const mine = () => withTeam(starter(), 'ours1234');
  const box = { ...withTeam(starter(), 'them5678'), beat: { ...starter().beat, tempo: 150 } };

  it('survives taking the box beat and a refused change', () => {
    expect(briefOf(withBoxBeat(mine(), box, false)).team).toBe('ours1234');
    expect(briefOf(takeBoxBeat(mine(), box, null)!).team).toBe('ours1234');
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

describe('a box that holds our work is plugged in', () => {
  const base = starter();
  const edit = (path: string, value: unknown, from = base) => setPath(from, path, value);
  const clap = edit('beat.patterns.0.clap', 'xxxx............');
  const fast = edit('beat.tempo', 125);

  it('says which side changed the beat since the last save', () => {
    expect(newerBeat(base, base, base.beat, null)).toBe('same');
    expect(newerBeat(clap, clap, base.beat, null)).toBe('same');
    expect(newerBeat(base, clap, base.beat, null)).toBe('box');
    expect(newerBeat(clap, base, base.beat, null)).toBe('page');      // the box lost power and is back at its save
    expect(newerBeat(clap, fast, base.beat, null)).toBe('both');
  });

  it('does not count the pattern that happens to be picked, or a box with no beat', () => {
    expect(newerBeat(base, { ...base, beat: { ...base.beat, current: 1 } }, base.beat, null)).toBe('same');
    expect(newerBeat(clap, { name: 'x' }, base.beat, null)).toBe('same');
  });

  it('does not count a sound that was taken out, or one the box does not have yet', () => {
    const { clap: gone, ...sounds } = base.sounds;
    expect(gone).toBeTruthy();
    const without = { ...base, sounds, beat: { ...base.beat, patterns: base.beat.patterns.map(({ clap: _, ...rest }) => rest) } };
    expect(newerBeat(without, base, base.beat, null)).toBe('same');
    const mine = edit('beat.patterns.0.mine', 'x...............', { ...base, sounds: { ...base.sounds, mine: base.sounds.kick } });
    expect(newerBeat(mine, base, base.beat, Object.keys(base.sounds))).toBe('same');
  });

  it('lists the changes that make the box the same as the page', () => {
    const page = edit('beat.chain', [0], edit('beat.swing', 0.2, edit('beat.tempo', 125, edit('beat.patterns.0.kick', '................', clap))));
    const changes = beatChanges(page, base)!;
    const box = changes.reduce((p, [path, value]) => setPath(p, path, value), base);
    expect(newerBeat(page, box, base.beat, null)).toBe('same');
    expect(changes.map(([path]) => path).sort()).toEqual(['beat.chain', 'beat.patterns.0.clap', 'beat.patterns.0.kick', 'beat.swing', 'beat.tempo']);
    expect(beatChanges(base, base)).toEqual([]);
  });

  it('leaves a different number of patterns to a save', () => {
    const more = { ...base, beat: { ...base.beat, patterns: [...base.beat.patterns, {}] } };
    expect(beatChanges(base, more)).toBeNull();
    expect(beatChanges(more, base)).toBeNull();
  });

  it('reads only a whole beat from storage', () => {
    expect(readBeat(base.beat)).toBe(base.beat);
    for (const bad of [null, 3, [], {}, { tempo: 120 }, { tempo: 120, patterns: [] }, { tempo: 'x', patterns: [{}] }, { tempo: 120, patterns: [{ kick: 1 }] }])
      expect(readBeat(bad)).toBeNull();
  });
});
