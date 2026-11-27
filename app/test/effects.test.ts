import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import {
  dirtCurve, dirtSettings, dirtWord, driveWord, echoCurve, echoFeedback, echoGains, EchoLine, echoSamples, lofiWord, MAX_NOTES,
  LOUD_RANGE, loudCurve, loudGain, loudPreGainDb, MAX_GAIN, MIX_HEADROOM, mixDown, NOTE_PEAK, softClip, SYNTH_RANGE,
} from '../src/audio/effects';

// Where a list of numbers below has no working, it was printed by a small C program holding the lines of Distortion.c,
// Echo.c and synthio/__init__.c (CircuitPython 10.3.2) that do the sums, in 32-bit floats as on the board.
const WORDS = [0, 1000, -1000, 8000, 16000, -16000, 30000, -32768];

describe('the mix-down', () => {
  it('leaves sums up to 28000 alone and squeezes the rest, as synthio does', () => {
    expect([27999, 28001, 60000, 100000, -60000, -100000].map((s) => mixDown(s, MAX_NOTES))).toEqual(
      [27999, 28000, 28172, 28387, -28173, -28388]);
    expect([27999, 28001, 60000, -60000].map((s) => mixDown(s, 2))).toEqual([27999, 28000, 31491, -31492]);
  });
  it('puts one full-volume note at just under half of full scale', () => {
    expect(NOTE_PEAK * 32768).toBe(16000);
  });
});

describe('drive and lo-fi', () => {
  it('uses the numbers in mapping.py', () => {
    const py = readFileSync(new URL('../../firmware/CIRCUITPY/lib/box/mapping.py', import.meta.url), 'utf8');
    expect(py).toMatch(/^DRIVE_MAX = 0\.95$/m);
    expect(py).toMatch(/^CRUSH_MAX_BITS = 12$/m);
    expect(py).toMatch(/^FX_OFF = 0\.01$/m);
  });
  it('turns the two settings into stages like dirt_settings', () => {
    expect(dirtSettings({ drive: 0, crush: 0 })).toEqual({ drive: 0, lofi: 0 });
    expect(dirtSettings({ drive: 0.01, crush: 0.01 })).toEqual({ drive: 0, lofi: 0 });        // off, as mix 0 is
    const half = dirtSettings({ drive: 0.5, crush: 0.25 });
    expect(half.drive).toBeCloseTo(0.475, 9);
    expect(half.lofi).toBeCloseTo(0.2142857, 6);
    const most = dirtSettings({ drive: 2, crush: 1 });
    expect(most.drive).toBeCloseTo(0.95, 9);
    expect(most.lofi).toBeCloseTo(0.8571429, 6);
    expect(dirtSettings({ drive: 1, crush: -1 }).lofi).toBe(0);
  });
  it.each([
    [0.5, [0, 2662, -2662, 15587, 23864, -23864, 31725, -32767]],
    [0.8, [0, 6143, -6143, 23037, 28668, -28668, 32359, -32767]],
    [1, [0, 18041, -18041, 30352, 31907, -31907, 32689, -32767]],
  ])('bends the wave like WAVESHAPE at drive %s', (drive, want) => {
    const stage = dirtSettings({ drive, crush: 0 }).drive;
    WORDS.forEach((word, i) => expect(Math.abs(driveWord(word, stage) - want[i])).toBeLessThanOrEqual(1));   // 64-bit sums here
  });
  it.each([
    [0.25, [0, 1000, -1000, 8000, 16000, -16000, 30000, -32767], -8],
    [0.6, [0, 896, -1024, 7936, 16000, -16000, 29952, -32767], -128],
    [1, [0, 0, -4096, 4096, 12288, -16384, 28672, -32767], -4096],
  ])('drops the low bits like LOFI at lo-fi %s', (crush, want, minusOne) => {
    const stage = dirtSettings({ drive: 0, crush }).lofi;
    expect(WORDS.map((word) => lofiWord(word, stage) + 0)).toEqual(want);
    expect(lofiWord(1, stage)).toBe(0);
    expect(lofiWord(-1, stage)).toBe(minusOne);
  });
  it('drives first and crushes second', () => {
    const stages = dirtSettings({ drive: 0.5, crush: 1 });
    expect(dirtWord(1000, stages)).toBe(0);                  // 2662 loses its low 12 bits
    expect(dirtWord(8000, stages)).toBe(12288);              // 15587 keeps 3 x 4096. Crushed first it would be 4096, driven to 10247
  });
  it('makes a curve that holds the same sums', () => {
    const curve = dirtCurve({ drive: 0.5, crush: 0.25 });
    const stages = dirtSettings({ drive: 0.5, crush: 0.25 });
    const at = (word: number) => curve[(curve.length - 1) / 2 + word / (SYNTH_RANGE * 32768) * ((curve.length - 1) / 2)] * 32768;
    for (const word of [0, 8, -8, 8000, -16000, 60000]) expect(at(word)).toBe(dirtWord(mixDown(word, MAX_NOTES), stages));
    expect(dirtCurve({ drive: 0, crush: 0 })[(curve.length - 1) / 2]).toBe(0);
    expect(echoCurve()[2048]).toBe(0);
  });
});

describe('the echo', () => {
  it('turns the mix into the two gains of Echo.c', () => {
    expect(echoGains(0)).toEqual({ dry: 1, wet: 0, feed: 0 });
    expect(echoGains(0.005)).toEqual({ dry: 1, wet: 0, feed: 0 });       // the box passes the sound only
    expect(echoGains(0.006)).toEqual({ dry: 1, wet: 0.012, feed: 1 });
    expect(echoGains(0.25)).toEqual({ dry: 1, wet: 0.5, feed: 1 });
    expect(echoGains(0.5)).toEqual({ dry: 1, wet: 1, feed: 1 });
    expect(echoGains(0.8).dry).toBeCloseTo(0.4, 9);
    expect(echoGains(0.8).wet).toBe(1);
    expect(echoGains(1)).toEqual({ dry: 0, wet: 1, feed: 1 });
  });
  it('is at least 512 samples and at most half a second', () => {
    expect([0.25, 0.1, 0.02, 0, 0.5, 0.9].map(echoSamples)).toEqual([5512, 2205, 512, 512, 11025, 11025]);
  });
  it('never repeats louder than the project allows', () => {
    expect([0.4, 2, -1].map(echoFeedback)).toEqual([0.4, 0.95, 0]);
  });
  it.each([
    [0.25, [20000, -20000, -10000, -5000]],
    [0.5, [20000, -10000, -20000, -10000]],
    [0.8, [7999, 8000, -20000, -10000]],
    [1, [0, 20000, -20000, -10000]],
  ])('plays the repeats Echo.c plays at mix %s', (mix, want) => {
    const line = new EchoLine({ mix, seconds: 0.1, feedback: 0.5 });      // 2205 samples
    const out: number[] = [];
    for (let i = 0; i < 2205 * 4; i++) out.push(line.next(i === 0 ? 20000 : i === 2205 ? -30000 : 0));
    want.forEach((word, i) => expect(Math.abs(out[i * 2205] - word)).toBeLessThanOrEqual(1));
    expect(out.filter((w) => w !== 0).length).toBeLessThanOrEqual(4);
  });
  it('passes the sound only when the mix is off', () => {
    const line = new EchoLine({ mix: 0, seconds: 0.1, feedback: 0.5 });
    expect([1000, -5, 0].map((w) => line.next(w))).toEqual([1000, -5, 0]);
  });
});

describe('the loud stage', () => {
  it('reserves space for the synth, recorded clip, and effects send at full scale', () => {
    expect(3 * MIX_HEADROOM).toBe(1);
  });
  it('uses the same numbers as loudness.py', () => {
    const py = readFileSync(new URL('../../firmware/CIRCUITPY/lib/box/loudness.py', import.meta.url), 'utf8');
    expect(py).toMatch(new RegExp(`^MAX_GAIN = ${MAX_GAIN.toFixed(1).replace('.', '\\.')}\\b`, 'm'));
  });
  it('gives the same boost as pre_gain_db', () => {
    // Printed by loudness.pre_gain_db for 0, 0.1, 0.25, 0.5 and 1 (firmware/tests/test_loudness.py has the same list)
    const want = [-60.0, 1.5836, 9.5424, 15.5630, 21.5836];
    [0, 0.1, 0.25, 0.5, 1].forEach((v, i) => expect(loudPreGainDb(v)).toBeCloseTo(want[i], 3));
  });
  it('is linear in the knob, and silent at 0', () => {
    expect(loudGain(0)).toBe(0);
    expect(loudGain(1)).toBeCloseTo(MAX_GAIN, 6);
    expect(loudGain(0.5) / loudGain(1)).toBeCloseTo(0.5, 6);
    expect(loudGain(1 / MAX_GAIN)).toBeCloseTo(1, 6);           // a quarter turn is the old full volume
  });
  it('soft clips: odd, straight near 0, and never at full scale', () => {
    expect(softClip(0)).toBe(0);
    for (const x of [0.01, 0.5, 2, 8]) {
      expect(softClip(-x)).toBeCloseTo(-softClip(x), 12);
      expect(Math.abs(softClip(x))).toBeLessThan(1);
    }
    expect(softClip(0.01)).toBeCloseTo(0.00995, 5);
    const curve = loudCurve();
    expect(curve[(curve.length - 1) / 2]).toBe(0);
    expect(Math.max(...curve)).toBeLessThan(1);
    expect(curve.at(-1)).toBeCloseTo(softClip(LOUD_RANGE), 4);
  });
});
