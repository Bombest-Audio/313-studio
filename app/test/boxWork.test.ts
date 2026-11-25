import { describe, expect, it } from 'vitest';
import { engineIsOld, isOtherTeams, OLD_ENGINE_NOTE, OTHER_TEAM_NOTE, saveNote, teamOn, type SaveState } from '../src/project/boxWork';
import { withTeam } from '../src/project/brief';
import { exportProject, importProject } from '../src/project/projectFile';
import { starter } from '../src/project/starter';

const ours = withTeam(starter(), 'ours1234');
const theirs = withTeam(starter(), 'them5678');

describe('whose work a box holds', () => {
  it('reads the team id out of what the box sent', () => {
    expect(teamOn(theirs)).toBe('them5678');
    for (const box of [null, undefined, 'x', 7, [], {}, { brief: null }, { brief: { team: 'bad id!' } }, starter()]) expect(teamOn(box)).toBe('');
  });

  it('another team is an id that is not ours', () => {
    expect(isOtherTeams(ours, theirs)).toBe(true);
    expect(isOtherTeams(ours, withTeam(starter(), 'ours1234'))).toBe(false);
  });

  it('a box with an id is another team when this Chromebook has no id yet', () => {
    expect(isOtherTeams(starter(), theirs)).toBe(true);
  });

  it('a fresh box, an older one, the virtual one or no answer is never another team', () => {
    for (const box of [starter(), {}, null, undefined, ours]) expect(isOtherTeams(ours, box)).toBe(false);
    expect(isOtherTeams(starter(), starter())).toBe(false);
  });

  it('the id goes through an export and an import', () => {
    const back = importProject(exportProject(ours, '', []));
    expect(back.ok && isOtherTeams(back.file.project, ours)).toBe(false);
    expect(back.ok && teamOn(back.file.project)).toBe('ours1234');
  });
});

describe('an engine that needs an update', () => {
  it('is older than 0.2.0', () => {
    for (const v of ['0.1.0', '0.1', '0.1.9', '0.0.5']) expect(engineIsOld(v), v).toBe(true);
    for (const v of ['0.2.0', '0.2', '0.2.1', '0.10.0', '1.0.0', '0.2.0-test']) expect(engineIsOld(v), v).toBe(false);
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
    const note = saveNote({ connected: true, simulated: false, otherTeam: false, carried: false, replaced: false, ...over });
    return note && `${note.lead} ${note.next}`;
  };

  it('says nothing when there is nothing to say, or no box', () => {
    expect(at()).toBeNull();
    expect(at({ connected: false, replaced: true, otherTeam: true, carried: true })).toBeNull();
  });

  it('warns about another team first', () => {
    expect(at({ otherTeam: true, carried: true, replaced: true })).toBe(OTHER_TEAM_NOTE);
    expect(OTHER_TEAM_NOTE).toBe("This box has another team's work. Press Save to box to put yours on it.");
    expect(at({ otherTeam: true, simulated: true })).toBe(OTHER_TEAM_NOTE);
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
