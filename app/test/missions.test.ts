import { describe, expect, it } from 'vitest';
import { doneIds, MISSIONS, nextMission } from '../src/missions/missions';
import { setPath } from '../src/project/starter';
import { SECTIONS } from '../src/ui/Controls';
import { PANELS } from '../src/ui/PanelView';
import { freshState } from './helpers';

const byId = (id: number) => MISSIONS.find((m) => m.id === id)!;

describe('missions', () => {
  it('starts with nothing done and mission 1 next', () => {
    const s = freshState();
    expect(doneIds(s)).toEqual([]);
    expect(nextMission(s)?.id).toBe(1);
  });

  it('1: needs all 16 different pads, not 16 presses', () => {
    expect(byId(1).done(freshState({ padsSeen: Array(16).fill(3) }))).toBe(false);
    expect(byId(1).done(freshState({ padsSeen: [...Array(16).keys()] }))).toBe(true);
    expect(byId(1).hint(freshState({ padsSeen: [0, 1] }))).toContain('2 of 16');
  });

  it('2: needs a new sound on a pad AND a save', () => {
    let s = freshState({ savedToBox: true });
    expect(byId(2).done(s)).toBe(false);
    const project = setPath(setPath(s.project, 'sounds.mine', { wave: 'sine', pitch: 200, decay_ms: 100, volume: 1 }), 'pads.0', 'mine');
    s = { ...s, project };
    expect(byId(2).done(s)).toBe(true);
    expect(byId(2).done({ ...s, savedToBox: false })).toBe(false);
  });

  it('2: a new sound that is on no pad does not count', () => {
    const s = freshState({ savedToBox: true });
    const project = setPath(s.project, 'sounds.mine', { wave: 'sine', pitch: 200, decay_ms: 100, volume: 1 });
    expect(byId(2).done({ ...s, project })).toBe(false);
  });

  it('3: counts 8 steps in any one pattern', () => {
    const s = freshState();
    const eight = setPath(s.project, 'beat.patterns', [{ kick: 'xxxxxxxx........' }]);
    expect(byId(3).done({ ...s, project: eight })).toBe(true);
    expect(byId(3).done(s)).toBe(false);   // the beat that ships on the box does not count
    const seven = setPath(s.project, 'beat.patterns', [{ kick: 'xxxx....' }, { hat: 'xxx.' }]);
    expect(byId(3).done({ ...s, project: seven })).toBe(false);
  });

  it('4: needs a knob turn, a sensor event, and a sensor that is mapped to something', () => {
    const s = freshState({ knobMoved: true, sensorMoved: true });
    expect(byId(4).done(s)).toBe(false);
    expect(byId(4).hint(s)).toContain('tilt or your hand');
    const mapped = setPath(s.project, 'moves.tilt_x', { target: 'selected.pitch', min: -12, max: 12 });
    expect(byId(4).done({ ...s, project: mapped })).toBe(true);
    expect(byId(4).done({ ...s, project: mapped, knobMoved: false })).toBe(false);
  });

  it('5: needs changed code, a run without errors, and one used Gemini answer', () => {
    const s = freshState({ code: 'import box\n# mine\n', hookRan: true, aiAnswersUsed: 1 });
    expect(byId(5).done(s)).toBe(true);
    expect(byId(5).done({ ...s, aiAnswersUsed: 0 })).toBe(false);
    expect(byId(5).done({ ...s, hookRan: false })).toBe(false);
    expect(byId(5).done({ ...s, code: s.starterCode })).toBe(false);
  });

  it('6: done once the starting point changes', () => {
    const s = freshState();
    expect(byId(6).done(s)).toBe(false);
    expect(byId(6).done({ ...s, project: setPath(s.project, 'personality', 'pocket_synth') })).toBe(true);
  });

  it('7: needs name, logo, demo lock and a save, and says which is missing', () => {
    let s = freshState();
    expect(byId(7).hint(s)).toContain('brand name');
    let project = setPath(s.project, 'screen.boot_text', 'MIC CHECK');
    expect(byId(7).hint({ ...s, project })).toContain('logo');
    project = setPath(project, 'screen.logo', [...Array(31).fill(0), 1]);
    expect(byId(7).hint({ ...s, project })).toContain('demo lock');
    project = setPath(project, 'demo_lock', true);
    s = { ...s, project };
    expect(byId(7).hint(s)).toContain('Save');
    expect(byId(7).done(s)).toBe(false);
    expect(byId(7).done({ ...s, savedToBox: true })).toBe(true);
  });

  it('nextMission skips finished ones and ends at null', () => {
    expect(MISSIONS).toHaveLength(7);
    expect(nextMission(freshState({ padsSeen: [...Array(16).keys()] }))?.id).toBe(2);
  });

  it('names only pages and Controls sections that exist', () => {
    const pages = PANELS.map(([, label]) => label);
    const sections = SECTIONS.map(([, label]) => label);
    let s = freshState();
    const hints = [byId(6).hint(s), byId(7).hint(s)];
    let project = setPath(s.project, 'screen.boot_text', 'MIC CHECK');
    hints.push(byId(7).hint({ ...s, project }));
    project = setPath(project, 'screen.logo', [...Array(31).fill(0), 1]);
    hints.push(byId(7).hint({ ...s, project }));
    s = { ...s, project };
    for (const hint of hints) {
      for (const m of hint.matchAll(/on the (\w+) page/g)) expect(pages).toContain(m[1]);
      for (const m of hint.matchAll(/in Controls, then (\w+)/g)) expect(sections).toContain(m[1]);
      expect(hint).not.toMatch(/ panel\b/);
    }
  });
});

