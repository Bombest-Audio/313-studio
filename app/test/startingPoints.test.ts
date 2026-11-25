import { describe, expect, it } from 'vitest';
import { h } from 'preact';
import { readFileSync } from 'node:fs';
import {
  chooseStartingPoint, REPLACE_QUESTION, starter, startingProject, STARTING_CODE, STARTER_MY_BOX,
} from '../src/project/starter';
import { exportProject, importProject } from '../src/project/projectFile';
import { pointsFor, STARTING_POINTS, StartingPoints } from '../src/ui/Box';
import type { Project } from '../src/project/types';
import type { Brief } from '../src/project/brief';
import { elements } from './helpers';

const example = (name: string) => readFileSync(new URL(`../../firmware/examples/${name}`, import.meta.url), 'utf8');
const WITH_PROJECT = ['pocket_synth', 'midi_controller', 'rhythm_game', 'addon_mod', 'toolkit'];

/** A team that typed a name and filled in its card, still on the beat machine. */
function team(): Project {
  const p = starter();
  p.name = 'Bass Bus';
  p.brief = { community: 'Our bus riders', person: 'a driver', need: 'music on the way', picked: false,
    pitch: { who: 'riders', problem: 'quiet rides', sound: 'warm' } };
  return p;
}

describe('starting point projects', () => {
  it.each(WITH_PROJECT)('%s comes from firmware/examples and round-trips through a project file', (id) => {
    const p = startingProject(id)!;
    expect(p.personality).toBe(id);
    expect(p).toMatchObject(JSON.parse(example(`${id}_project.json`)));
    expect(STARTING_CODE[id]).toBe(example(`${id}.py`));
    const back = importProject(exportProject(p, STARTING_CODE[id], []));
    expect(back.ok).toBe(true);
    if (back.ok) {
      expect(back.file.project).toEqual(p);
      expect(back.file.code).toBe(STARTING_CODE[id]);
    }
  });

  it('each card has a project', () => {
    expect(STARTING_POINTS.every(([id]) => startingProject(id) !== null)).toBe(true);
    expect(startingProject('beat_machine')).toMatchObject(starter());
  });

  it('the MIDI controller turns MIDI on', () => {
    expect(startingProject('midi_controller')!.midi.enabled).toBe(true);
  });

  it('gives a fresh copy each time', () => {
    const a = startingProject('rhythm_game')!;
    a.pads[0] = null;
    expect(startingProject('rhythm_game')!.pads[0]).toBe('clap');
  });
});

describe('choosing a starting point', () => {
  it.each(WITH_PROJECT)('%s asks first, then loads its project and code and keeps the name and card', (id) => {
    const asked: string[] = [];
    const next = chooseStartingPoint(id, team(), (q) => { asked.push(q); return true; })!;
    expect(asked).toEqual([REPLACE_QUESTION]);
    expect(next.code).toBe(STARTING_CODE[id]);
    expect(next.project.personality).toBe(id);
    expect(next.project.sounds).toEqual(startingProject(id)!.sounds);
    expect(next.project.name).toBe('Bass Bus');
    expect(next.project.brief).toEqual({ ...team().brief, picked: true });
  });

  it('changes nothing when the team says no', () => {
    expect(chooseStartingPoint('pocket_synth', team(), () => false)).toBeNull();
  });

  it('keeps the current beat machine project without asking', () => {
    let asked = 0;
    expect(chooseStartingPoint('beat_machine', team(), () => { asked++; return true; })).toBeNull();
    expect(asked).toBe(0);
  });
  it('switching back to the beat machine loads its sounds and code', () => {
    const current = chooseStartingPoint('pocket_synth', team(), () => true)!.project;
    const next = chooseStartingPoint('beat_machine', current, () => true)!;
    expect(next.project.sounds).toEqual(starter().sounds);
    expect(next.project.brief).toEqual(current.brief);
    expect(next.code).toBe(STARTER_MY_BOX);
  });

});

describe('the starting point cards', () => {
  function cards(project: Project) {
    const calls = { briefs: [] as Brief[], starts: [] as string[] };
    const tree = elements(h(StartingPoints, {
      project,
      onBrief: (b) => calls.briefs.push(b),
      onStartFrom: (id) => calls.starts.push(id),
    }));
    const click = (title: string) => {
      const card = tree.find((e) => e.type === 'button' && JSON.stringify(e.props.children).includes(title))!;
      (card.props.onClick as () => void)();
    };
    return { calls, click };
  }

  it('a card with a project hands over to the load, and sets nothing itself', () => {
    const { calls, click } = cards(team());
    click('Pocket synth');
    click('Rhythm game');
    expect(calls.starts).toEqual(['pocket_synth', 'rhythm_game']);
    expect(calls.briefs).toEqual([]);
  });

  it('the beat machine just counts as picked', () => {
    const { calls, click } = cards(team());
    click('Beat machine');
    expect(calls.starts).toEqual([]);
    expect(calls.briefs.map((b) => b.picked)).toEqual([true]);
  });

  it('leaves out add-on mods on a box with no sensors, unless one is plugged in or already picked', () => {
    const ids = (...args: Parameters<typeof pointsFor>) => pointsFor(...args).map(([id]) => id);
    const all = STARTING_POINTS.map(([id]) => id);
    expect(ids(team(), {})).toEqual(all);                                      // an older box: not known
    expect(ids(team(), { sensors: ['motion'] })).toEqual(all);
    expect(ids(team(), { sensors: [] })).toEqual(all.filter((id) => id !== 'addon_mod'));
    expect(ids(team(), { sensors: [], pluggedAddons: ['touch'] })).toEqual(all);
    expect(ids(startingProject('addon_mod')!, { sensors: [] })).toEqual(all);
  });

  it('the starter code is still the beat machine code', () => {
    expect(STARTING_CODE.beat_machine).toBe(STARTER_MY_BOX);
  });
});
