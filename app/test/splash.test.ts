import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { teamCard } from '../src/ui/oledRender';
import cards from './fixtures/team-card.json';
import { cardFrame, framePath, parseSplash, splashFrameAt, SPLASH_TOTAL_MS } from '../src/ui/splash';

const file = new Uint8Array(readFileSync(new URL('../../firmware/CIRCUITPY/splash.bin', import.meta.url)));
const pixel = (frame: Uint8Array, x: number, y: number) =>
  (frame[y * 16 + (x >> 3)] >> (7 - (x & 7))) & 1;

describe('boot animation file', () => {
  const splash = parseSplash(file)!;

  it('parses the file the box plays', () => {
    expect(splash.count).toBe(30);
    expect(splash.msPerFrame).toBe(50);
    expect(splash.frames).toHaveLength(30);
  });

  it('draws the team card pixel for pixel like the box (softscreen.py and bootanim.card_layout)', () => {
    for (const c of cards) {
      const card = teamCard(c.text, c.logo)!;
      expect(card.map((row) => Array.from(row).join('')), c.text).toEqual(c.rows);
    }
  });

  it('shows the card over the last frame, and nothing for a team with no name', () => {
    const frame = cardFrame(splash, 'BOOMBOX', null)!;
    const last = splash.frames[29];
    expect(framePath(frame)).not.toBe(framePath(last));
    expect(frame.slice(51 * 16)).toEqual(last.slice(51 * 16));             // the rule and the tagline stay
    for (const [text, logo] of [['313 READY', null], ['', null], ['313 READY', Array(32).fill(0)]] as const) expect(cardFrame(splash, text, logo)).toBeNull();
    expect(cardFrame(splash, '', [1])).not.toBeNull();
  });

  it('rejects bytes that are not a splash file', () => {
    expect(parseSplash(new Uint8Array([1, 2, 3]))).toBeNull();
    expect(parseSplash(file.subarray(0, 100))).toBeNull();
  });

  it('picks frames by the clock and holds the last one', () => {
    expect(splashFrameAt(splash, -5)).toBe(0);
    expect(splashFrameAt(splash, 520)).toBe(10);
    expect(splashFrameAt(splash, SPLASH_TOTAL_MS)).toBe(29);
  });

  it('draws the white flash at 800 ms as a mostly lit frame, and the first frame as mostly dark', () => {
    const lit = (path: string) => [...path.matchAll(/h(\d+)v1/g)].reduce((n, m) => n + Number(m[1]), 0);
    expect(lit(framePath(splash.frames[16]))).toBeGreaterThan(128 * 64 * 0.6);
    expect(lit(framePath(splash.frames[0]))).toBeLessThan(128 * 64 * 0.3);
  });

  it('shows the short box around the settled 313 and cuts it out of the white flash', () => {
    const white = splash.frames[16];
    const settled = splash.frames[29];
    expect(pixel(white, 4, 20)).toBe(0);
    expect(pixel(white, 12, 20)).toBe(1);
    expect(pixel(settled, 4, 20)).toBe(1);
    expect(pixel(settled, 12, 20)).toBe(0);
    expect(pixel(settled, 44, 12)).toBe(1);
    expect(pixel(settled, 43, 12)).toBe(0);
  });

  it('puts the leftmost pixel in the top bit', () => {
    const frame = new Uint8Array(1024);
    frame[0] = 0b10100000;
    expect(framePath(frame)).toBe('M0 0h1v1h-1zM2 0h1v1h-1z');
  });
});
