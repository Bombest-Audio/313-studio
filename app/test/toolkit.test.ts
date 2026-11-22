import { describe, expect, it } from 'vitest';
import { h } from 'preact';
import { readFileSync } from 'node:fs';
import { STARTING_CODE, toolkitProject } from '../src/project/starter';
import { exportProject, importProject } from '../src/project/projectFile';
import { StartFromNothing } from '../src/ui/Box';
import { elements, textIn } from './helpers';

const file = (name: string) => readFileSync(new URL(`../../firmware/examples/${name}`, import.meta.url), 'utf8');

describe('start from nothing', () => {
  it('the toolkit project is a project the app can export and import', () => {
    const p = toolkitProject();
    expect(p.personality).toBe('toolkit');
    const back = importProject(exportProject(p, STARTING_CODE.toolkit, []));
    expect(back.ok).toBe(true);
    if (back.ok) expect(back.file.project.pads).toEqual(p.pads);
  });

  it('the toolkit code is the file from firmware/examples', () => {
    expect(STARTING_CODE.toolkit).toBe(file('toolkit.py'));
  });

  it('each call gives a fresh copy', () => {
    const a = toolkitProject();
    a.pads[0] = null;
    expect(toolkitProject().pads[0]).toBe('n1');
  });

  it('is hidden until missions 1 to 5 are earned', () => {
    const shown = (earned: number[]) => elements(h(StartFromNothing, { earned, onStart: () => {} }));
    const locked = shown([1, 2, 3, 4]);
    expect(locked.some((e) => e.type === 'button')).toBe(false);
    expect(textIn(h(StartFromNothing, { earned: [1, 2, 3, 4], onStart: () => {} }))).toContain('Opens after mission 5.');
    let started = 0;
    const open = elements(h(StartFromNothing, { earned: [1, 2, 3, 4, 5], onStart: () => started++ })).find((e) => e.type === 'button')!;
    expect(textIn(open)).toContain('Start from nothing');
    (open.props.onClick as () => void)();
    expect(started).toBe(1);
  });

  it('says it reaches the box only with Save to box', () => {
    expect(textIn(h(StartFromNothing, { earned: [1, 2, 3, 4, 5], onStart: () => {} }))).toContain('Then press Save to box.');
  });
});
