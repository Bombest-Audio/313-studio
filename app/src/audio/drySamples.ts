// Eight short dry sounds for the effects box to print, made here from sums. No files, and nothing to download.
// Each comes out the same every time: the random numbers start from a fixed seed.
import { BOX_RATE, normalise } from './wav';

const RATE = BOX_RATE;
const PEAK_OF_NORMALISE = 0.9;         // normalise() levels a sound to this
const LEVEL = 0.8;                     // a little room above, for the effects
const END_FADE = 0.01;                 // seconds
const samplesIn = (seconds: number) => Math.round(seconds * RATE);

/** Random numbers from -1 to 1 that repeat for the same seed. */
function noiseFrom(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return (((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296) * 2 - 1;
  };
}

/** The same sound with its last moment faded out. Drive makes a quiet end loud, so a cut there would be a snap. */
function fadedOut(sound: Float32Array): Float32Array {
  const fade = Math.min(samplesIn(END_FADE), sound.length);
  return sound.map((s, i) => s * Math.min(1, (sound.length - 1 - i) / fade));
}

/** Add a sound into another, starting at a time in seconds, and fade out its end. What does not fit is left out. */
function add(into: Float32Array, at: number, sound: Float32Array, gain = 1) {
  const start = samplesIn(at);
  const faded = fadedOut(sound);
  for (let i = 0; i < faded.length && start + i < into.length; i++) into[start + i] += faded[i] * gain;
}

function make(seconds: number, at: (time: number, i: number) => number): Float32Array {
  return Float32Array.from({ length: samplesIn(seconds) }, (_, i) => at(i / RATE, i));
}

/** A plucked string (Karplus-Strong): a burst of noise goes round a loop as long as one wave, and loses its highs. */
function pluck(hz: number, seconds: number, seed: number, keep = 0.996): Float32Array {
  const noise = noiseFrom(seed);
  const raw = Float32Array.from({ length: Math.max(2, Math.round(RATE / hz)) }, noise);
  const middle = raw.reduce((sum, v) => sum + v, 0) / raw.length;
  const loop = raw.map((v) => v - middle);           // centred, or the string would start with a thump
  let spot = 0;
  return make(seconds, () => {
    const next = (spot + 1) % loop.length;
    const out = loop[spot];
    loop[spot] = (loop[spot] + loop[next]) * 0.5 * keep;
    spot = next;
    return out;
  });
}

/** A filter that rings at one frequency, like a mouth does. */
function resonator(hz: number, width: number): (x: number) => number {
  const radius = Math.exp((-Math.PI * width) / RATE);
  const turn = 2 * radius * Math.cos((2 * Math.PI * hz) / RATE);
  let a = 0, b = 0;
  return (x) => {
    const out = x * (1 - radius) + turn * a - radius * radius * b;
    b = a;
    a = out;
    return out;
  };
}

/** A buzzing voice through two mouth shapes: formants in Hz for the vowel. Pitch may move. */
function vowel(hz: (time: number) => number, formants: [number, number], seconds: number): Float32Array {
  const low = resonator(formants[0], 90);
  const high = resonator(formants[1], 120);
  let phase = 0;
  return make(seconds, (time) => {
    phase = (phase + hz(time) / RATE) % 1;
    const buzz = 1 - 2 * phase;
    const edge = Math.min(1, time / 0.03, (seconds - time) / 0.05);
    return (low(buzz) + 0.6 * high(buzz)) * Math.max(0, edge);
  });
}

const kick = () => {
  let phase = 0;
  return make(0.22, (t) => {
    phase += (50 + 130 * Math.exp(-t / 0.03)) / RATE;
    return Math.sin(2 * Math.PI * phase) * Math.exp(-t / 0.09);
  });
};

const burst = (seed: number, fall: number, seconds: number) => {
  const noise = noiseFrom(seed);
  return make(seconds, (t) => noise() * Math.exp(-t / fall));
};

/** Noise with its lows taken out: each sample less the one before. */
const bright = (sound: Float32Array) => sound.map((s, i) => (s - (i ? sound[i - 1] : 0)) * 0.6);

function guitar(): Float32Array {
  const out = new Float32Array(samplesIn(1.9));
  const riff: [number, number][] = [[0, 110], [0.22, 164.81], [0.44, 196], [0.66, 220], [0.99, 196], [1.21, 164.81], [1.43, 146.83]];
  riff.forEach(([at, hz], n) => add(out, at, pluck(hz, 0.7, 11 + n), 0.8));
  return out;
}

function choir(): Float32Array {
  const out = new Float32Array(samplesIn(1.9));
  [220, 261.63, 329.63, 440].forEach((hz, n) => {
    const wobble = (t: number) => hz * (1 + 0.006 * Math.sin(2 * Math.PI * (4.6 + n * 0.3) * t) + n * 0.0007);
    add(out, n * 0.03, vowel(wobble, [730, 1090], 1.75), 0.6);
  });
  return out;
}

function drums(): Float32Array {
  const out = new Float32Array(samplesIn(1.92));
  const step = 0.12;                   // 16 steps at 125 BPM
  [0, 3, 8, 10].forEach((s) => add(out, s * step, kick()));
  [4, 12].forEach((s) => {
    add(out, s * step, burst(31, 0.07, 0.2), 0.5);
    add(out, s * step, make(0.12, (t) => Math.sin(2 * Math.PI * 190 * t) * Math.exp(-t / 0.05)), 0.5);
  });
  for (let s = 0; s < 16; s += 2) add(out, s * step, bright(burst(51 + s, 0.015, 0.06)), s % 4 ? 0.3 : 0.2);
  return out;
}

function bass(): Float32Array {
  const out = new Float32Array(samplesIn(1.9));
  const riff: [number, number, number][] = [[0, 55, 0.3], [0.36, 55, 0.15], [0.54, 65.41, 0.3], [0.9, 73.42, 0.3], [1.26, 65.41, 0.15], [1.44, 49, 0.42]];
  for (const [at, hz, length] of riff) {
    let soft = 0;
    add(out, at, make(length, (t) => {
      const saw = 2 * ((hz * t) % 1) - 1;
      soft += (saw - soft) * (0.05 + 0.2 * Math.exp(-t / 0.08));
      return soft * Math.min(1, t / 0.004, Math.max(0, (length - t) / 0.02));
    }));
  }
  return out;
}

function bell(): Float32Array {
  const out = new Float32Array(samplesIn(2));
  const parts: [number, number, number][] = [[1, 1, 0.6], [2.76, 0.5, 0.35], [5.4, 0.25, 0.18], [8.9, 0.12, 0.1]];
  [[0, 659.26], [0.3, 880], [0.6, 783.99], [1, 523.25]].forEach(([at, hz]) => {
    add(out, at, make(1, (t) => parts.reduce((sum, [over, size, fall]) => sum + size * Math.sin(2 * Math.PI * hz * over * t) * Math.exp(-t / fall), 0)
      * Math.min(1, t / 0.002)), 0.5);
  });
  return out;
}

function claps(): Float32Array {
  const out = new Float32Array(samplesIn(1.5));
  const people = noiseFrom(71);
  [0, 0.36, 0.54, 0.9].forEach((beat, n) => {
    for (let p = 0; p < 6; p++) add(out, beat + 0.012 + people() * 0.012, bright(burst(80 + n * 7 + p, 0.012 + p * 0.004, 0.15)), 0.5);
  });
  return out;
}

function vinyl(): Float32Array {
  const noise = noiseFrom(91);
  const pops = noiseFrom(92);
  let hiss = 0, pop = 0;
  return make(2, (t) => {
    hiss += (noise() - hiss) * 0.35;
    if (pops() > 0.9985) pop = pops();
    pop *= 0.72;
    return hiss * (0.18 + 0.04 * Math.sin(2 * Math.PI * 0.55 * t)) + pop;
  });
}

/** Not words: vowels in the rhythm and tune of somebody talking. */
function talk(): Float32Array {
  const out = new Float32Array(samplesIn(1.7));
  const sounds: [number, number, number, [number, number]][] = [
    [0, 0.24, 125, [300, 2200]], [0.28, 0.2, 140, [600, 1000]], [0.5, 0.34, 150, [730, 1090]],
    [0.95, 0.18, 130, [400, 1900]], [1.16, 0.42, 118, [320, 870]],
  ];
  sounds.forEach(([at, length, hz, formants], n) => {
    add(out, at, bright(burst(120 + n, 0.01, 0.03)), 0.25);              // a little breath where a consonant would be
    add(out, at + 0.015, vowel((t) => hz * (1 - 0.12 * (t / length)), formants, length));
  });
  return out;
}

const finish = (sound: Float32Array) => fadedOut(normalise(sound).map((s) => (s / PEAK_OF_NORMALISE) * LEVEL));

export interface DrySample { id: string; label: string; make: () => Float32Array }

export const DRY_SAMPLES: DrySample[] = [
  { id: 'guitar', label: 'Guitar riff', make: () => finish(guitar()) },
  { id: 'choir', label: 'Choir chord', make: () => finish(choir()) },
  { id: 'drums', label: 'Drum loop', make: () => finish(drums()) },
  { id: 'bass', label: 'Bass riff', make: () => finish(bass()) },
  { id: 'bell', label: 'Bell tune', make: () => finish(bell()) },
  { id: 'claps', label: 'People clapping', make: () => finish(claps()) },
  { id: 'vinyl', label: 'Dusty record noise', make: () => finish(vinyl()) },
  { id: 'talk', label: 'Robot talking', make: () => finish(talk()) },
];
