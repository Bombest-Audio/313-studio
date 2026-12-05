// The box's effects as plain sums, so the virtual box and Print sound like the real one. The box plays:
//   synth -> drive -> lo-fi -> echo -> mixer -> loud (the volume: a boost, then a soft clip)
// Recorded clips skip all of it but the mixer and the loud stage. The numbers come from CircuitPython 10.3.2 (shared-module/audiofilters/
// Distortion.c, audiodelays/Echo.c and synthio/__init__.c) and from firmware/CIRCUITPY/lib/box/{mapping,hw}.py.
// Samples here are 16-bit whole numbers, -32768 to 32767, as they are on the box.
import { BOX_RATE } from './wav';

export interface Dirt { drive: number; crush: number }                       // project.fx.drive and .crush, 0..1
export interface EchoSetting { mix: number; seconds: number; feedback: number }

const FULL_SCALE = 32768;
export const between = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

// ---------- the mix-down (synthio_mix_down_sample) ----------
const KNEE = 28000;
/** The synth can play this many notes at once on the board (CIRCUITPY_SYNTHIO_MAX_CHANNELS on the RP2350). */
export const MAX_NOTES = 24;

const mixDownScale = (voices: number) => Math.floor(0xfffffff / (FULL_SCALE * voices - KNEE));

/** Up to 28000 a sum passes as it is. Past that it is squeezed hard, so `voices` full-scale sounds still fit. */
export function mixDown(sum: number, voices: number): number {
  const scale = mixDownScale(voices);
  if (sum < -KNEE) return (((sum + KNEE) * scale) >> 16) - KNEE;
  if (sum > KNEE) return (((sum - KNEE) * scale) >> 16) + KNEE;
  return sum;
}

/** One synth note at full volume peaks here: the wave tables reach 32000, and the note's loudness halves them. */
export const NOTE_PEAK = 32000 / 2 / FULL_SCALE;

// ---------- drive and lo-fi (mapping.dirt_settings and Distortion.c) ----------
const DRIVE_MAX = 0.95;
const CRUSH_MAX_BITS = 12;
const FX_OFF = 0.01;
const LOFI_BITS = 14;

export interface DirtStages { drive: number; lofi: number }                  // 0 means that stage is off

/** fx.drive and fx.crush as the two Distortion stages' own drive settings. At 0.01 or less a stage is off. */
export function dirtSettings({ drive, crush }: Dirt): DirtStages {
  const d = between(drive, 0, 1);
  const c = between(crush, 0, 1);
  return { drive: d > FX_OFF ? d * DRIVE_MAX : 0, lofi: c > FX_OFF ? (c * CRUSH_MAX_BITS) / LOFI_BITS : 0 };
}

const hardClip = (word: number) => between(word, -32767, 32768);

/** The WAVESHAPE mode: quiet parts get louder, peaks stay where they are. */
export function driveWord(word: number, drive: number): number {
  const k = (2 * drive) / (1.0001 - drive);
  const x = word / FULL_SCALE;
  return hardClip(Math.trunc((((1 + k) * x) / (1 + k * Math.abs(x))) * 32767));
}

/** The LOFI mode: the lowest bits of each sample are dropped. */
export function lofiWord(word: number, drive: number): number {
  const bits = Math.round(drive * LOFI_BITS);
  return hardClip(word & ~((1 << bits) - 1));
}

/** Drive, then lo-fi, on one sample. */
export function dirtWord(word: number, stages: DirtStages): number {
  const driven = stages.drive > 0 ? driveWord(word, stages.drive) : word;
  return stages.lofi > 0 ? lofiWord(driven, stages.lofi) : driven;
}

// ---------- echo (Echo.c, as hw.py builds it) ----------
const ECHO_MIN_SAMPLES = 1024 / 2;         // the echo is never shorter than its 1024-byte buffer: 23 ms
const ECHO_MAX_SAMPLES = Math.floor((BOX_RATE * 500) / 1000);
const FEEDBACK_MAX = 0.95;                 // the most project.py lets into a project
const ECHO_VOICES = 2;

/** How long one echo is, in samples at the box's rate. */
export function echoSamples(seconds: number): number {
  return between(Math.floor(BOX_RATE * seconds), ECHO_MIN_SAMPLES, ECHO_MAX_SAMPLES);
}

/** What the mix setting does: up to 0.5 the sound stays full and the echo comes up, past 0.5 the sound goes down.
 *  At 0.005 or less the box passes the sound only, and nothing new goes into the echo (feed 0). */
export function echoGains(mix: number): { dry: number; wet: number; feed: number } {
  const twice = between(mix, 0, 1) * 2;
  if (twice <= FX_OFF) return { dry: 1, wet: 0, feed: 0 };
  return { dry: Math.min(2 - twice, 1), wet: Math.min(twice, 1), feed: 1 };
}

export const echoFeedback = (feedback: number) => between(feedback, 0, FEEDBACK_MAX);

/** Two sounds added the way the echo adds them. */
export const echoSum = (sum: number) => mixDown(Math.trunc(sum), ECHO_VOICES);

/** The echo, one sample at a time. Print uses it. The virtual box builds the same thing from Web Audio parts. */
export class EchoLine {
  private line: Float64Array;
  private at = 0;
  private gains: ReturnType<typeof echoGains>;
  private feedback: number;

  constructor(setting: EchoSetting) {
    this.line = new Float64Array(echoSamples(setting.seconds));
    this.gains = echoGains(setting.mix);
    this.feedback = echoFeedback(setting.feedback);
  }

  next(word: number): number {
    const { dry, wet, feed } = this.gains;
    if (!feed) return word;
    const echo = this.line[this.at];
    this.line[this.at] = echoSum(echo * this.feedback + word);
    this.at = (this.at + 1) % this.line.length;
    return echoSum(word * dry + echo * wet);
  }
}

// ---------- the loud stage (firmware/CIRCUITPY/lib/box/loudness.py, hw._make_loud) ----------
// The mixer keeps its voices at MIX_HEADROOM, then one Distortion boosts by the volume and soft clips. Knob 3 is
// linear: half the knob is half the level, the whole knob is MAX_GAIN times the old full volume.
/** Full volume against the old full volume (loudness.MAX_GAIN). */
export const MAX_GAIN = 4;
/** The mixer's level for every voice (loudness.MIX_HEADROOM). */
export const MIX_HEADROOM = 1 / 3;
const LOUD_FLOOR_DB = -60;
const LOUD_CEILING_DB = 60;

/** loudness.pre_gain_db: the loud stage's boost in dB for a volume 0..1. */
export function loudPreGainDb(volume: number): number {
  const gain = (volume * MAX_GAIN) / MIX_HEADROOM;
  if (gain <= 0) return LOUD_FLOOR_DB;
  return between(20 * Math.log10(gain), LOUD_FLOOR_DB, LOUD_CEILING_DB);
}

/** From a full-scale sound to the soft clip: the mixer's headroom, then the boost. 0 is silent. */
export function loudGain(volume: number): number {
  if (volume <= 0) return 0;
  return MIX_HEADROOM * 10 ** (loudPreGainDb(volume) / 20);
}

/** Distortion.c's soft clip on a sample as a share of full scale: never quite reaches ±1. */
export function softClip(x: number): number {
  return x > 0 ? 1 - Math.exp(-x) : -1 + Math.exp(x);
}

// ---------- the same sums as curves for a Web Audio WaveShaper ----------
const CURVE_POINTS = 65537;                // odd, so 0 is a point of its own and silence stays silent
/** A curve covers sums up to this many times full scale. Scale the input down by it on the way in. */
export const SYNTH_RANGE = 4;
export const ECHO_RANGE = 2;
/** The loud stage's input: the box's sounds added at full volume reach about this many times full scale. */
export const LOUD_RANGE = 8;

function curveOf(range: number, points: number, word: (sum: number) => number): Float32Array<ArrayBuffer> {
  const middle = (points - 1) / 2;
  const step = (FULL_SCALE * range) / middle;
  const curve = new Float32Array(points);
  for (let i = 0; i < points; i++) curve[i] = word((i - middle) * step) / FULL_SCALE;
  return curve;
}

/** The synth's mix-down, then drive, then lo-fi. */
export function dirtCurve(dirt: Dirt): Float32Array<ArrayBuffer> {
  const stages = dirtSettings(dirt);
  return curveOf(SYNTH_RANGE, CURVE_POINTS, (sum) => dirtWord(mixDown(sum, MAX_NOTES), stages));
}

/** The loud stage's soft clip. */
export function loudCurve(): Float32Array<ArrayBuffer> {
  return curveOf(LOUD_RANGE, 4097, (sum) => softClip(sum / FULL_SCALE) * 32767);
}

/** Where the echo adds two sounds. A short curve is exact: it is straight lines. */
export function echoCurve(): Float32Array<ArrayBuffer> {
  return curveOf(ECHO_RANGE, 4097, (sum) => mixDown(sum, ECHO_VOICES));
}
