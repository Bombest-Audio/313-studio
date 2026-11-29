// The parts of a sound that move or spread, as the box plays them (lib/box/voicing.py and lib/box/sound.py): chords,
// unison copies, the beat-synced wobble rate, and the extra waves. Pure, so the virtual box and its tests share them.
import type { SoundRecipe } from '../project/types';

/** The recipe fields the synth gained with chords, sweeps and the rest. All optional and off by default. Kept here as
 *  a narrow shape so the virtual box compiles whether or not project/types.ts has them yet. */
export interface SynthExtras {
  sweep?: { octaves?: number; ms?: number } | null;
  wobble?: { rate?: string | number; octaves?: number } | null;
  vibrato?: { rate_hz?: number; cents?: number; delay_ms?: number } | null;
  glide_ms?: number | null;
  voices?: number | null;
  detune_cents?: number | null;
  chord?: string | null;
  ring_ratio?: number | null;
}

export type SynthRecipe = SoundRecipe & SynthExtras;

/** Semitones above the note each chord note plays (voicing.CHORDS). */
export const CHORDS: Record<string, number[]> = {
  '5': [0, 7], maj: [0, 4, 7], min: [0, 3, 7], sus4: [0, 5, 7],
  maj7: [0, 4, 7, 11], min7: [0, 3, 7, 10], min9: [0, 3, 10, 14],
};
export const MAX_VOICES = 3;

/** How many beat steps (16ths) one wobble lasts, for a rate given as part of a bar (voicing.RATE_STEPS). */
export const RATE_STEPS: Record<string, number> = { '1/1': 16, '1/2': 8, '1/4': 4, '1/8': 2, '1/8t': 4 / 3, '1/16': 1 };

/** The box's step at 120 BPM, in ms: what a wobble in time uses when the page is not told the beat's speed. */
export const DEFAULT_STEP_MS = 60000 / 120 / 4;

/** The cents each unison copy is tuned by: 1 voice [0], 2 [-c, c], 3 [-c, 0, c] (voicing.detunes). */
export function detunes(voices: number | null | undefined, cents: number | null | undefined): number[] {
  const n = Math.max(1, Math.min(MAX_VOICES, Math.trunc(voices || 1)));
  if (n === 1 || !cents) return new Array(n).fill(0);
  return n === 2 ? [-cents, cents] : [-cents, 0, cents];
}

/** [semitones, cents] of every note one hit plays: the chord's notes (one voice each) or unison copies
 *  (voicing.spread). Noise always plays one note. */
export function spread(r: SynthRecipe): [number, number][] {
  if ((r.wave as string) === 'noise') return [[0, 0]];
  const semis = r.chord ? CHORDS[r.chord] : undefined;
  if (semis && semis.length > 1) return semis.map((s) => [s, 0]);
  return detunes(r.voices, r.detune_cents).map((c) => [0, c]);
}

/** A wobble's rate in Hz: a number is Hz; "1/8" is one wobble every eighth note at the beat's speed (voicing.wobble_hz). */
export function wobbleHz(rate: string | number | undefined, stepMs: number): number {
  if (typeof rate === 'number') return rate;
  const steps = RATE_STEPS[rate ?? '1/8'] ?? 2;
  return 1000 / (Math.max(stepMs, 1) * steps);
}

// ---------- the extra waves (sound.py _shape), played from a PeriodicWave ----------

export type ExtraWave = 'warm' | 'dirty' | 'organ' | 'chip_tri' | 'pulse12';
export const EXTRA_WAVES: ExtraWave[] = ['warm', 'dirty', 'organ', 'chip_tri', 'pulse12'];
const SIZE = 512;                      // the box's table length
/** Harmonics kept from each table. Chrome band-limits a PeriodicWave by pitch itself, so more would only cost memory. */
export const EXTRA_HARMONICS = 64;

/** One point of an extra wave, i of SIZE, before it is scaled to full level. The same maths as sound.py _shape. */
export function extraShape(wave: ExtraWave, i: number): number {
  const x = (2 * Math.PI * i) / SIZE;
  let v = Math.sin(x);
  switch (wave) {
    case 'warm':
      return 1.5 * v - 0.5 * v * v * v;
    case 'dirty':
      v *= 1.8;                        // folded back at the edges
      while (v > 1 || v < -1) v = (v > 1 ? 2 : -2) - v;
      return v;
    case 'organ':
      return v + 0.7 * Math.sin(2 * x) + 0.5 * Math.sin(3 * x) + 0.4 * Math.sin(4 * x);
    case 'chip_tri':
      return Math.floor((4 * Math.abs(i / SIZE - 0.5) - 1) * 7.5 + 0.5) / 7.5;
    case 'pulse12':
      return (i < SIZE / 8 ? 1.75 : -0.25) / 1.75;
  }
}

/** An extra wave as a PeriodicWave series (index = harmonic), from the box's own 512-point table. Web Audio scales it
 *  to full level, as the box does with its peak. */
export function extraSeries(wave: ExtraWave): { real: Float32Array; imag: Float32Array } {
  const table = Array.from({ length: SIZE }, (_, i) => extraShape(wave, i));
  const real = new Float32Array(EXTRA_HARMONICS + 1);
  const imag = new Float32Array(EXTRA_HARMONICS + 1);
  for (let k = 1; k <= EXTRA_HARMONICS; k++) {
    let re = 0;
    let im = 0;
    for (let i = 0; i < SIZE; i++) {
      const a = (2 * Math.PI * k * i) / SIZE;
      re += table[i] * Math.cos(a);
      im += table[i] * Math.sin(a);
    }
    real[k] = (2 * re) / SIZE;
    imag[k] = (2 * im) / SIZE;
  }
  return { real, imag };
}
