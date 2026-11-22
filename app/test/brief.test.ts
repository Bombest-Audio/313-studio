import { describe, expect, it } from 'vitest';
import { BRIEF_MAX, briefOf, emptyBrief, readBrief } from '../src/project/brief';
import { starter } from '../src/project/starter';
import { upgradeProject } from '../src/project/upgrade';

describe('brief', () => {
  it('reads nothing as an empty brief', () => {
    expect(readBrief(undefined)).toEqual(emptyBrief());
    expect(readBrief(null)).toEqual(emptyBrief());
    expect(readBrief('oops')).toEqual(emptyBrief());
  });

  it('keeps only strings, cut to 80 characters, and a true picked', () => {
    const b = readBrief({ community: 'x'.repeat(5000), need: 7, picked: 'yes', pitch: null });
    expect(BRIEF_MAX).toBe(80);
    expect(b.community).toHaveLength(80);
    expect(b.need).toBe('');
    expect(b.person).toBe('');
    expect(b.picked).toBe(false);
    expect(b.pitch).toEqual({ who: '', problem: '', sound: '' });
    expect(readBrief({ picked: true, pitch: { who: 'my block', problem: 5 } }).pitch).toEqual({ who: 'my block', problem: '', sound: '' });
    expect(readBrief({ picked: true }).picked).toBe(true);
  });

  it('an old project gets an empty brief when it loads', () => {
    expect(upgradeProject(starter()).brief).toEqual(emptyBrief());
    expect(briefOf(starter())).toEqual(emptyBrief());
  });

  it('a damaged brief in a project loads as safe text', () => {
    const p = { ...starter(), brief: { community: ['a'], person: { x: 1 } } } as never;
    expect(upgradeProject(p).brief).toEqual(emptyBrief());
  });
});
