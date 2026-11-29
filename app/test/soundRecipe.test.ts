import { describe, expect, it } from 'vitest';
import {
  applyMoves, closestName, MOVES, noteHz, noteLabel, noteMidi, noteOf, parseRecipe, pitchOfRecipe, PRESETS, presetProblem, rd, readMoves,
  readPresets, resolveSound,
} from '../src/project/soundRecipe';
import type { SoundRecipe } from '../src/project/types';
import { differences } from './soundParity';

// The cases the box's own tests run too (lib/box/notes.py apply_moves). A glob, so this file still runs before the
// fixture exists; the test below fails if it is missing.
const FIXTURE = import.meta.glob<unknown>('../../firmware/tests/fixtures/sound_moves.json', { eager: true, import: 'default' });
const CASES = (Object.values(FIXTURE)[0] ?? []) as Record<string, unknown>[];

const NOTE_FIXTURE = import.meta.glob<unknown>('../../firmware/tests/fixtures/note_names.json', { eager: true, import: 'default' });
const NOTE_CASES = (Object.values(NOTE_FIXTURE)[0] ?? []) as { name: string; midi: number | null; hz: number | null }[];

describe('note names', () => {
  it('reads every name the box tests read, the same way (firmware/tests/fixtures/note_names.json)', () => {
    expect(NOTE_CASES.length).toBeGreaterThan(10);
    for (const c of NOTE_CASES) {
      expect(noteMidi(c.name), c.name).toBe(c.midi);
      expect(noteHz(c.name), c.name).toBe(c.hz);
    }
    expect(noteLabel(' b\u266d2 ')).toBe('Bb2');
  });

  it('reads names with sharps and flats, A4 = 440 and C4 is middle C, to 2 places like the box', () => {
    expect(noteHz('A4')).toBe(440);
    expect(noteHz('C4')).toBe(261.63);
    expect(noteHz('A1')).toBe(55);
    expect(noteHz('F#2')).toBe(92.5);
    expect(noteHz('Gb2')).toBe(92.5);
    expect(noteHz('Bb4')).toBe(466.16);
    expect(noteHz('c3')).toBe(130.81);
    expect(noteMidi('C4')).toBe(60);
  });

  it('refuses what is not a note, and notes the box cannot play', () => {
    for (const bad of ['H2', 'C', '60', 'C#', 'middle C', '', 'Cb#3']) expect(noteHz(bad)).toBeNull();
    expect(noteHz(60)).toBeNull();                       // a number is always Hz, never a MIDI note
    expect(noteHz('C-1')).toBeNull();                    // 8 Hz: under what the box plays
    expect(noteHz('B9')).toBeNull();                     // over 12 kHz
  });

  it('names the nearest note to a pitch, and a note wins over pitch', () => {
    expect(noteOf(220)).toBe('A3');
    expect(noteOf(65.41)).toBe('C2');
    expect(noteOf(93)).toBe('F#2');
    expect(pitchOfRecipe({ pitch: 100, note: 'A2' })).toBe(110);
    expect(pitchOfRecipe({ pitch: 100, note: 'nope' })).toBe(100);
    expect(pitchOfRecipe({ pitch: 100 })).toBe(100);
  });

  it('rounds half up, as the box does', () => {
    expect(rd(0.125, 2)).toBe(0.13);
    expect(rd(2.5, 0)).toBe(3);
    expect(rd(-2.5, 0)).toBe(-2);
  });
});

describe('presets (docs/presets.json)', () => {
  it('has the presets the box has, each with a family, tags and a one-line description', () => {
    for (const n of ['sub_bass', 'boom_bass', 'pluck_bass', 'acid_bass', 'reese_bass', 'chip_lead', 'saw_lead', 'square_lead',
      'soft_pad', 'string_pad', 'organ', 'ep_keys', 'bell', 'pluck', 'stab', 'chord_stab', 'riser', 'zap', 'laser']) {
      expect(PRESETS.names).toContain(n);
    }
    for (const p of PRESETS.list) {
      expect(p.family).toMatch(/^[a-z]+$/);
      expect(p.about.length).toBeGreaterThan(5);
      expect(p.about).not.toMatch(/[\u2013\u2014]/);
    }
    expect(PRESETS.moves.map((m) => m.name)).toEqual([...MOVES]);
  });

  it('every preset resolves with no word of complaint', () => {
    for (const name of PRESETS.names) {
      const r = resolveSound({ like: name });
      expect(r.ok, name).toBe(true);
      if (r.ok) {
        expect(r.notes, name).toEqual([]);
        expect(r.recipe.like).toBe(name);
        expect(r.recipe.note).toBe(PRESETS.byName[name].recipe.note);
      }
    }
  });

  it('a wrong name gets the closest one', () => {
    expect(presetProblem('acid_bas')).toContain('Did you mean "acid_bass"');
    expect(presetProblem('Sub Bass')).toContain('"sub_bass"');
    expect(closestName('square lead', PRESETS.names)).toBe('square_lead');
    expect(presetProblem('pluck')).toBeNull();
  });

  it('leaves out what is malformed', () => {
    const p = readPresets({ presets: [{ name: 'ok', family: 'bass', sound: { wave: 'sine' } }, { name: 'Bad Name', sound: { wave: 'sine' } },
      { name: 'nowave', sound: {} }, { name: 'ok', sound: { wave: 'saw' } }, null] });
    expect(p.names).toEqual(['ok']);
    expect(readPresets(null).names).toEqual([]);
  });
});

describe('like: a preset as the base', () => {
  it('fills the preset, then the given fields win, and a note becomes its Hz', () => {
    const r = resolveSound({ like: 'acid_bass', note: 'A1', tone_hz: 800 });
    expect(r.ok && r.recipe).toMatchObject({ wave: 'saw', note: 'A1', pitch: 55, tone_hz: 800, resonance: 2, like: 'acid_bass' });
  });

  it('a pitch given in Hz drops the preset note', () => {
    const r = resolveSound({ like: 'pluck', pitch: 98 });
    expect(r.ok && [r.recipe.pitch, r.recipe.note]).toEqual([98, undefined]);
  });

  it('a pitch may be a note name too', () => {
    const r = resolveSound({ wave: 'sine', note: 'E3' });
    expect(r.ok && r.recipe.pitch).toBe(164.81);
  });

  it('keeps the new fields in range: rise, filter, hold, release, layer semis, synth resonance', () => {
    const r = resolveSound({ wave: 'saw', pitch: 220, drop: { octaves: -9, ms: 500 }, filter: 'high', hold: true, release_ms: 99999,
      resonance: 6, layer: { wave: 'sine', semis: 40, decay_ms: 100, volume: 0.3 } });
    expect(r.ok && r.recipe).toMatchObject({ drop: { octaves: -4, ms: 500 }, filter: 'high', hold: true, release_ms: 3000, resonance: 2 });
    expect(r.ok && r.recipe.layer?.semis).toBe(24);
    const noise = resolveSound({ wave: 'noise', pitch: 3000, resonance: 6 });
    expect(noise.ok && noise.recipe.resonance).toBe(6);            // noise keeps its own band rule
  });

  it('refuses a preset there is not', () => {
    const r = resolveSound({ like: 'piano' });
    expect(r.ok).toBe(false);
  });
});

describe('moves', () => {
  it('runs every case the box runs (firmware/tests/fixtures/sound_moves.json)', () => {
    expect(CASES.length).toBeGreaterThan(0);
    for (const c of CASES) {
      const before = c.before as SoundRecipe;
      const after = c.after as Record<string, unknown>;
      const moved = applyMoves(structuredClone(before), readMoves(c.moves).moves);
      expect(differences(moved, after), JSON.stringify(c)).toEqual([]);
      if (before.wave === 'kit') continue;                   // a fixture drum names no kit voice: moves only
      const resolved = resolveSound({ ...(structuredClone(before) as unknown as Record<string, unknown>), moves: c.moves });
      expect(resolved.ok).toBe(true);
      if (resolved.ok) expect(differences(resolved.recipe, after), JSON.stringify(c)).toEqual([]);
    }
  });

  const saw: SoundRecipe = { wave: 'saw', pitch: 110, attack_ms: 4, decay_ms: 300, tone_hz: 0, volume: 0.8, drop: { octaves: 1, ms: 50 } };

  it('work on the sound as it is now, and 0 changes nothing', () => {
    expect(applyMoves(saw, {})).toEqual(saw);
    expect(applyMoves(saw, { bright: 1 }).tone_hz).toBe(0);      // already fully open
    expect(applyMoves(saw, { bright: -1 }).tone_hz).toBe(6859);  // darker starts from 9700
    expect(applyMoves({ ...saw, tone_hz: 1000 }, { bright: -2 }).tone_hz).toBe(500);
    const punchy = applyMoves(saw, { punch: 2 });
    expect([punchy.attack_ms, punchy.decay_ms, punchy.drop?.octaves]).toEqual([1, 243, 1.5]);
    const soft = applyMoves(saw, { punch: -1 });
    expect([soft.attack_ms, soft.decay_ms, soft.drop?.octaves]).toEqual([12, 333.3, 1]);
    const long = applyMoves(saw, { length: 1 });
    expect([long.decay_ms, long.release_ms]).toEqual([480, 240]);
    expect(applyMoves({ ...saw, fx: 0.9 }, { space: 2 }).fx).toBe(1);
    expect(applyMoves(saw, { space: -1 }).fx).toBe(0);
  });

  it('fat adds a layer an octave down, makes it louder, or takes it away', () => {
    const fat = applyMoves(saw, { fat: 1 });
    expect(fat.layer).toEqual({ wave: 'saw', pitch: 55, semis: -12, decay_ms: 300, volume: 0.35 });
    expect(applyMoves(fat, { fat: 1 }).layer?.volume).toBe(0.7);
    expect(applyMoves(fat, { fat: -1 }).layer).toBeNull();
    expect(applyMoves({ wave: 'noise', pitch: 400, decay_ms: 100, volume: 1 }, { fat: 1 }).layer?.wave).toBe('sine');
    const kick: SoundRecipe = { wave: 'kit', kit: 'kick', pitch: 50, decay_ms: 500, volume: 0.8 };
    expect(applyMoves(kick, { fat: 2 }).layer).toBeUndefined();
  });

  it('reads moves as whole steps from -3 to 3, and says what it skipped', () => {
    expect(readMoves({ bright: 2.5, length: -1.5, punch: 9, space: 0 }).moves).toEqual({ bright: 3, length: -2, punch: 3 });
    const typo = readMoves({ brigth: 1 });
    expect(typo.moves).toEqual({});
    expect(typo.notes[0]).toContain('Did you mean bright');
    expect(readMoves({ lower: 1 }).notes[0]).toContain("Use octave (-1 is lower)");
    expect(readMoves({ bright: 'lots' }).notes[0]).toContain('whole number');
  });
});

describe('reading an answer from the team AI chat', () => {
  const sounds: Record<string, SoundRecipe> = {
    bass: { wave: 'saw', pitch: 55, note: 'A1', decay_ms: 400, tone_hz: 900, volume: 0.6 },
    kick: { wave: 'kit', kit: 'kick', pitch: 50, decay_ms: 500, tone_hz: 0, volume: 0.8 },
  };

  it('a preset with a note and moves makes a new sound', () => {
    const r = parseRecipe('Here it is.\n```json\n{"like": "pluck", "note": "E3", "moves": {"space": 1}}\n```', undefined, sounds, 'bass');
    expect(r.ok && r.edit).toBeNull();
    expect(r.ok && r.recipe).toMatchObject({ wave: 'saw', note: 'E3', pitch: 164.81, fx: 0.45 });
  });

  it('moves alone change the sound the team is looking at, from how it is now', () => {
    const r = parseRecipe('{"moves": {"bright": 2}}', undefined, sounds, 'bass');
    expect(r.ok && r.edit).toBe('bass');
    expect(r.ok && r.recipe).toMatchObject({ tone_hz: 1800, note: 'A1', decay_ms: 400 });
  });

  it('"edit" names the sound to change, and a wrong name lists the sounds', () => {
    const r = parseRecipe('{"edit": "bass", "note": "C2"}', undefined, sounds, 'kick');
    expect(r.ok && [r.edit, r.recipe.pitch, r.recipe.tone_hz]).toEqual(['bass', 65.41, 900]);
    const bad = parseRecipe('{"edit": "lead", "moves": {"bright": 1}}', undefined, sounds, 'kick');
    expect(!bad.ok && bad.message).toContain('Your sounds: bass, kick');
  });

  it('a new preset on a sound keeps its note unless the answer gives one', () => {
    const r = parseRecipe('{"edit": "bass", "like": "reese_bass"}', undefined, sounds);
    expect(r.ok && [r.recipe.note, r.recipe.hold]).toEqual(['A1', true]);
  });

  it('a kit drum takes moves too, but not a layer', () => {
    const r = parseRecipe('{"edit": "kick", "moves": {"length": -1, "fat": 2}}', undefined, sounds);
    expect(r.ok && [r.recipe.wave, r.recipe.decay_ms, r.recipe.layer]).toEqual(['kit', 312.5, undefined]);
  });

  it('says what it could not use, and refuses an answer with nothing to start from', () => {
    const r = parseRecipe('{"like": "bell", "moves": {"shiny": 1}}', undefined, sounds);
    expect(r.ok && r.notes[0]).toContain('no move called shiny');
    expect(parseRecipe('{"moves": {"bright": 1}}').ok).toBe(false);
    const wrong = parseRecipe('{"like": "pianoo"}');
    expect(!wrong.ok && wrong.message).toContain('There is no preset called "pianoo"');
    const badNote = parseRecipe('{"like": "pluck", "note": "H2"}');
    expect(badNote.ok && badNote.notes[0]).toContain('not a note name');
  });
});
