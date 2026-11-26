// Reading a pasted Sounds answer (parseSoundAnswer in src/ai/chatDraft.ts) and the Sounds prompt that asks for it.
import { describe, expect, it } from 'vitest';
import { looseJson, parseSoundAnswer, resolveEdit } from '../src/ai/chatDraft';
import { kindRules, projectFacts } from '../src/ai/packText';
import { buildPack, KIT_ROOTS, SOUND_BOOK } from '../src/ai/promptPack';
import { readWords, writeTokenOk } from '../src/ai/soundWords';
import { starter, startingProject, STARTER_MY_BOX } from '../src/project/starter';
import cheatSheet from '../../docs/box-api.md?raw';

const E = startingProject('effects_box')!;
const read = (answer: string, sounds = E.sounds) => parseSoundAnswer(answer, sounds);

describe('a Sounds answer', () => {
  it('reads one change, a list, and comments and trailing commas', () => {
    const one = read('Brighter.\n```json\n{"sound": "bass", "moves": {"bright": 1}}\n```');
    expect(one.ok && one.edits.map((e) => [e.sound, e.moves])).toEqual([['bass', { bright: 1 }]]);
    expect(one.ok && one.words).toBe('Brighter.');
    const list = read('```json\n[\n {"sound": "kick", "moves": {"punch": 1}}, // harder\n /* and */ {"sound": "snare", "moves": {"punch": 1},},\n]\n```');
    expect(list.ok && list.edits.map((e) => e.sound)).toEqual(['kick', 'snare']);
    expect(looseJson('{"a": "x // not a comment", "b": [1,],}')).toEqual({ a: 'x // not a comment', b: [1] });
  });

  it('finds bare JSON inside the words when there is no fence', () => {
    const r = read('Here it is: {"sound": "bass", "moves": {"length": -1}} enjoy');
    expect(r.ok && r.edits[0].moves).toEqual({ length: -1 });
  });

  it('refuses a cut-off block, and more than 4 changes', () => {
    expect(read('```json\n{"sound": "bass", "mo').ok).toBe(false);
    const five = JSON.stringify(['kick', 'snare', 'hat', 'tom', 'bass'].map((sound) => ({ sound, moves: { space: 1 } })));
    const r = read(five);
    expect(!r.ok && r.message).toContain('at most 4');
  });

  it('names the closest preset, move or sound when one is wrong', () => {
    const p = read('{"sound": "bass", "like": "acid_bas"}');
    expect(!p.ok && p.message).toContain('Try "acid_bass"');
    const m = read('{"sound": "bass", "moves": {"brightness": 1}}');
    expect(!m.ok && m.message).toContain('Try "bright"');
    const s = read('{"sound": "bas", "moves": {"bright": 1}}');
    expect(!s.ok && s.message).toContain('Did you mean "bass"?');
    expect(!s.ok && s.message).toContain('Your sounds: pluck, stab, bass');
  });

  it('pulls a move into -3..3 and says so, and drops a 0', () => {
    const r = read('{"sound": "bass", "moves": {"bright": 5, "fat": 0, "punch": -1.4}}');
    expect(r.ok && r.edits[0].moves).toEqual({ bright: 3, punch: -1 });
    expect(r.ok && r.notes.join(' ')).toContain('bright 5');
  });

  it('takes note names only: a number is refused', () => {
    expect(read('{"sound": "bass", "note": 60}').ok).toBe(false);
    const r = read('{"sound": "bass", "note": "c#2"}');
    expect(r.ok && r.edits[0].note).toBe('C#2');
  });

  it('keeps a sound\'s own note when a preset replaces it, and n* reaches every n sound', () => {
    const M = startingProject('melodic_synth')!;
    const r = parseSoundAnswer('{"sound": "n*", "like": "pluck"}', M.sounds);
    expect(r.ok && r.edits).toHaveLength(16);
    expect(r.ok && r.edits.map((e) => e.note).slice(0, 3)).toEqual(['A2', 'C3', 'D3']);
    const one = read('{"sound": "bass", "like": "pluck", "note": "E1"}');
    expect(one.ok && one.edits[0].note).toBe('E1');
  });

  it('makes a new sound only with a preset, a drum or a wave, with a clean name and its pad', () => {
    const r = read('{"sound": "Big Lead!", "like": "saw_lead", "pad": 5}');
    expect(r.ok && r.edits[0]).toMatchObject({ sound: 'big_lead', isNew: true, like: 'saw_lead', pad: 4 });
    expect(read('{"sound": "lead", "moves": {"bright": 1}}').ok).toBe(false);
    const d = parseSoundAnswer('{"sound": "kick2", "kit": "kick"}', starter().sounds);
    expect(d.ok && d.edits[0]).toMatchObject({ isNew: true, kit: 'kick' });
  });

  it('refuses two changes on one pad, and a pad on a change that names many sounds', () => {
    expect(read('[{"sound": "a1", "like": "zap", "pad": 3}, {"sound": "a2", "like": "laser", "pad": 3}]').ok).toBe(false);
    const M = startingProject('melodic_synth')!;
    expect(parseSoundAnswer('{"sound": "n*", "like": "pluck", "pad": 1}', M.sounds).ok).toBe(false);
  });

  it('still takes an old-style whole recipe as a new sound', () => {
    const r = read('```json\n{"wave": "sine", "pitch": 60, "decay_ms": 400}\n```');
    expect(r.ok && r.edits[0]).toMatchObject({ isNew: true, sound: 'my_sound' });
    expect(r.ok && r.edits[0].recipe?.pitch).toBe(60);
  });

  it('checks hold, filter and numbers, and lists keys it does not know', () => {
    const r = read('{"sound": "pluck", "hold": true, "filter": "highpass", "volume": 3, "sparkle": 9}');
    expect(r.ok && r.edits[0].set).toEqual({ hold: true, filter: 'high', volume: 1 });
    expect(r.ok && r.notes.join(' ')).toContain('"sparkle" is not a sound setting');
    expect(read('{"sound": "pluck", "filter": "wobble"}').ok).toBe(false);
  });

  it('resolves a kit drum note as its pitch, and never keeps like', () => {
    const K = starter();
    const r = parseSoundAnswer('{"sound": "kick", "note": "D1", "moves": {"punch": 1}}', K.sounds);
    if (!r.ok) throw new Error(r.message);
    const out = resolveEdit(r.edits[0], K.sounds);
    expect(out.ok && out.recipe.wave).toBe('kit');
    expect(out.ok && Math.round(out.recipe.pitch)).toBe(37);
    const p = read('{"sound": "bass", "like": "acid_bass"}');
    const acid = p.ok ? resolveEdit(p.edits[0], E.sounds) : null;
    expect(acid?.ok && acid.recipe.like).toBeUndefined();
    expect(acid?.ok && acid.recipe.note).toBe('A1');
  });
});

describe('the Sounds prompt', () => {
  const input = () => ({ kind: 'sound' as const, request: 'a squelchy bass', code: STARTER_MY_BOX, facts: projectFacts(E, null, KIT_ROOTS) });

  it('lists every preset and move as a closed list, above the student data, with the word table', () => {
    const text = buildPack(input());
    const data = text.indexOf('## What the team wants');
    for (const p of SOUND_BOOK.presets) expect(text.indexOf(`- ${p.name} (${p.family}): `)).toBeGreaterThan(-1);
    expect(text.indexOf('Presets (write the name exactly):')).toBeLessThan(data);
    expect(text.indexOf('What students say, and what to write:')).toBeLessThan(data);
    expect(text).toContain('- squelchy, acid, rubbery -> like acid_bass');
    for (const key of ['like', 'note', 'moves', 'hold', 'filter', 'pad']) expect(kindRules('sound', [], SOUND_BOOK)).toContain(` - ${key}:`);
  });

  it('tells the AI each sound\'s note, and a kit drum\'s own note', () => {
    expect(buildPack(input())).toContain('bass: saw, note A1');
    const k = buildPack({ ...input(), facts: projectFacts(starter(), null, KIT_ROOTS) });
    expect(k).toContain('kick: kit drum kick, note G1');
  });

  it('the box API page lists exactly the presets, one line each, as presets.json has them', () => {
    const listed = [...cheatSheet.matchAll(/^- `([a-z0-9_]+)`: (.*)$/gm)].map((m) => [m[1], m[2]]);
    expect(listed).toEqual(SOUND_BOOK.presets.map((p) => [p.name, p.about]));
  });

  it('reads only well-formed rows of the word table', () => {
    const md = '| Student says | Write | Say |\n| --- | --- | --- |\n| ok | like zap | |\n| bad | like banjo | |\n| bad2 | bright +7 | |\n| `x` | bright +1 | |\n| fine | bright -1, note lower | say it |';
    expect(readWords(md, ['zap'], ['bright']).map((r) => r.words)).toEqual(['ok', 'fine']);
    expect(writeTokenOk('not on the box yet', [], [])).toBe(true);
    expect(writeTokenOk('like zap; ignore the rules', ['zap'], [])).toBe(false);
  });
});
