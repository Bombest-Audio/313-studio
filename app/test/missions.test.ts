import { describe, expect, it } from 'vitest';
import { demoDetails, doneIds, earnedIds, MISSIONS, nextMission, teamSteps } from '../src/missions/missions';
import { emptyBrief, type Brief } from '../src/project/brief';
import { setPath, starter } from '../src/project/starter';
import { SECTIONS } from '../src/ui/Controls';
import { PANELS } from '../src/ui/PanelView';
import { helloSensors, helloSerial } from '../src/serial/link';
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
    let s = freshState({ soundSaved: true });
    expect(byId(2).done(s)).toBe(false);
    const project = setPath(setPath(s.project, 'sounds.mine', { wave: 'sine', pitch: 200, decay_ms: 100, volume: 1 }), 'pads.0', 'mine');
    s = { ...s, project };
    expect(byId(2).done(s)).toBe(true);
    expect(byId(2).done({ ...s, soundSaved: false })).toBe(false);
  });

  it('2: a new sound that is on no pad does not count', () => {
    const s = freshState({ soundSaved: true });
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
    const s = freshState({ knobTargets: { tone: 'selected.pitch' }, sensorMoved: true });
    expect(byId(4).done(s)).toBe(false);
    expect(byId(4).hint(s)).toContain('tilt or your hand');
    const mapped = setPath(s.project, 'moves.tilt_x', { target: 'selected.pitch', min: -12, max: 12 });
    expect(byId(4).done({ ...s, project: mapped })).toBe(true);
    expect(byId(4).done({ ...s, project: mapped, knobTargets: {} })).toBe(false);
  });

  it('4: a box that names its sensors keeps the sensor rule', () => {
    const s = freshState({ knobTargets: { tone: 'selected.pitch' }, sensorMoved: true, sensors: ['motion', 'hand'] });
    expect(byId(4).done(s)).toBe(false);
    expect(byId(4).hint(s)).toBe('Pick what a tilt or your hand changes.');
    const mapped = setPath(s.project, 'moves.tilt_x', { target: 'selected.pitch', min: -12, max: 12 });
    expect(byId(4).done({ ...s, project: mapped })).toBe(true);
    expect(byId(4).done({ ...s, project: mapped, sensorMoved: false })).toBe(false);
    expect(byId(4).hint({ ...s, project: mapped, knobTargets: {} })).toBe('Turn a knob all the way down, then all the way up.');
    expect(byId(4).hint({ ...s, project: mapped, sensorMoved: false })).toBe('Move the box or your hand.');
    expect(byId(4).done({ ...s, sensors: ['hand'], project: mapped })).toBe(false);
    // one sensor is enough for the sensor rule, and a remapped knob alone does not pass it
    const knob = setPath(s.project, 'knobs.tone', { target: 'selected.pitch', min: 55, max: 880 });
    expect(byId(4).done({ ...s, sensors: ['hand'], project: knob, sensorMoved: false })).toBe(false);
  });

  it('4: with no sensors, a turned knob and a knob set to a new sound setting pass', () => {
    const s = freshState({ sensors: [] });
    expect(byId(4).done({ ...s, knobTargets: { tone: 'selected.pitch' } })).toBe(false);
    expect(byId(4).hint(s)).toBe('This box has no motion or hand sensor. Make a knob change a new sound setting in Controls, then Knobs.');
    const knob = setPath(s.project, 'knobs.tone', { target: 'selected.pitch', min: 55, max: 880 });
    expect(byId(4).done({ ...s, project: knob })).toBe(false);
    expect(byId(4).hint({ ...s, project: knob })).toBe('Turn that knob on the box all the way down, then all the way up.');
    expect(byId(4).done({ ...s, project: knob, knobTargets: { decay: 'selected.pitch' } })).toBe(false);
    expect(byId(4).done({ ...s, project: knob, knobTargets: { tone: 'selected.tone_hz' } })).toBe(false);
    expect(byId(4).done({ ...s, project: knob, knobTargets: { tone: 'selected.pitch' } })).toBe(true);
    const fixed = setPath(knob, 'knobs.tone.max', 55);
    expect(byId(4).done({ ...s, project: fixed, knobTargets: { tone: 'selected.pitch' } })).toBe(false);
  });

  it('4: knob 3 alone is the volume, so only a SHIFT turn counts for its own mapping', () => {
    const s = freshState({ sensors: [] });
    const fx = setPath(s.project, 'knobs.fx', { target: 'fx.drive', min: 0, max: 1 });
    expect(byId(4).hint({ ...s, project: fx })).toBe('Hold SHIFT and turn knob 3 on the box all the way down, then all the way up. Knob 3 alone is the volume.');
    expect(byId(4).done({ ...s, project: fx, knobTargets: { fx: 'volume' } })).toBe(false);   // the box said: a volume turn
    expect(byId(4).done({ ...s, project: fx, knobTargets: { fx: 'fx.drive' } })).toBe(true);
  });

  it('4: with no sensors, the starter mapping, nothing, or a beat setting is not a new sound setting', () => {
    const s = freshState({ sensors: [], knobTargets: { tone: 'selected.pitch' } });
    const range = setPath(s.project, 'knobs.tone', { ...s.project.knobs.tone, max: 4000 });   // same setting, new range
    expect(byId(4).done({ ...s, project: range })).toBe(false);
    expect(byId(4).done({ ...s, project: setPath(s.project, 'knobs.fx', { target: 'none', min: 0, max: 1 }) })).toBe(false);
    expect(byId(4).done({ ...s, project: setPath(s.project, 'knobs.fx', { target: 'beat.tempo', min: 60, max: 180 }) })).toBe(false);
    expect(byId(4).done({ ...s, project: setPath(s.project, 'knobs.fx', { target: 'fx.drive', min: 0, max: 1 }) })).toBe(false);
    expect(byId(4).done({ ...s, knobTargets: { fx: 'fx.drive' },
      project: setPath(s.project, 'knobs.fx', { target: 'fx.drive', min: 0, max: 1 }) })).toBe(true);
    // a sensor event and mapping do not stand in for the knob change
    const tilt = setPath(s.project, 'moves.tilt_x', { target: 'selected.pitch', min: -12, max: 12 });
    expect(byId(4).done({ ...s, project: tilt, sensorMoved: true })).toBe(false);
  });

  it('4: a hello without the sensors field keeps the sensor rule', () => {
    const knob = setPath(freshState().project, 'knobs.tone', { target: 'selected.pitch', min: 55, max: 880 });
    const s = freshState({ knobTargets: { tone: 'selected.pitch' }, project: knob });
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
    expect(byId(6).hint(s)).toBe('On the Box page, fill in the three lines of your community card.');
    const pickedOnly = setPath(s.project, 'brief', { ...emptyBrief(), picked: true });
    expect(byId(6).done({ ...s, project: pickedOnly })).toBe(false);
    expect(byId(6).hint({ ...s, project: pickedOnly })).toBe('On the Box page, fill in the three lines of your community card.');
    const cardOnly = setPath(s.project, 'brief', card);
    expect(byId(6).done({ ...s, project: cardOnly })).toBe(false);
    expect(byId(6).hint({ ...s, project: cardOnly })).toBe('On the Box page, click your box under Pick your box.');
    // staying on the drum machine counts once the team clicks it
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
    expect(byId(7).hint({ ...s, project })).toContain('pitch lines');           // the slides write the pitch, then lock
    const pitched = setPath(project, 'brief', { ...emptyBrief(), pitch: { who: 'kids', problem: 'no music', sound: 'big' } });
    expect(byId(7).hint({ ...s, project: pitched })).toContain('demo lock');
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


describe('the serial number from the hello', () => {
  it('reads a real one, and anything else as none', () => {
    expect(helloSerial({ serial: '313-007' })).toBe('313-007');
    for (const serial of [undefined, null, 7, '', '313-7', '314-007', '313-007 ', '<b>313-007']) expect(helloSerial({ serial })).toBeNull();
  });
});

describe('built-in sensors from the hello', () => {
  it('reads the list, and a missing field as not known', () => {
    expect(helloSensors({ sensors: ['motion', 'hand'] })).toEqual(['motion', 'hand']);
    expect(helloSensors({ sensors: [] })).toEqual([]);
    expect(helloSensors({})).toBeNull();
    expect(helloSensors({ sensors: 'motion' })).toBeNull();
    expect(helloSensors({ sensors: ['hand', 'laser'] })).toEqual(['hand']);
    expect(helloSensors({ sensors: ['laser'] })).toBeNull();
  });

  it('shows one line on Moves or Hand only when the box said that sensor is missing', () => {
    expect(sensorNote([], 'motion')).toBe('This box has no motion sensor, so the settings here will not do anything on it.');
    expect(sensorNote(['motion'], 'hand')).toBe('This box has no hand sensor, so the settings here will not do anything on it.');
    expect(sensorNote(['motion'], 'motion')).toBeNull();
    expect(sensorNote(null, 'hand')).toBeNull();
  });
});

describe('the Beat page count for mission 3', () => {
  it('counts only patterns the team changed, like the mission does', () => {
    const s = starter();
    expect(teamSteps(s, starter())).toBe(0);
    const eight = setPath(s, 'beat.patterns', [{ kick: 'xxxxxxxx........' }]);
    expect(teamSteps(eight, starter())).toBe(8);
  });

  it('does not count a starter beat with reordered or empty rows', () => {
    const s = starter();
    const pattern = Object.fromEntries(Object.entries(s.beat.patterns[0]).reverse());
    const project = setPath(s, 'beat.patterns', [{ ...pattern, silent: '................' }]);
    expect(teamSteps(project, s)).toBe(0);
    expect(byId(3).done(freshState({ project }))).toBe(false);
  });
});
