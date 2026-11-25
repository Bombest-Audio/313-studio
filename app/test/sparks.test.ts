import { describe, expect, it } from 'vitest';
import { BOXES } from '../src/project/boxes';
import { startingProject } from '../src/project/starter';
import { PART_WORDS, SPARKS, sparksFor } from '../src/ideas/sparks';

const sentences = (t: string) => t.split(/(?<=[.!?])\s+/).filter(Boolean);
const words = (t: string) => t.split(/\s+/).filter(Boolean).length;

describe('idea sparks', () => {
  it('has the twelve sparks from the design, each named once', () => {
    expect(SPARKS).toHaveLength(12);
    expect(new Set(SPARKS.map((s) => s.name)).size).toBe(12);
    expect(SPARKS[0].name).toBe('Drum box for a crew');
    expect(SPARKS[11].name).toBe('Beat battle');
  });

  it('every ask is short: up to 3 sentences, each under 25 words', () => {
    for (const s of SPARKS) {
      expect(s.ask.length).toBeLessThanOrEqual(1000);
      expect(sentences(s.ask).length).toBeLessThanOrEqual(3);
      for (const line of [...sentences(s.ask), ...sentences(s.who), ...sentences(s.first ?? '')]) expect(words(line)).toBeLessThan(25);
    }
  });

  it('follows the writing rules: no dashes, no company or product names', () => {
    const text = JSON.stringify(SPARKS);
    expect(text).not.toMatch(/[–—]/);
    expect(text).not.toMatch(/Bombest|Raspberry|Adafruit|Waveshare|Anthropic|Google|OpenAI|Gemini|Claude|ChatGPT/i);
  });

  it('says what to change first when a new box already uses that part', () => {
    const byName = (n: string) => SPARKS.find((s) => s.name.startsWith(n))!;
    expect(byName('Air instrument').first).toMatch(/hand sensor/);
    expect(byName('Beat battle').first).toMatch(/second pattern/);
    expect(byName('Looper').first).toMatch(/Sounds page/);
  });

  it('a box with no sensors gets only sparks it can do, and an older box gets them all', () => {
    expect(sparksFor(null)).toEqual(SPARKS);
    expect(sparksFor(['hand']).map((s) => s.name)).toContain('Air instrument');
    const shown = sparksFor([]);
    expect(shown).toHaveLength(11);
    expect(JSON.stringify(shown)).not.toMatch(/tilt|shake|swipe|sensor|\bhand\b|batter/i);
  });

  it('the DJ effects and hype box sparks need no sensor', () => {
    for (const name of ['DJ effects box', 'Hype box']) {
      const spark = SPARKS.find((s) => s.name === name)!;
      expect(spark.parts).not.toContain('motion');
      expect(spark.parts).not.toContain('hand');
      expect(spark.ask).not.toMatch(/tilt|shake|hand/i);
    }
    expect(SPARKS.find((s) => s.name === 'DJ effects box')!.ask).toContain('box.effects');
  });

  it('names no sound that only one box has, and knobs by number', () => {
    const names = BOXES.flatMap(({ id }) => Object.keys(startingProject(id)!.sounds));
    for (const s of SPARKS) {
      for (const name of names) expect(s.ask, name).not.toMatch(new RegExp(`\\b${name}( sound| pitch)`, 'i'));
      expect(s.ask).not.toMatch(/(tone|decay|fx) knob/i);
    }
  });

  it('recorded sounds play at the pitch they were recorded, so no recording spark asks to change pitch', () => {
    for (const s of SPARKS.filter((x) => x.parts.includes('mic'))) expect(s.ask).not.toMatch(/pitch|higher|lower/i);
  });

  it('names every part in plain words', () => {
    for (const s of SPARKS) for (const p of s.parts) expect(PART_WORDS[p]).toBeTruthy();
  });
});
