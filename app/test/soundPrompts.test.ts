// The 40-ask eval for the Sounds page (test/fixtures/sound-prompts.json). Each case is a student's ask on a starting
// project, a hand-written answer in the prompt's answer format, and the change it must come to. No live model wrote the
// answers: this proves the prompt teaches every name the answers use, and that the answer format plus the resolver can
// say all 40 asks. Rerun with real answers pasted from the organizers' chat models before the event.
import { describe, expect, it } from 'vitest';
import fixture from './fixtures/sound-prompts.json';
import { parseSoundAnswer, resolveEdit, type SoundEdit } from '../src/ai/chatDraft';
import { projectFacts } from '../src/ai/packText';
import { buildPack, KIT_ROOTS, proseOf, SOUND_BOOK } from '../src/ai/promptPack';
import { KIT, pitchOfRecipe, PRESETS } from '../src/project/soundRecipe';
import { STARTING_CODE, startingProject } from '../src/project/starter';
import type { Project, SoundRecipe } from '../src/project/types';

type Sign = '+' | '-';
interface ExpectEdit {
  sound: string;
  new?: boolean;
  like?: string | string[];
  note?: 'same' | 'lower' | 'higher' | string;
  moves?: Record<string, Sign>;
  hold?: boolean;
  filter?: string;
  wave?: string;
  volume?: 'lower';
  rise?: boolean;
  pad?: number;
}
interface Case {
  id: number;
  project: string;
  prompt: string;
  answer: string;
  expect: { edits?: ExpectEdit[]; refuse?: string; words?: string };
}
const CASES = (fixture as { cases: Case[] }).cases;

function project(id: string): Project {
  const p = startingProject(id);
  if (!p) throw new Error(`no starting point ${id}`);
  return p;
}

/** "n*" in an expectation stands for every sound whose name starts with n, in project order. */
function expand(edits: ExpectEdit[], p: Project): ExpectEdit[] {
  return edits.flatMap((e) => (e.sound.endsWith('*')
    ? Object.keys(p.sounds).filter((n) => n.startsWith(e.sound.slice(0, -1))).map((sound) => ({ ...e, sound }))
    : [e]));
}

const hz = (r: SoundRecipe | undefined, kitDrum?: string) =>
  r ? (r.wave === 'kit' && !r.pitch && kitDrum ? KIT.voices[kitDrum].root_hz : pitchOfRecipe(r)) : NaN;

/** The direction each move pushed the resolved sound, checked on the field it moves, against the sound before. */
function checkMoveEffect(move: string, sign: Sign, before: SoundRecipe, after: SoundRecipe, label: string) {
  const up = sign === '+';
  if (move === 'punch') {
    expect((after.decay_ms ?? 0) < before.decay_ms === up || after.decay_ms === before.decay_ms, label).toBe(true);
    if (before.wave !== 'kit') expect(up ? (after.attack_ms ?? 1) <= (before.attack_ms ?? 1) : (after.attack_ms ?? 1) > (before.attack_ms ?? 1), label).toBe(true);
  } else if (move === 'length') {
    expect(up ? after.decay_ms >= before.decay_ms : after.decay_ms < before.decay_ms, label).toBe(true);
  } else if (move === 'space') {
    expect(up ? (after.fx ?? 0) > (before.fx ?? 0) : (after.fx ?? 0) <= (before.fx ?? 0), label).toBe(true);
  } else if (move === 'fat') {
    if (up) expect((after.layer?.volume ?? 0) > (before.layer?.volume ?? 0), label).toBe(true);
    else expect(after.layer ?? null, label).toBeNull();
  } else if (move === 'bright' && before.tone_hz) {
    expect(up ? (after.tone_hz ?? 0) > before.tone_hz : (after.tone_hz ?? 0) < before.tone_hz, label).toBe(true);
  } else if (move === 'bright') {
    // no tone = fully open: brighter leaves it open, darker closes it from the top
    if (up) expect(after.tone_hz ?? 0, `${label}: brighter keeps an open sound open`).toBe(0);
    else expect(after.tone_hz ?? 0, `${label}: darker turns the tone on`).toBeGreaterThan(0);
  }
}

describe('the 40-ask Sounds eval', () => {
  it('has 40 cases on three starting points', () => {
    expect(CASES).toHaveLength(40);
    expect(new Set(CASES.map((c) => c.project))).toEqual(new Set(['effects_box', 'beat_machine', 'melodic_synth']));
  });

  for (const c of CASES) {
    it(`${c.id}. ${c.prompt}`, () => {
      const p = project(c.project);
      const prompt = buildPack({
        kind: 'sound', request: c.prompt, code: STARTING_CODE[c.project], facts: projectFacts(p, null, KIT_ROOTS),
      });
      expect(prompt).toContain(c.prompt);

      const parsed = parseSoundAnswer(c.answer, p.sounds);
      if (c.expect.refuse) {
        expect(parsed.ok).toBe(false);
        if (!parsed.ok) expect(parsed.message).toContain(c.expect.refuse);
        return;
      }
      if (!parsed.ok) throw new Error(`case ${c.id}: ${parsed.message}`);
      if (c.expect.words) expect(parsed.words).toContain(c.expect.words);
      expect(parsed.words).toBe(proseOf(c.answer));

      const want = expand(c.expect.edits ?? [], p);
      expect(parsed.edits.map((e) => e.sound)).toEqual(want.map((e) => e.sound));
      parsed.edits.forEach((edit: SoundEdit, i: number) => {
        const w = want[i];
        const label = `case ${c.id} ${edit.sound}`;
        expect(edit.isNew, label).toBe(!!w.new);
        // The names the answer used are on the closed lists the prompt carries
        const likes = w.like === undefined ? [null] : ([] as string[]).concat(w.like);
        expect(likes, label).toContain(edit.like);
        if (edit.like) expect(prompt, label).toContain(`- ${edit.like} (`);
        expect(Object.keys(edit.moves).sort(), label).toEqual(Object.keys(w.moves ?? {}).sort());
        for (const [move, sign] of Object.entries(w.moves ?? {})) {
          expect(Math.sign(edit.moves[move]), `${label} ${move}`).toBe(sign === '+' ? 1 : -1);
          expect(prompt, label).toContain(`- ${move}: `);
        }
        expect(edit.pad, label).toBe(w.pad === undefined ? null : w.pad - 1);

        const before = edit.isNew ? undefined : p.sounds[edit.sound];
        const out = resolveEdit(edit, p.sounds);
        if (!out.ok) throw new Error(`${label}: ${out.message}`);
        const after = out.recipe;
        expect(after.like, `${label}: like is an instruction, never kept`).toBeUndefined();
        const drum = before?.wave === 'kit' ? before.kit : undefined;
        if (w.note === 'same') expect(Math.abs(hz(after) - hz(before, drum)) / hz(before, drum), label).toBeLessThan(0.03);
        else if (w.note === 'lower') expect(hz(after, drum), label).toBeLessThan(hz(before, drum));
        else if (w.note === 'higher') expect(hz(after, drum), label).toBeGreaterThan(hz(before, drum));
        else if (w.note) expect(after.note, label).toBe(w.note);
        if (w.hold !== undefined) expect(after.hold === true, label).toBe(w.hold);
        if (w.filter) expect(after.filter ?? 'low', label).toBe(w.filter);
        if (w.wave) expect(after.wave, label).toBe(w.wave);
        if (w.volume === 'lower') expect(after.volume, label).toBeLessThan(before!.volume);
        if (w.rise) expect(after.drop?.octaves ?? 0, label).toBeLessThan(0);

        // Moves change the resolved sound the way their sign says: compare with the same change with no moves (the
        // preset, or the sound as it is now with its defaults filled in).
        const base = resolveEdit({ ...edit, moves: {} }, p.sounds);
        if (!base.ok) throw new Error(label);
        for (const [move, sign] of Object.entries(w.moves ?? {})) checkMoveEffect(move, sign, base.recipe, after, `${label} ${move}`);
      });
    });
  }
});

describe('the sound book the prompt carries', () => {
  it('names only presets and moves that exist, with every word-table row read', () => {
    const presets = SOUND_BOOK.presets.map((p) => p.name);
    expect(presets).toEqual(PRESETS.names);
    expect(SOUND_BOOK.moves.map((m) => m.name)).toEqual(['bright', 'punch', 'length', 'space', 'fat']);
    expect(SOUND_BOOK.words.length).toBeGreaterThanOrEqual(45);
    for (const row of SOUND_BOOK.words) {
      for (const t of row.write) {
        const like = t.match(/^like (\S+)$/);
        if (like) expect(presets).toContain(like[1]);
      }
    }
  });

  it('every preset is used somewhere in the word table, so the AI can find it from a student word', () => {
    const named = new Set(SOUND_BOOK.words.flatMap((w) => w.write).map((t) => t.match(/^like (\S+)$/)?.[1]).filter(Boolean));
    for (const p of SOUND_BOOK.presets) expect(named, p.name).toContain(p.name);
  });

  it('every preset resolves into a sound', () => {
    for (const name of PRESETS.names) {
      const out = resolveEdit({ sound: 'x', isNew: true, like: name, kit: null, note: null, moves: {}, set: {}, pad: null, recipe: null }, {});
      expect(out.ok, name).toBe(true);
    }
  });
});
