// "Add a sound file" on the Sounds page: every channel counts, and the file name becomes a sound name the box takes.
import { describe, expect, it } from 'vitest';
import { FILE_HINT, mixToMono, NOT_A_SOUND, SILENT_FILE, soundNameFromFile } from '../src/ui/Recorder';
import { freshName } from '../src/project/soundRecipe';
import { MAX_SECONDS } from '../src/audio/wav';

describe('mixToMono', () => {
  it('averages every channel, so a sound only on the right still comes through', () => {
    const left = new Float32Array([0, 0, 0.5]);
    const right = new Float32Array([1, -1, 0.5]);
    expect(Array.from(mixToMono([left, right]))).toEqual([0.5, -0.5, 0.5]);
  });
  it('keeps a mono file as it is and gives nothing for no channels', () => {
    const one = new Float32Array([0.25, -0.25]);
    expect(mixToMono([one])).toBe(one);
    expect(mixToMono([])).toHaveLength(0);
  });
});

describe('soundNameFromFile', () => {
  it('makes a name the box takes: lowercase letters, numbers and _, starting with a letter', () => {
    expect(soundNameFromFile('My Kick (FINAL).wav')).toBe('my_kick_final');
    expect(soundNameFromFile('808-cowbell.MP3')).toBe('cowbell');
    expect(soundNameFromFile('vox.take2.m4a')).toBe('vox_take2');
    for (const file of ['My Kick (FINAL).wav', '808-cowbell.MP3', 'a'.repeat(60) + '.wav']) {
      expect(soundNameFromFile(file)).toMatch(/^[a-z][a-z0-9_]*$/);
    }
  });
  it('falls back to my_sound, and stays 24 characters at most once made unique', () => {
    expect(soundNameFromFile('1234.wav')).toBe('my_sound');
    expect(soundNameFromFile('.wav')).toBe('my_sound');
    const long = soundNameFromFile('a really long sound file name for the box.wav');
    expect(long.length).toBeLessThanOrEqual(21);
    const taken = [long, ...Array.from({ length: 98 }, (_, i) => `${long}_${i + 2}`)].slice(0, 98);
    expect(freshName(taken, long).length).toBeLessThanOrEqual(24);
  });
});

describe('the words', () => {
  it('says the real length kept, in plain sentences', () => {
    expect(FILE_HINT).toContain(`${MAX_SECONDS} seconds`);
    for (const text of [FILE_HINT, NOT_A_SOUND, SILENT_FILE]) {
      expect(text).not.toMatch(/[–—]/);
      for (const sentence of text.split(/(?<=\.)\s+/)) expect(sentence.split(/\s+/).length).toBeLessThan(25);
    }
  });
});
