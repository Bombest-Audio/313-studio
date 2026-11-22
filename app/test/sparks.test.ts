import { describe, expect, it } from 'vitest';
import { PART_WORDS, SPARKS } from '../src/ideas/sparks';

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
    expect(byName('DJ effects').first).toMatch(/Shake to "none" in Controls, then Moves/);
    expect(byName('Hype box').first).toMatch(/Shake to "none" in Controls, then Moves/);
    expect(byName('Beat battle').first).toMatch(/second pattern/);
    expect(byName('Looper').first).toMatch(/Sounds page/);
  });

  it('recorded sounds play at the pitch they were recorded, so no recording spark asks to change pitch', () => {
    for (const s of SPARKS.filter((x) => x.parts.includes('mic'))) expect(s.ask).not.toMatch(/pitch|higher|lower/i);
  });

  it('names every part in plain words', () => {
    for (const s of SPARKS) for (const p of s.parts) expect(PART_WORDS[p]).toBeTruthy();
  });
});
