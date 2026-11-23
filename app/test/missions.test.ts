import { describe, expect, it } from 'vitest';
import { demoDetails, doneIds, earnedIds, MISSIONS, nextMission } from '../src/missions/missions';
import { emptyBrief, type Brief } from '../src/project/brief';
import { setPath } from '../src/project/starter';
import { SECTIONS } from '../src/ui/Controls';
import { PANELS } from '../src/ui/PanelView';
import { helloSensors } from '../src/serial/link';
import { sensorNote } from '../src/ui/sensorNote';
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

  it('4: a box that names its sensors keeps the sensor rule', () => {
    const s = freshState({ knobMoved: true, sensorMoved: true, sensors: ['motion', 'hand'] });
    expect(byId(4).done(s)).toBe(false);
    expect(byId(4).hint(s)).toBe('Pick what a tilt or your hand changes.');
    const mapped = setPath(s.project, 'moves.tilt_x', { target: 'selected.pitch', min: -12, max: 12 });
    expect(byId(4).done({ ...s, project: mapped })).toBe(true);
    expect(byId(4).done({ ...s, project: mapped, sensorMoved: false })).toBe(false);
    expect(byId(4).hint({ ...s, project: mapped, knobMoved: false })).toBe('Turn a knob.');
    expect(byId(4).hint({ ...s, project: mapped, sensorMoved: false })).toBe('Move the box or your hand.');
    // one sensor is enough for the sensor rule, and a remapped knob alone does not pass it
    const knob = setPath(s.project, 'knobs.tone', { target: 'selected.pitch', min: 55, max: 880 });
    expect(byId(4).done({ ...s, sensors: ['hand'], project: knob, sensorMoved: false })).toBe(false);
  });

  it('4: with no sensors, a turned knob and a knob set to a new sound setting pass', () => {
    const s = freshState({ sensors: [] });
    expect(byId(4).done({ ...s, knobMoved: true })).toBe(false);
    expect(byId(4).hint(s)).toBe('This box has no motion or hand sensor. Make a knob change a new sound setting in Controls, then Knobs.');
    const knob = setPath(s.project, 'knobs.tone', { target: 'selected.pitch', min: 55, max: 880 });
    expect(byId(4).done({ ...s, project: knob })).toBe(false);
    expect(byId(4).hint({ ...s, project: knob })).toBe('Turn that knob on the box.');
    expect(byId(4).done({ ...s, project: knob, knobMoved: true })).toBe(true);
  });

  it('4: with no sensors, the starter mapping, nothing, or a beat setting is not a new sound setting', () => {
    const s = freshState({ sensors: [], knobMoved: true });
    const range = setPath(s.project, 'knobs.tone', { ...s.project.knobs.tone, max: 4000 });   // same setting, new range
    expect(byId(4).done({ ...s, project: range })).toBe(false);
    expect(byId(4).done({ ...s, project: setPath(s.project, 'knobs.fx', { target: 'none', min: 0, max: 1 }) })).toBe(false);
    expect(byId(4).done({ ...s, project: setPath(s.project, 'knobs.fx', { target: 'beat.tempo', min: 60, max: 180 }) })).toBe(false);
    expect(byId(4).done({ ...s, project: setPath(s.project, 'knobs.fx', { target: 'fx.drive', min: 0, max: 1 }) })).toBe(true);
    // a sensor event and mapping do not stand in for the knob change
    const tilt = setPath(s.project, 'moves.tilt_x', { target: 'selected.pitch', min: -12, max: 12 });
    expect(byId(4).done({ ...s, project: tilt, sensorMoved: true })).toBe(false);
  });

  it('4: a hello without the sensors field keeps the sensor rule', () => {
    const knob = setPath(freshState().project, 'knobs.tone', { target: 'selected.pitch', min: 55, max: 880 });
    const s = freshState({ knobMoved: true, project: knob });
    expect(byId(4).done(s)).toBe(false);
    expect(byId(4).hint(s)).toBe('Pick what a tilt or your hand changes.');
    expect(byId(4).done({ ...s, sensors: undefined })).toBe(false);
  });

  it('5: needs changed code, a run without errors, and one used AI answer', () => {
    const s = freshState({ code: 'import box\n# mine\n', hookRan: true, aiAnswersUsed: 1 });
    expect(byId(5).done(s)).toBe(true);
    expect(byId(5).done({ ...s, aiAnswersUsed: 0 })).toBe(false);
    expect(byId(5).done({ ...s, hookRan: false })).toBe(false);
    expect(byId(5).done({ ...s, code: s.starterCode })).toBe(false);
  });

  it('6: needs a picked starting point and a filled card, and says which is missing', () => {
    const s = freshState();
    const card = { ...emptyBrief(), community: 'my block', person: 'my cousin, 7', need: 'a loud toy' };
    expect(byId(6).done(s)).toBe(false);
    expect(byId(6).hint(s)).toBe("Fill in who it's for on the Box page.");
    const pickedOnly = setPath(s.project, 'brief', { ...emptyBrief(), picked: true });
    expect(byId(6).done({ ...s, project: pickedOnly })).toBe(false);
    expect(byId(6).hint({ ...s, project: pickedOnly })).toBe("Fill in who it's for on the Box page.");
    const cardOnly = setPath(s.project, 'brief', card);
    expect(byId(6).done({ ...s, project: cardOnly })).toBe(false);
    expect(byId(6).hint({ ...s, project: cardOnly })).toBe('Pick a starting point on the Box page.');
    // staying on the beat machine counts once the team clicks it
    const both = setPath(s.project, 'brief', { ...card, picked: true });
    expect(both.personality).toBe('beat_machine');
    expect(byId(6).done({ ...s, project: both })).toBe(true);
  });

  it('6: a changed starting point alone is not enough', () => {
    const s = freshState();
    expect(byId(6).done({ ...s, project: setPath(s.project, 'personality', 'pocket_synth') })).toBe(false);
  });

  it('changing a pitch line makes the earlier saved demo out of date', () => {
    const project = setPath(freshState().project, 'brief', { ...emptyBrief(), pitch: { who: 'Us', problem: 'X', sound: 'Y' } });
    const saved = demoDetails(project);
    expect(demoDetails(setPath(project, 'brief.pitch.sound', 'Z'))).not.toBe(saved);
    expect(demoDetails(setPath(project, 'volume', 0.5))).toBe(saved);
  });

  it('7: needs name, logo, demo lock, three pitch lines and a save, and says which is missing', () => {
    let s = freshState();
    expect(byId(7).hint(s)).toContain('brand name');
    let project = setPath(s.project, 'screen.boot_text', 'MIC CHECK');
    expect(byId(7).hint({ ...s, project })).toContain('logo');
    project = setPath(project, 'screen.logo', [...Array(31).fill(0), 1]);
    expect(byId(7).hint({ ...s, project })).toContain('demo lock');
    project = setPath(project, 'demo_lock', true);
    s = { ...s, project };
    expect(byId(7).hint(s)).toBe('Write your three pitch lines on the Box page.');
    expect(byId(7).done(s)).toBe(false);
    const saved = { ...s, demoSaved: true };
    expect(byId(7).done(saved)).toBe(false);
    expect(byId(7).hint(saved)).toBe('Write your three pitch lines on the Box page.');
    const pitch: Brief['pitch'] = { who: 'kids on my block', problem: 'no music room', sound: '' };
    const partly = { ...saved, project: setPath(saved.project, 'brief', { ...emptyBrief(), pitch }) };
    expect(byId(7).done(partly)).toBe(false);
    const full = { ...saved, project: setPath(saved.project, 'brief', { ...emptyBrief(), pitch: { ...pitch, sound: 'big drums' } }) };
    expect(byId(7).done(full)).toBe(true);
    expect(byId(7).hint({ ...full, demoSaved: false })).toContain('Save');   // save is the last thing asked
    // the pitch "who" shows the community until the team writes its own, so that counts
    const fromCard = { ...emptyBrief(), community: 'my block', pitch: { who: '', problem: 'no music room', sound: 'big drums' } };
    expect(byId(7).done({ ...saved, project: setPath(saved.project, 'brief', fromCard) })).toBe(true);
  });

  it('7: a blank boot name is not a brand name (the toolkit starts blank)', () => {
    const s = freshState();
    const blank = setPath(s.project, 'screen.boot_text', '  ');
    expect(byId(7).hint({ ...s, project: blank })).toContain('brand name');
  });

  it('earned missions stay earned', () => {
    const one = freshState({ padsSeen: [...Array(16).keys()] });
    expect(doneIds(one)).toEqual([1]);
    expect(earnedIds(one, [4, 3])).toEqual([1, 3, 4]);
    expect(earnedIds(one, [1])).toEqual([1]);
    expect(nextMission(freshState(), [1, 2, 3])?.id).toBe(4);
    expect(nextMission(one, [2])?.id).toBe(3);
    expect(nextMission(freshState(), [1, 2, 3, 4, 5, 6, 7])).toBeNull();
  });

  it('nextMission skips finished ones and ends at null', () => {
    expect(MISSIONS).toHaveLength(7);
    expect(nextMission(freshState({ padsSeen: [...Array(16).keys()] }))?.id).toBe(2);
  });

  it('names only pages and Controls sections that exist', () => {
    const pages = PANELS.map(([, label]) => label);
    const sections = SECTIONS.map(([, label]) => label);
    let s = freshState();
    const hints = [byId(4).hint({ ...s, sensors: [] }), byId(6).hint(s), byId(7).hint(s)];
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


describe('built-in sensors from the hello', () => {
  it('reads the list, and a missing field as not known', () => {
    expect(helloSensors({ sensors: ['motion', 'hand'] })).toEqual(['motion', 'hand']);
    expect(helloSensors({ sensors: [] })).toEqual([]);
    expect(helloSensors({})).toBeNull();
    expect(helloSensors({ sensors: 'motion' })).toBeNull();
    expect(helloSensors({ sensors: ['hand', 'laser'] })).toEqual(['hand']);
  });

  it('shows one line on Moves or Hand only when the box said that sensor is missing', () => {
    expect(sensorNote([], 'motion')).toBe('This box has no motion sensor, so the settings here will not do anything on it.');
    expect(sensorNote(['motion'], 'hand')).toBe('This box has no hand sensor, so the settings here will not do anything on it.');
    expect(sensorNote(['motion'], 'motion')).toBeNull();
    expect(sensorNote(null, 'hand')).toBeNull();
  });
});
