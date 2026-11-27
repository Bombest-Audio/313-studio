import { describe, expect, it } from 'vitest';
import { h } from 'preact';
import { readFileSync } from 'node:fs';
import {
  chooseStartingPoint, isUntouched, REPLACE_QUESTION, setPath, starter, starterCodeFor, starterFor, startingProject,
  STARTING_CODE, STARTER_MY_BOX,
} from '../src/project/starter';
import { BOXES, MORE_POINTS, shownBox, shownName, STARTING_POINTS } from '../src/project/boxes';
import { exportProject, fileNameFor, importProject } from '../src/project/projectFile';
import { pointsFor, StartingPoints } from '../src/ui/Box';
import type { Project } from '../src/project/types';
import type { Brief } from '../src/project/brief';
import { elements, textIn } from './helpers';

const example = (name: string) => readFileSync(new URL(`../../firmware/examples/${name}`, import.meta.url), 'utf8');
const OTHERS = ['melodic_synth', 'effects_box', 'pocket_synth', 'midi_controller', 'rhythm_game', 'addon_mod', 'toolkit'];

/** A team that typed a name and filled in its card, still on the drum machine. */
function team(): Project {
  const p = starter();
  p.name = 'Bass Bus';
  p.brief = { team: 'abcd1234', community: 'Our bus riders', person: 'a driver', need: 'music on the way', picked: false,
    pitch: { who: 'riders', problem: 'quiet rides', sound: 'warm' } };
  return p;
}

describe('starting point projects', () => {
  it.each(OTHERS)('%s comes from firmware/examples and round-trips through a project file', (id) => {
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
    expect(STARTING_POINTS.every(({ id }) => startingProject(id) !== null)).toBe(true);
    expect(startingProject('beat_machine')).toMatchObject(starter());
  });

  it('the MIDI controller turns MIDI on', () => {
    expect(startingProject('midi_controller')!.midi.enabled).toBe(true);
  });

  it('gives a fresh copy each time', () => {
    const a = startingProject('rhythm_game')!;
    a.pads[0] = null;
    expect(startingProject('rhythm_game')!.pads[0]).toBe('n1');
  });
});

/** The team changed one sound, so switching would lose work. */
function changed(p: Project): Project {
  return { ...p, sounds: { ...p.sounds, mine: { wave: 'saw', pitch: 100, decay_ms: 100, volume: 1 } } };
}

const yes = () => true;
const never = () => { throw new Error('asked'); };

describe('choosing a starting point', () => {
  it.each(OTHERS)('%s asks first when there is work to lose, then loads its project and code and keeps the name and card', (id) => {
    const asked: string[] = [];
    const next = chooseStartingPoint(id, changed(team()), STARTER_MY_BOX, (q) => { asked.push(q); return true; })!;
    expect(asked).toEqual([REPLACE_QUESTION]);
    expect(next.code).toBe(STARTING_CODE[id]);
    expect(next.project.personality).toBe(id);
    expect(next.project.sounds).toEqual(startingProject(id)!.sounds);
    expect(next.project.name).toBe('Bass Bus');
    expect(next.project.brief).toEqual({ ...team().brief, picked: true });
  });

  it('asks nothing on an untouched project, even with the name and card filled in', () => {
    const next = chooseStartingPoint('melodic_synth', team(), STARTER_MY_BOX, never)!;
    expect(next.project.personality).toBe('melodic_synth');
    expect(next.project.brief?.team).toBe('abcd1234');
    const again = chooseStartingPoint('effects_box', next.project, next.code, never)!;       // changed their mind at once
    expect(again.project.personality).toBe('effects_box');
  });

  it('asks nothing after an untouched box was saved and gave its beat back with rows and defaults added', () => {
    const p = startingProject('melodic_synth')!;
    const beat = { ...p.beat, patterns: [{ ...p.beat.patterns[0], n16: '................' }] };
    expect(isUntouched({ ...p, beat }, STARTING_CODE.melodic_synth)).toBe(true);
  });

  it('knows work when it sees it: sounds, pads, beat, knobs, screen, effects, demo lock or code', () => {
    const p = startingProject('melodic_synth')!;
    const code = STARTING_CODE.melodic_synth;
    expect(isUntouched(p, code)).toBe(true);
    expect(isUntouched({ ...p, volume: 0.9, name: 'Us' }, code)).toBe(true);
    expect(isUntouched(p, code + '# mine\n')).toBe(false);
    for (const [path, value] of [['sounds.n1.decay_ms', 99], ['pads.11', 'n1'], ['beat.patterns.0.n1', 'xxxxxxxxxxxxxxxx'],
      ['beat.tempo', 101], ['knobs.decay.max', 1000], ['screen.boot_text', 'US'], ['fx.drive', 0.5], ['demo_lock', true],
      ['moves.shake', 'tempo_down'], ['midi.channel', 9]] as const) {
      expect(isUntouched(setPath(p, path, value), code), path).toBe(false);
    }
    expect(isUntouched({ ...p, personality: 'never_heard_of_it' }, code)).toBe(false);
  });

  it('asks when the box has a beat the page has not heard yet', () => {
    const asked: string[] = [];
    chooseStartingPoint('melodic_synth', starter(), STARTER_MY_BOX, (q) => { asked.push(q); return false; }, true);
    expect(asked).toEqual([REPLACE_QUESTION]);
  });

  it('changes nothing when the team says no', () => {
    expect(chooseStartingPoint('pocket_synth', changed(team()), STARTER_MY_BOX, () => false)).toBeNull();
  });

  it.each(BOXES.map(({ id }) => id))('picking %s again keeps its work without asking', (id) => {
    const p = changed(startingProject(id)!);
    expect(chooseStartingPoint(id, p, 'mine', never)).toBeNull();
  });

  it('start from nothing asks again, since it is asked for by name', () => {
    expect(chooseStartingPoint('toolkit', changed(startingProject('toolkit')!), 'mine', yes)!.project.sounds).toEqual(startingProject('toolkit')!.sounds);
  });

  it('switching back to the drum machine loads its sounds and code', () => {
    const current = chooseStartingPoint('pocket_synth', team(), STARTER_MY_BOX, never)!;
    const next = chooseStartingPoint('beat_machine', current.project, current.code, never)!;
    expect(next.project.sounds).toEqual(starter().sounds);
    expect(next.project.brief).toEqual(current.project.brief);
    expect(next.code).toBe(STARTER_MY_BOX);
  });

  it('a name the team never typed changes with the box', () => {
    const synth = chooseStartingPoint('melodic_synth', starter(), STARTER_MY_BOX, never)!;
    expect(synth.project.name).toBe('Melodic synth');
    expect(chooseStartingPoint('effects_box', synth.project, synth.code, never)!.project.name).toBe('Effects processor');
  });
});

describe('comparing with the team\'s own box', () => {
  it('starterFor and starterCodeFor give the box the project is on, and the drum machine for anything else', () => {
    for (const { id } of BOXES) {
      expect(starterFor({ personality: id }).personality).toBe(id);
      expect(starterCodeFor({ personality: id })).toBe(STARTING_CODE[id]);
    }
    for (const id of ['', 'nope', 'constructor', '__proto__']) {
      expect(starterFor({ personality: id }).personality).toBe('beat_machine');
      expect(starterCodeFor({ personality: id })).toBe(STARTER_MY_BOX);
    }
  });
});

describe('the name at the top of the app', () => {
  it('names the box until the team types a name, then shows both', () => {
    expect([shownName(starter()), shownBox(starter())]).toEqual(['Drum machine', null]);
    for (const { id, title } of BOXES.slice(1)) {
      expect([shownName(startingProject(id)!), shownBox(startingProject(id)!)]).toEqual([title, null]);
    }
    expect([shownName(team()), shownBox(team())]).toEqual(['Bass Bus', 'Drum machine']);
    expect(shownBox({ ...team(), personality: 'toolkit' })).toBeNull();
  });

  it('is the name in the file a team exports', () => {
    expect([starter(), startingProject('melodic_synth')!, team()].map(fileNameFor)).toEqual(['drum-machine.313.json', 'melodic-synth.313.json', 'bass-bus.313.json']);
  });
});

describe('the starting point cards', () => {
  function cards(project: Project, points = STARTING_POINTS) {
    const calls = { briefs: [] as Brief[], starts: [] as string[] };
    const tree = elements(h(StartingPoints, {
      label: 'Pick your box', points, columns: 3, project,
      onBrief: (b: Brief) => calls.briefs.push(b),
      onStartFrom: (id: string) => calls.starts.push(id),
    }));
    const buttons = tree.filter((e) => e.type === 'button');
    const card = (title: string) => buttons.find((e) => textIn(e.props.children).startsWith(title))!;
    const click = (title: string) => (card(title).props.onClick as () => void)();
    return { calls, click, card, buttons, tree };
  }

  it('shows four boxes, each with its table sign, and the rest apart', () => {
    expect(BOXES.map((b) => [b.title, b.sign])).toEqual([['Drum machine', 'D'], ['Melodic synth', 'S'], ['Effects processor', 'E'], ['Melody game', 'G']]);
    const { buttons, card, tree } = cards(starter(), BOXES);
    expect(buttons.map((b) => b.props.role)).toEqual([undefined, undefined, undefined, undefined]);      // plain buttons: no arrow keys to expect
    expect(tree.find((e) => e.props.role === 'group')!.props['aria-label']).toBe('Pick your box');
    expect(card('Drum machine').type).toBe('button');
    expect(MORE_POINTS.map((p) => p.id)).toEqual(['pocket_synth', 'midi_controller', 'addon_mod']);
  });

  it('marks a card only once the team picked it, and says so', () => {
    const before = cards(team(), BOXES);
    expect(before.buttons.map((b) => b.props['aria-pressed'])).toEqual([false, false, false, false]);
    expect(before.buttons.some((b) => textIn(b.props.children).includes('Picked'))).toBe(false);
    const after = cards({ ...team(), brief: { ...team().brief!, picked: true } }, BOXES);
    expect(after.buttons.map((b) => b.props['aria-pressed'])).toEqual([true, false, false, false]);
    expect(after.buttons.map((b) => textIn(b.props.children).endsWith('Picked'))).toEqual([true, false, false, false]);
  });

  it('another box hands over to the load, and sets nothing itself', () => {
    const { calls, click } = cards(team());
    click('Melodic synth');
    click('Pocket synth');
    expect(calls.starts).toEqual(['melodic_synth', 'pocket_synth']);
    expect(calls.briefs).toEqual([]);
  });

  it('the box the team already has just counts as picked, once', () => {
    const { calls, click } = cards(team());
    click('Drum machine');
    expect(calls.starts).toEqual([]);
    expect(calls.briefs.map((b) => b.picked)).toEqual([true]);
    const synth = chooseStartingPoint('melodic_synth', team(), STARTER_MY_BOX, never)!.project;
    const second = cards(synth);
    second.click('Melodic synth');
    expect(second.calls).toEqual({ briefs: [], starts: [] });
  });

  it('leaves out add-on mods on a box with no sensors, unless one is plugged in or already picked', () => {
    const ids = (...args: Parameters<typeof pointsFor>) => pointsFor(...args).map(({ id }) => id);
    const all = MORE_POINTS.map(({ id }) => id);
    expect(ids(team(), {})).toEqual(all);                                      // an older box: not known
    expect(ids(team(), { sensors: ['motion'] })).toEqual(all);
    expect(ids(team(), { sensors: [] })).toEqual(all.filter((id) => id !== 'addon_mod'));
    expect(ids(team(), { sensors: [], pluggedAddons: ['touch'] })).toEqual(all);
    expect(ids(startingProject('addon_mod')!, { sensors: [] })).toEqual(all);
  });

  it('follows the writing rules', () => {
    for (const { title, text } of STARTING_POINTS) {
      expect(title + text).not.toMatch(/[\u2013\u2014]/);
      for (const line of text.split(/(?<=[.!?])\s+/)) expect(line.split(/\s+/).length).toBeLessThan(25);
    }
  });
});
