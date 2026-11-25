// The three boxes are taught with the same clicks (docs/superpowers/specs/2026-11-25-three-boxes-design.md), so each
// starter must fit them, and each mission must be earned against the team's own box.
import { describe, expect, it } from 'vitest';
import { teamSoundOnPad, MISSIONS, teamSteps, type MissionState } from '../src/missions/missions';
import { BOXES } from '../src/project/boxes';
import { findTarget, mappingFor } from '../src/project/options';
import { countSteps, toggleStep } from '../src/project/pattern';
import { setPath, starterCodeFor, starterFor, startingProject, STARTER_MY_BOX } from '../src/project/starter';
import type { Project } from '../src/project/types';
import { freshState } from './helpers';

/** The job each box's knob 2 gets in mission 4. */
const MISSION_4: Record<string, string> = { beat_machine: 'selected.pitch', melodic_synth: 'selected.pitch', effects_box: 'fx.echo.feedback' };
const PAD_12 = 11;
const mission = (id: number) => MISSIONS[id - 1];
const firstLines = (code: string) => code.split('\n').filter((_, i, all) => i >= all.indexOf('import box')).slice(0, 7);

describe.each(BOXES.map(({ id, title }) => [title, id] as const))('%s', (_title, id) => {
  const box = () => startingProject(id)!;
  const state = (over: Partial<MissionState> = {}) => {
    const project = over.project ?? box();
    return freshState({ project, starter: starterFor(project), code: starterCodeFor(project), starterCode: starterCodeFor(project), sensors: [], ...over });
  };

  it('fits the same clicks', () => {
    const p = box();
    expect(p.pads.every((name) => !!name && Object.hasOwn(p.sounds, name))).toBe(true);
    const rows = p.pads.slice(0, 8) as string[];
    expect(new Set(rows).size).toBe(8);
    for (const name of rows) expect(p.sounds[name].wave).not.toBe('clip');
    expect(Object.keys(p.sounds)[0]).toBe(p.pads[0]);
    expect(p.beat.patterns).toHaveLength(1);
    expect(countSteps(p.beat.patterns[0])).toBeGreaterThanOrEqual(10);
    expect(countSteps(p.beat.patterns[0])).toBeLessThanOrEqual(14);
    for (const [name, row] of Object.entries(p.beat.patterns[0])) if (row.includes('x')) expect(rows).toContain(name);
    expect(p.screen.boot_text).toBe('313 READY');
    expect(firstLines(starterCodeFor(p))).toEqual(firstLines(STARTER_MY_BOX));
    expect(p.knobs.fx.target).toBe('fx.echo.mix');
    expect(p.knobs.decay.target).not.toMatch(/pitch$/);
    expect(p.knobs.decay.target).not.toBe(MISSION_4[id]);
  });

  it('its knob jobs are ones the app can show', () => {
    for (const knob of Object.values(box().knobs)) {
      const option = findTarget(knob.target)!;
      expect(option, knob.target).toBeDefined();
      expect(knob.max).toBeLessThanOrEqual(option.max);
    }
  });

  it('mission 2: the pick is a save, but only a save with a team sound on a pad counts', () => {
    expect(teamSoundOnPad(box(), starterFor(box()))).toBe(false);
    const mine = setPath(setPath(box(), 'sounds.my_sound', { ...box().sounds[box().pads[0]!] }), `pads.${PAD_12}`, 'my_sound');
    expect(teamSoundOnPad(mine, starterFor(mine))).toBe(true);
    expect(mission(2).done(state({ project: mine }))).toBe(false);
    expect(mission(2).hint(state({ project: mine }))).toBe('Press Save to box.');
    expect(mission(2).done(state({ project: mine, soundSaved: true }))).toBe(true);
    expect(mission(2).done(state({ soundSaved: true }))).toBe(false);
  });

  it('mission 3: one changed square ticks it, and its own starter beat never does', () => {
    expect(teamSteps(box(), starterFor(box()))).toBe(0);
    const row = box().pads[0]!;
    for (let step = 0; step < 16; step++) {
      const path = `beat.patterns.0.${row}`;
      const project = setPath(box(), path, toggleStep(box().beat.patterns[0][row], step));
      expect(mission(3).done(state({ project }))).toBe(true);
    }
  });

  it('mission 4: knob 2 gets its new job and is turned', () => {
    const start = box();
    expect(mission(4).done(state({ knobTargets: { tone: start.knobs.tone.target, decay: start.knobs.decay.target } }))).toBe(false);
    const project = setPath(start, 'knobs.decay', mappingFor(MISSION_4[id])) as Project;
    expect(mission(4).done(state({ project }))).toBe(false);
    expect(mission(4).done(state({ project, knobTargets: { decay: MISSION_4[id] } }))).toBe(true);
  });

  it('mission 5: its own starter code is not a change', () => {
    const own = state({ hookRan: true, aiAnswersUsed: 1 });
    expect(mission(5).done(own)).toBe(false);
    expect(mission(5).done({ ...own, code: own.code + '\n# ours\n' })).toBe(true);
  });

  it('mission 7: its own boot text is not a brand name', () => {
    expect(mission(7).hint(state())).toContain('brand name');
  });
});
