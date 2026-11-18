import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { framePath, parseSplash, splashFrameAt, SPLASH_TOTAL_MS } from '../src/ui/splash';

const file = new Uint8Array(readFileSync(new URL('../../firmware/CIRCUITPY/splash.bin', import.meta.url)));

describe('boot animation file', () => {
  const splash = parseSplash(file)!;

  it('parses the file the box plays', () => {
    expect(splash.count).toBe(30);
    expect(splash.msPerFrame).toBe(50);
    expect(splash.frames).toHaveLength(30);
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

  it('puts the leftmost pixel in the top bit', () => {
    const frame = new Uint8Array(1024);
    frame[0] = 0b10100000;
    expect(framePath(frame)).toBe('M0 0h1v1h-1zM2 0h1v1h-1z');
  });
});
