import { describe, expect, it } from 'vitest';
import { DRY_SAMPLES } from '../src/audio/drySamples';
import { echoSamples } from '../src/audio/effects';
import { effectsAreOff, effectWords, PRINT_SECONDS, printPair, printThrough } from '../src/audio/print';
import { BOX_RATE, decodeWav, encodeWav } from '../src/audio/wav';
import { starter } from '../src/project/starter';
import type { Project } from '../src/project/types';
import { dryFor, printChoices } from '../src/ui/PrintPanel';

const fx = (over: Partial<Project['fx']> = {}): Project['fx'] => ({ echo: { mix: 0, time_ms: 100, feedback: 0.5 }, crush: 0, drive: 0, ...over });
const peak = (s: Float32Array) => s.reduce((most, v) => Math.max(most, Math.abs(v)), 0);
const energy = (s: Float32Array) => Math.sqrt(s.reduce((sum, v) => sum + v * v, 0) / s.length);
const tone = (seconds: number, level = 0.5) => Float32Array.from({ length: BOX_RATE * seconds }, (_, i) => Math.sin(i / 10) * level);

describe('the dry sounds', () => {
  it('are eight, each with its own name', () => {
    expect(DRY_SAMPLES).toHaveLength(8);
    expect(new Set(DRY_SAMPLES.map((s) => s.id)).size).toBe(8);
  });
  it.each(DRY_SAMPLES.map((s) => [s.id, s] as const))('%s is short, loud enough, and ends in silence', (_id, sample) => {
    const sound = sample.make();
    expect(sound.length).toBeLessThanOrEqual(BOX_RATE * 2);
    expect(sound.length).toBeGreaterThan(BOX_RATE);
    expect(sound.every(Number.isFinite)).toBe(true);
    expect(Math.abs(sound.reduce((sum, v) => sum + v, 0) / sound.length)).toBeLessThan(0.01);    // centred, so drive bends both sides
    expect(peak(sound)).toBeCloseTo(0.8, 2);
    expect(energy(sound)).toBeGreaterThan(0.03);
    expect(Math.abs(sound[sound.length - 1])).toBe(0);
    expect(sample.make()).toEqual(sound);                              // the same every time
  });
});

describe('a dry sound made of pieces', () => {
  /** The biggest jump from one sample to the next in the 2 ms around a time, next to the most in the 25 ms before it. */
  const jumps = (sound: Float32Array, time: number) => {
    const at = Math.round(time * BOX_RATE);
    const most = (from: number, to: number) => {
      let jump = 0;
      for (let i = from; i < to; i++) jump = Math.max(jump, Math.abs(sound[i] - sound[i - 1]));
      return jump;
    };
    return { end: most(at - 22, at + 22), before: most(at - 570, at - 22) };
  };
  const drums = DRY_SAMPLES.find((s) => s.id === 'drums')!.make();

  it.each([0.22, 1.18, 1.42])('has no click where a kick ends, at %s s, even with heavy drive', (time) => {
    for (const sound of [drums, printThrough(drums, fx({ drive: 0.8 }))]) {
      const { end, before } = jumps(sound, time);
      expect(end).toBeLessThanOrEqual(before * 1.5);
    }
  });
  it('has no click where a bell note ends on its own', () => {
    const { end, before } = jumps(DRY_SAMPLES.find((s) => s.id === 'bell')!.make(), 1.3);
    expect(end).toBeLessThanOrEqual(before);
  });
});

describe('printing', () => {
  it('knows when the effects do nothing', () => {
    expect(effectsAreOff(fx())).toBe(true);
    expect(effectsAreOff(fx({ echo: { mix: 0.005, time_ms: 100, feedback: 0.5 } }))).toBe(true);
    expect(effectsAreOff(fx({ drive: 0.3 }))).toBe(false);
    expect(effectsAreOff(fx({ crush: 0.3 }))).toBe(false);
    expect(effectsAreOff(fx({ echo: { mix: 0.3, time_ms: 100, feedback: 0.5 } }))).toBe(false);
    expect(effectWords(fx({ drive: 0.4, crush: 0.25 }))).toBe('Drive 40%, lo-fi 25%, echo 0%');
  });
  it('leaves the sound alone when they are off, but for the last moment', () => {
    const dry = tone(1);
    const out = printThrough(dry, fx());
    expect(out).toHaveLength(dry.length);
    for (let i = 0; i < BOX_RATE * 0.9; i += 97) expect(out[i]).toBeCloseTo(dry[i], 3);
  });
  it('makes a quiet sound louder with drive, and never past full scale', () => {
    const out = printThrough(tone(1, 0.2), fx({ drive: 0.8 }));
    expect(peak(out)).toBeGreaterThan(0.5);
    expect(peak(printThrough(tone(1, 1), fx({ drive: 1, crush: 1, echo: { mix: 0.5, time_ms: 100, feedback: 0.95 } })))).toBeLessThanOrEqual(1);
  });
  it('lets the echo ring on after the sound, at the time the project says', () => {
    const click = new Float32Array(100).fill(0.5);
    const out = printThrough(click, fx({ echo: { mix: 0.5, time_ms: 100, feedback: 0.5 } }));
    const step = echoSamples(0.1);
    expect([0, 1, 2].map((n) => Math.round(out[n * step + 50] * 100))).toEqual([50, 50, 25]);
    expect(out.length).toBeGreaterThan(step * 4);
    expect(out.length).toBeLessThan(BOX_RATE * PRINT_SECONDS);
  });
  it('stops at three seconds without a click', () => {
    const out = printThrough(tone(2), fx({ echo: { mix: 1, time_ms: 500, feedback: 0.95 } }));
    expect(out).toHaveLength(BOX_RATE * PRINT_SECONDS);
    expect(Math.abs(out[out.length - 1])).toBe(0);
    expect(printThrough(tone(5), fx())).toHaveLength(BOX_RATE * PRINT_SECONDS);
  });
  it('gives two files the box can play', () => {
    const pair = printPair(tone(1), fx({ drive: 0.5 }));
    for (const wav of [pair.dry, pair.wet]) {
      expect(decodeWav(wav)).toMatchObject({ rate: BOX_RATE, plain: true });
      expect(wav.length).toBeLessThanOrEqual(44 + BOX_RATE * PRINT_SECONDS * 2);
    }
  });
});

describe('what can be printed', () => {
  const project = starter();
  project.sounds.my_recording = { wave: 'clip', pitch: 220, decay_ms: 1000, volume: 0.8, clip: 'mic_1.wav' };
  project.sounds.box_recording = { wave: 'clip', pitch: 220, decay_ms: 1000, volume: 0.8, clip: 'on_box.wav' };
  const clips = { mic_1: encodeWav(tone(1)) };

  it('is the pack, and the recordings this page holds', () => {
    const labels = printChoices(project, clips).map((c) => c.label);
    expect(labels).toHaveLength(9);
    expect(labels[8]).toBe('Your recording: my recording');
  });
  it('finds the sound for each choice', () => {
    for (const { value } of printChoices(project, clips)) expect(dryFor(value, project, clips)!.length).toBeGreaterThan(1000);
    expect(dryFor('mine box_recording', project, clips)).toBeNull();
    expect(dryFor('mine kick', project, clips)).toBeNull();
    expect(dryFor('mine nobody', project, clips)).toBeNull();
    expect(dryFor('pack nothing', project, clips)).toBeNull();
  });
});
