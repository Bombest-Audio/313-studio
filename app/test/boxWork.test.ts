import { describe, expect, it } from 'vitest';
import {
  boxWork, COPY_NOTE, engineIsOld, isBoxProject, mustAsk, NONE_NOTE, OLD_ENGINE_NOTE, OTHER_TEAM_NOTE, pressAgain, readSaves, saveNote, SILENT_NOTE, saveOn, teamOn, withSave, withTry,
  type SaveState,
} from '../src/project/boxWork';
import { importedHere, withTeam } from '../src/project/brief';
import { exportProject, importProject } from '../src/project/projectFile';
import { starter, startingProject } from '../src/project/starter';
import type { Project } from '../src/project/types';

const ours = withTeam(starter(), 'ours1234');
const theirs = withTeam(starter(), 'them5678');

const synth = () => startingProject('melodic_synth')!;
/** What a box sends after this project was saved to it. */
const saved = (project: Project, save: string) => JSON.parse(JSON.stringify(withSave(project, save)));

describe('whose work a box holds', () => {
  const work = (project: Project, box: unknown, saves: string[] = [], simulated = false) => boxWork(project, box, saves, simulated);

  it('reads the team id and the save id out of what the box sent', () => {
    expect(teamOn(theirs)).toBe('them5678');
    expect(saveOn(saved(theirs, 'save0001'))).toBe('save0001');
    for (const box of [null, undefined, 'x', 7, [], {}, { brief: null }, { brief: { team: 'bad id!', save: 'bad id!' } }, { brief: { save: 7 } }, starter()]) {
      expect(teamOn(box)).toBe('');
      expect(saveOn(box)).toBe('');
    }
  });

  it('is ours when it holds the last save from here', () => {
    expect(work(ours, saved(ours, 'save0001'), ['save0001'])).toBe('ours');
  });

  it('another team is an id that is not ours, whatever else it holds', () => {
    expect(work(ours, theirs, ['save0001'])).toBe('other');
    expect(work(ours, saved(theirs, 'save0001'), ['save0001'])).toBe('other');
    expect(work(starter(), theirs)).toBe('other');                          // this Chromebook has no id yet
    expect(work(ours, theirs, [], true)).toBe('other');
  });

  it('a spare, a new flash or a lost project.json never takes the place of work that was saved', () => {
    for (const box of [starter(), { ...starter(), name: 'Fallback' }, saved(starter(), 'save9999')]) expect(work(ours, box, ['save0001'])).toBe('none');
  });

  it('our own id with an older save is a copy', () => {
    expect(work(ours, saved(ours, 'save0001'), ['save0002'])).toBe('copy');
    expect(work(ours, ours, ['save0002'])).toBe('copy');
    expect(work(ours, ours)).toBe('copy');                                  // saved from another Chromebook
  });

  it('a save that broke off may or may not have reached the box, so both count', () => {
    for (const save of ['save0003', 'save0002']) expect(work(ours, saved(ours, save), ['save0003', 'save0002'])).toBe('ours');
  });

  it('saves that keep breaking off never push out the one that reached a box', () => {
    let saves = ['reached1'];
    for (const save of ['broke001', 'broke002', 'broke003', 'broke004']) saves = withTry(saves, save);
    expect(saves).toEqual(['broke004', 'broke003', 'reached1']);
    expect(withTry([], 'broke001')).toEqual(['broke001']);
  });

  it('a Chromebook and a box that were never saved to are ours', () => {
    expect(work(starter(), starter())).toBe('ours');
    expect(work(ours, starter())).toBe('ours');                             // an export makes an id, but nothing was saved
  });

  it('another kind of box is never ours: its beat does not fit', () => {
    expect(work(synth(), starter())).toBe('none');
    expect(work(synth(), starter(), [], true)).toBe('none');
    expect(work(withTeam(synth(), 'ours1234'), saved(ours, 'save0001'), ['save0001'])).toBe('copy');
  });

  it('the virtual box started from this project', () => {
    expect(work(ours, ours, ['save0002'], true)).toBe('ours');
    expect(work(ours, starter(), ['save0002'], true)).toBe('ours');
  });

  it('a box that sent no whole project has not said', () => {
    for (const box of [null, undefined, 'x', 7, [], {}, { brief: { team: 'ours1234' } }, { ...ours, beat: null }, { ...ours, pads: {} }, { ...ours, sounds: [] }]) {
      expect(isBoxProject(box)).toBe(false);
      for (const simulated of [false, true]) expect(work(ours, box, ['save0001'], simulated)).toBe('unknown');
    }
    expect(isBoxProject(starter())).toBe(true);
  });

  it('the id goes through an export and an import, and the save id does not', () => {
    const back = importProject(exportProject(saved(ours, 'save0001'), '', []));
    expect(back.ok && teamOn(back.file.project)).toBe('ours1234');
    expect(back.ok && saveOn(back.file.project)).toBe('');
  });

  it('stored save ids are read safely', () => {
    expect(readSaves(['save0001', 'bad id!', 7, 'save0002'])).toEqual(['save0001', 'save0002']);
    expect(readSaves(['save0001', 'save0002', 'save0003', 'save0004'])).toHaveLength(3);
    for (const stored of [null, 'x', {}, 7]) expect(readSaves(stored)).toEqual([]);
  });
});

describe('Save to box says what it will write over', () => {
  it('never asks on a box that is ours', () => {
    for (const replaced of [false, true]) expect(mustAsk('ours', 'unknown', replaced, false)).toBe(false);
  });

  it("asks before another team's work even when this page has a new project for the box", () => {
    for (const replaced of [false, true]) {
      expect(mustAsk('other', 'unknown', replaced, false)).toBe(true);
      expect(mustAsk('other', 'ours', replaced, false)).toBe(true);
      expect(mustAsk('other', 'other', replaced, false)).toBe(false);       // the page says so already: this press is the answer
    }
  });

  it('asks before a copy or an empty box only when the page has not said it yet', () => {
    for (const work of ['copy', 'none'] as const) {
      expect(mustAsk(work, 'unknown', false, false)).toBe(true);
      expect(mustAsk(work, work, false, false)).toBe(false);
      expect(mustAsk(work, 'unknown', true, false)).toBe(false);            // the page says a new project is waiting
    }
  });

  it('asks once about a box that does not answer', () => {
    for (const replaced of [false, true]) {
      expect(mustAsk('unknown', 'unknown', replaced, false)).toBe(true);
      expect(mustAsk('unknown', 'unknown', replaced, true)).toBe(false);
    }
    expect(mustAsk('other', 'unknown', false, true)).toBe(true);            // it answers at last, and it is not ours
    expect(pressAgain('unknown')).toBe(SILENT_NOTE);
  });
});

describe('an imported project', () => {
  it('keeps the id made on this Chromebook, so two teams with one file stay two teams', () => {
    expect(teamOn(importedHere(theirs, ours))).toBe('ours1234');
    expect(importedHere(theirs, ours).sounds).toBe(theirs.sounds);
  });

  it('gives its id to a Chromebook that has none, so a team can move', () => {
    expect(importedHere(theirs, starter())).toBe(theirs);
  });

  it('a file with no id, such as a catch-up file, leaves each team its own', () => {
    const catchUp = importProject(exportProject(starter(), '', []));
    expect(catchUp.ok && teamOn(importedHere(catchUp.file.project, ours))).toBe('ours1234');
    expect(catchUp.ok && teamOn(importedHere(catchUp.file.project, starter()))).toBe('');
  });
});

describe('an engine that needs an update', () => {
  it('warns below 0.8.0', () => {
    // 0.6.0 is the louder engine without the synth upgrade, so it is old too
    for (const v of ['0.1.0', '0.1', '0.4.0', '0.5.0', '0.6.0', '0.6.9', '0.7.0', '0.7', '0.7.0-test', '0.7.1', '0.7.1-test', '0.7.2', '0.7.2-test', '0.7.3', '0.7.3-test', '0.7.4', '0.7.12', '0.7.12-test', '0.7.13', '0.7.13-test']) expect(engineIsOld(v), v).toBe(true);
    for (const v of ['0.8.0', '0.10.0', '1.0.0', '0.8.0-test']) expect(engineIsOld(v), v).toBe(false);
  });

  it('is not guessed at when the version can not be read', () => {
    for (const v of ['', 'dev', undefined, null, 2]) expect(engineIsOld(v)).toBe(false);
  });

  it('uses the words from the plan', () => {
    expect(OLD_ENGINE_NOTE).toBe('This box needs an update. Tell a helper.');
  });
});

describe('the line about saving', () => {
  const at = (over: Partial<SaveState> = {}) => {
    const note = saveNote({ connected: true, simulated: false, holds: 'ours', carried: false, replaced: false, ...over });
    return note && `${note.lead} ${note.next}`;
  };

  it('says nothing when there is nothing to say, or no box', () => {
    expect(at()).toBeNull();
    expect(at({ holds: 'unknown' })).toBeNull();
    expect(at({ connected: false, replaced: true, holds: 'other', carried: true })).toBeNull();
  });

  it('warns about another team first', () => {
    expect(at({ holds: 'other', carried: true, replaced: true })).toBe(OTHER_TEAM_NOTE);
    expect(OTHER_TEAM_NOTE).toBe("This box has another team's work. Press Save to box to put yours on it.");
    expect(at({ holds: 'other', simulated: true })).toBe(OTHER_TEAM_NOTE);
  });

  it('says what a box without our last save holds, after what is waiting here', () => {
    expect(at({ holds: 'none' })).toBe('This box does not have your work yet. Press Save to box to put it on.');
    expect(at({ holds: 'copy' })).toBe('This box has a different copy of your work. Press Save to box to put this one on it.');
    for (const holds of ['none', 'copy'] as const) {
      expect(at({ holds, carried: true })).toContain('Your virtual box work is here.');
      expect(at({ holds, replaced: true })).toContain('Your newest work is here.');
    }
  });

  it('says press again when only Save to box found it out', () => {
    expect(pressAgain('other')).toBe("this box has another team's work. Press Save to box again to put yours on it.");
    expect(pressAgain('none')).toBe('this box does not have your work yet. Press Save to box again to put it on.');
    for (const note of [NONE_NOTE, COPY_NOTE, OTHER_TEAM_NOTE]) for (const line of note.split('. ')) expect(line.split(' ').length).toBeLessThan(25);
  });

  it('says virtual box work is waiting, on a real box only', () => {
    expect(at({ carried: true, replaced: true })).toBe('Your virtual box work is here. Press Save to box to put it on this box.');
    expect(at({ carried: true, simulated: true })).toBeNull();
  });

  it('after a pick, says to press Save', () => {
    expect(at({ replaced: true })).toContain('Press Save to box to put it on your box');
    expect(at({ replaced: true, simulated: true, carried: true })).toContain('Press Save to box to put it on your box');
  });
});
