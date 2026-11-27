import { describe, expect, it } from 'vitest';
import { PRESETS } from '../src/project/soundRecipe';
import type { SoundRecipe } from '../src/project/types';
import { changeWords, fromPreset, presetGroups, readAnswer, stepNote, switchedSound, withNote, withPitch } from '../src/ui/Sounds';

const lead: SoundRecipe = { wave: 'square', pitch: 440, note: 'A4', decay_ms: 300, volume: 0.6, like: 'square_lead' };

describe('the Sounds page: notes', () => {
  it('steps a note by half steps and octaves, and names a pitch that had no note first', () => {
    expect(stepNote(lead, 1)).toEqual({ pitch: 466.16, note: 'A#4' });
    expect(stepNote(lead, -12)).toEqual({ pitch: 220, note: 'A3' });
    expect(stepNote({ pitch: 131 }, 0)).toEqual({ pitch: 130.81, note: 'C3' });
    expect(stepNote({ pitch: 25 }, -12)).toBeNull();                   // under what the box plays
  });

  it('takes a typed note name, and says what to write when it is not one', () => {
    expect(withNote(lead, 'bb2')).toEqual({ sound: { ...lead, pitch: 116.54, note: 'Bb2' } });
    expect(withNote(lead, 'H2')).toEqual({ problem: expect.stringContaining('C4 is middle C') });
    expect(withNote(lead, 'C-1')).toEqual({ problem: expect.stringContaining('too low or too high') });
  });

  it('a pitch in Hz replaces the note', () => {
    expect(withPitch(lead, 300)).toEqual({ wave: 'square', pitch: 300, decay_ms: 300, volume: 0.6, like: 'square_lead' });
  });
});

describe('the Sounds page: presets', () => {
  it('groups presets by family, in the file order, with every preset once', () => {
    const groups = presetGroups();
    expect(groups.flatMap((g) => g.presets.map((p) => p.name))).toEqual(expect.arrayContaining(PRESETS.names));
    expect(groups.reduce((n, g) => n + g.presets.length, 0)).toBe(PRESETS.names.length);
    expect(new Set(groups.map((g) => g.family)).size).toBe(groups.length);
    expect(groups[0].family).toBe(PRESETS.list[0].family);
  });

  it('remakes a sound from a preset and keeps its note', () => {
    const made = fromPreset(lead, 'pluck');
    expect(made).toMatchObject({ wave: 'saw', like: 'pluck', note: 'A4', pitch: 440, tone_hz: 1800 });
    const noNote = fromPreset({ wave: 'sine', pitch: 98, decay_ms: 200, volume: 0.8 }, 'bell');
    expect(noNote).toMatchObject({ pitch: 98, like: 'bell' });
    expect(noNote?.note).toBeUndefined();
    expect(fromPreset(lead, 'nope')).toBeNull();
  });

  it('a wave change drops the preset name, so the box does not fill fields back in from it', () => {
    expect(switchedSound(lead, 'saw', null).like).toBeUndefined();
  });
});

describe('the Sounds page: a pasted answer', () => {
  const sounds: Record<string, SoundRecipe> = {
    bass: { wave: 'saw', pitch: 55, note: 'A1', decay_ms: 400, tone_hz: 900, volume: 0.6 },
    lead: lead,
  };

  it('works every change out into a sound, and says what it changes', () => {
    const r = readAnswer('Brighter bass, and a new pad.\n```json\n[{"sound": "bass", "moves": {"bright": 1}}, '
      + '{"sound": "dreamy", "like": "soft_pad", "note": "C3", "pad": 9}]\n```', sounds);
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(r.changes.map((c) => [c.edit.sound, c.edit.isNew, c.edit.pad])).toEqual([['bass', false, null], ['dreamy', true, 8]]);
    expect(r.changes[0].recipe).toMatchObject({ tone_hz: 1273, note: 'A1' });
    expect(r.changes[1].recipe).toMatchObject({ wave: 'triangle', hold: true, note: 'C3', pitch: 130.81 });
    expect(changeWords(r.changes[0].edit)).toBe('Change bass (bright +1)');
    expect(changeWords(r.changes[1].edit)).toBe('New sound dreamy from soft pad on C3 on pad 9');
  });

  it('refuses an answer it cannot read, in words', () => {
    const r = readAnswer('make it nice', sounds);
    expect(r.ok).toBe(false);
  });
});
