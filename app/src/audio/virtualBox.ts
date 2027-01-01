// The virtual box: plays sound recipes through the Chromebook speaker with Web Audio, so teammates can work
// without the hardware. A close preview of the box's synthio voice, not an exact match (the UI says so).
// Kit drums play the box's own render of each drum (firmware/sounds-preview/<drum>.wav) instead of a synth voice.
import { KIT, kitRatio, pitchOfRecipe, RELEASE as HOLD_RELEASE, TONE_TOP, type Kit } from '../project/soundRecipe';
import type { Layer, SoundRecipe } from '../project/types';
import {
  dirtCurve, dirtSettings, ECHO_RANGE, echoCurve, echoFeedback, echoGains, echoSamples, LOUD_RANGE, loudCurve, loudGain, MAX_GAIN, MAX_NOTES, NOTE_PEAK,
  SYNTH_RANGE,
  type Dirt, type EchoSetting,
} from './effects';
import {
  DEFAULT_STEP_MS, EXTRA_WAVES, extraSeries, spread, wobbleHz, type ExtraWave, type SynthRecipe,
} from './synthParts';
import { BOX_RATE, decodeWav } from './wav';

export interface VoicePlan {
  type: OscillatorType | 'noise';      // what to fall back to where there is no PeriodicWave
  wave: BandWave | ExtraWave | 'sine' | 'triangle' | 'noise';
  band: number | null;                 // saw, square and pulse: which of the box's band-limited tables (bandOf)
  startHz: number;
  endHz: number;
  dropSeconds: number;
  attack: number;
  decay: number;
  gain: number;
  lowpassHz: number | null;
  highpassHz: number | null;           // filter "high"
  bandpassHz: number | null;           // filter "band", or noise with the tone off: a band at its pitch, like the box (lib/box/sound.py)
  q: number;
  hold: boolean;                       // stays at full level until let go (recipe "hold")
  release: number;                     // seconds: how long a held note takes to fall 60 dB once let go
  /** Slides from the sound's last note: starts this many cents away and moves straight (in octaves) to 0. */
  glide: { cents: number; seconds: number } | null;
  /** A sine pitch wobble this many cents deep, at full depth `fadeIn` seconds after `delay`. */
  vibrato: { rateHz: number; cents: number; delay: number; fadeIn: number } | null;
  ringHz: number | null;               // ring mod: the note times a sine at this pitch
  /** The tone filter's cutoff falls once from fromHz to toHz, fast at first (a time constant of seconds / DROP_TAUS). */
  sweep: { fromHz: number; toHz: number; seconds: number } | null;
  /** The tone filter's cutoff moves `octaves` up and down around the tone, `hz` times a second. */
  wobble: { hz: number; octaves: number } | null;
}

// ---------- band-limited waves: the same tables the box plays (lib/box/notes.py band() and harmonics()) ----------

/** The waves the box plays from band-limited tables, one table per octave band. */
export type BandWave = 'saw' | 'square' | 'pulse';
export const BAND_WAVES: BandWave[] = ['saw', 'square', 'pulse'];
/** The top note of each band, in Hz: a note plays from the first band whose top is at or over its target pitch. */
export const BAND_TOPS = [110, 220, 440, 880, 1760, 3520];
/** Every harmonic of a band's top note stays under this, so nothing folds back from above half the box's rate. */
export const HARMONIC_TOP = 9000;
/** Above this even the second harmonic would pass HARMONIC_TOP: the note plays a sine. */
export const SINE_ABOVE = 4400;
/** The pulse wave is high for this part of each cycle. */
export const PULSE_DUTY = 0.25;

/** Which band a note plays from, by its target pitch (where a drop or rise ends): 0 to 5, or BAND_TOPS.length for
 *  "play a sine". */
export function bandOf(hz: number): number {
  if (hz > SINE_ABOVE) return BAND_TOPS.length;
  const i = BAND_TOPS.findIndex((top) => hz <= top);
  return i < 0 ? BAND_TOPS.length - 1 : i;
}

/** How many harmonics a band's table has. A square keeps only the odd ones of these. */
export const harmonicsIn = (band: number) => Math.floor(HARMONIC_TOP / BAND_TOPS[band]);

/** A band's table as a PeriodicWave series (index = harmonic): 1/k for a saw, odd 1/k for a square, cosines of
 *  sin(pi k d)/k for the pulse, each Lanczos-smoothed so the top does not ring. Web Audio scales it to full level. */
export function bandSeries(wave: BandWave, band: number): { real: Float32Array; imag: Float32Array } {
  const top = harmonicsIn(band);
  const real = new Float32Array(top + 1);
  const imag = new Float32Array(top + 1);
  for (let k = 1; k <= top; k++) {
    if (wave === 'square' && k % 2 === 0) continue;
    const x = (Math.PI * k) / (top + 1);
    const sigma = Math.sin(x) / x;
    if (wave === 'pulse') real[k] = (Math.sin(Math.PI * k * PULSE_DUTY) / k) * sigma;
    else imag[k] = sigma / k;
  }
  return { real, imag };
}

/** A held note releases itself after this many seconds, so a lost let-go can never leave a drone. */
export const HOLD_SAFETY = 10;
/** At most this many held notes ring at once: one more lets the oldest go. */
export const MAX_HELD = 12;

/** The highest band centre and tone the box plays (its filters go wrong above this). Same as NOISE_TOP in lib/box/sound.py. */
export const NOISE_TOP = TONE_TOP;
/** A choke, a re-hit or a kit drum's LENGTH lets a note go over this long (release_time 0.02 in lib/box/sound.py). */
export const RELEASE = 0.02;
/** A pitch drop of `ms` falls with a time constant of ms / this (drop_points in lib/box/sound.py: tau = ms / 3). */
export const DROP_TAUS = 3;
/** decay_ms is a T60: over it the level falls by 60 dB, which is e to the minus this. */
const T60 = 3 * Math.LN10;
const NOISE_Q = 0.7;                   // a noise layer's band width, as on the box

function noiseBand(wave: string, pitch: number, toneHz?: number): number | null {
  return wave === 'noise' && !toneHz ? Math.min(Math.max(pitch, 30), NOISE_TOP) : null;
}

/** The plain Web Audio type nearest each wave, for where there is no PeriodicWave. */
const NEAREST: Record<string, OscillatorType> = {
  saw: 'sawtooth', pulse: 'square', pulse12: 'square', dirty: 'square', warm: 'sine', organ: 'sine', chip_tri: 'triangle',
};
const oscType = (wave: string): VoicePlan['type'] => NEAREST[wave] ?? (wave as VoicePlan['type']);
const isExtra = (wave: string): wave is ExtraWave => (EXTRA_WAVES as string[]).includes(wave);
const bandFor = (wave: string, hz: number) => ((BAND_WAVES as string[]).includes(wave) ? bandOf(hz) : null);
/** A band-limited wave too high for any band plays a sine, as on the box. */
const voiceOf = (wave: string, band: number | null) => (band === BAND_TOPS.length ? 'sine' : wave);

/** A moving cutoff never leaves this range (CUTOFF_LO and NOISE_TOP in lib/box/sound.py). */
export const CUTOFF_LO = 30;
/** A ring tone at or above this is skipped, as synthio does (RING_TOP in lib/box/sound.py). */
export const RING_TOP = 11000;
/** A delayed vibrato fades in over this long (VIB_RAMP_MS in lib/box/sound.py). */
export const VIB_FADE = 0.15;
const clampCutoff = (hz: number) => Math.min(Math.max(hz, CUTOFF_LO), NOISE_TOP);

/** What a hit needs beyond its recipe: the beat's step in ms (a wobble in time) and, for a gliding sound whose last
 *  note still rings, that note's Hz. */
export interface PlanContext { stepMs?: number; glideFromHz?: number | null }

/**
 * Pure: recipe -> what to schedule. Tested in test/virtualBox.test.ts. A kit drum is planned by planKit instead.
 * One plan per chord note or unison copy (lib/box/voicing.py spread), each at volume / their count, then the layer.
 * They share one pitch path (drop, glide, vibrato) and one moving cutoff (wobble, else sweep), as on the box.
 */
export function planVoices(recipe: SoundRecipe, at: PlanContext = {}): VoicePlan[] {
  const r = recipe as SynthRecipe;
  const waveName = r.wave as string;
  if (waveName === 'clip' || waveName === 'kit') return [];
  const pitch = pitchOfRecipe(r);
  const tone = r.tone_hz ? Math.min(r.tone_hz, NOISE_TOP) : null;
  // The tone filter's mode. Noise with the tone off keeps its band at its pitch, whatever the mode
  const mode = r.filter ?? 'low';
  const noise = waveName === 'noise';
  const parts = spread(r);
  // The moving cutoff: only with the tone on. A wobble wins over a sweep (project.py keeps only one)
  let wobble: VoicePlan['wobble'] = null;
  let sweep: VoicePlan['sweep'] = null;
  if (tone && r.wobble && r.wobble.octaves) {
    wobble = { hz: wobbleHz(r.wobble.rate, at.stepMs ?? DEFAULT_STEP_MS), octaves: r.wobble.octaves };
  } else if (tone && r.sweep && r.sweep.octaves) {
    const ms = Math.max(r.sweep.ms ?? 200, 1);
    sweep = { fromHz: clampCutoff(tone * 2 ** r.sweep.octaves), toHz: clampCutoff(tone), seconds: ms / 1000 };
  }
  // The pitch path, shared by every note of the hit: in cents, so each copy keeps its own detune under it
  const glideMs = r.glide_ms ?? 0;
  const from = at.glideFromHz;
  const glide = !noise && glideMs > 0 && from && Math.abs(from - pitch) > 0.01
    ? { cents: 1200 * Math.log2(from / pitch), seconds: Math.max(glideMs, 1) / 1000 } : null;
  const v = r.vibrato;
  const vibrato = !noise && v && v.cents
    ? { rateHz: v.rate_hz ?? 5.5, cents: v.cents, delay: (v.delay_ms ?? 0) / 1000, fadeIn: v.delay_ms ? VIB_FADE : 0 } : null;
  const ratio = noise ? 0 : r.ring_ratio ?? 0;
  const out: VoicePlan[] = parts.map(([semis, cents]) => {
    const p = semis || cents ? pitch * 2 ** (semis / 12 + cents / 1200) : pitch;
    const band = bandFor(waveName, p);                       // from the target pitch: where a drop or a rise ends
    const wave = voiceOf(waveName, band);
    return {
      type: oscType(wave),
      wave: wave as VoicePlan['wave'],
      band: wave === 'sine' || isExtra(wave) ? null : band,
      startHz: r.drop && r.drop.octaves !== 0 ? p * 2 ** r.drop.octaves : p,
      endHz: p,
      dropSeconds: r.drop ? r.drop.ms / 1000 : 0,
      attack: Math.max(r.attack_ms ?? 1, 0.5) / 1000,
      decay: Math.max(r.decay_ms, 5) / 1000,
      gain: r.volume / parts.length,
      lowpassHz: tone && mode === 'low' ? tone : null,
      highpassHz: tone && mode === 'high' ? tone : null,
      bandpassHz: tone && mode === 'band' ? tone : noiseBand(waveName, pitch, r.tone_hz),
      q: r.resonance ?? 0.7,
      hold: r.hold === true,
      release: (r.release_ms ?? HOLD_RELEASE.fallback) / 1000,
      glide, vibrato, sweep, wobble,
      ringHz: ratio && ratio * p < RING_TOP ? ratio * p : null,
    };
  });
  if (r.layer) out.push(layerPlan(r.layer, pitch));
  return out;
}

/** A layer with semis follows the main note at that interval, so moving the note keeps the layer in tune. */
function layerPlan(l: Layer, mainHz: number): VoicePlan {
  const hz = typeof l.semis === 'number' ? Math.min(12000, Math.max(20, mainHz * 2 ** (l.semis / 12))) : l.pitch;
  const band = bandFor(l.wave, hz);
  const wave = voiceOf(l.wave, band);
  return {
    type: oscType(wave), wave: wave as VoicePlan['wave'], band: wave === 'sine' ? null : band,
    startHz: hz, endHz: hz, dropSeconds: 0,
    attack: 0.001, decay: Math.max(l.decay_ms, 5) / 1000, gain: l.volume,
    lowpassHz: null, highpassHz: null, bandpassHz: noiseBand(l.wave, hz), q: NOISE_Q, hold: false, release: RELEASE,
    glide: null, vibrato: null, ringHz: null, sweep: null, wobble: null,
  };
}

/** How a sound is heard: when, how loud, and through which effects. The pretend box always says its volume. A hit with
 *  no volume is from the page itself (Play here): it plays on its own, as loud as the old full volume (PAGE_VOLUME), and
 *  leaves the box's settings be.
 *  Effects that are left out stay as they were. */
export interface Hit {
  name?: string;                       // a sound lets go of its own last hit, like on the box
  held?: boolean;                      // held down: a "hold" sound stays until stop(name) or letGoPad(pad). Otherwise it holds for decay_ms
  pad?: number;                        // the pad that holds it, so that pad coming up lets it go
  at?: number;                         // ms from now; a beat step arrives a little early and waits its turn
  volume?: number;                     // the box volume, 0..1. Missing: the page plays this sound, not the box
  echo?: EchoSetting;
  dirt?: Dirt;
  clip?: Uint8Array;                   // the WAV, for a recorded sound
  /** Code played this sound at a note of its own: it rings with the sound's other notes (up to POLY_NOTES) instead of
   *  cutting the last hit, as on the box. Only a re-hit at the same note, or a gliding sound, cuts. */
  pitched?: boolean;
  stepMs?: number;                     // the beat's step (a 16th) in ms, for a wobble in time. Missing: 120 BPM
}

/** Notes of one sound that ring at once when code plays it at different notes (POLY_NOTES in lib/box/engine.py). */
export const POLY_NOTES = 4;

/** One synth note that is ringing. Times are in seconds. */
export interface Ring {
  start: number;
  attack: number;
  decay: number;                       // the T60: the note is 60 dB down this long after its attack
  letGo: boolean;                      // released on the box, so a new note may take its place
  fall: { from: number; level: number } | null;   // let go while it rang: it falls from this level to 0 over RELEASE
  /** A held note: full level after its attack until `until` (let go, the 10 s safety, or decay_ms when no pad holds it),
   *  then 60 dB down over `release` seconds. */
  hold?: { until: number; release: number };
}

/** How loud a ringing note is at a time, 0 to 1 of its own peak: a straight rise, then an exponential fall. A held note
 *  stays at full level, then falls exponentially over its release. */
export function ringLevel(ring: Ring, time: number): number {
  if (time <= ring.start || time >= ringEnd(ring)) return 0;
  const fallFrom = ring.fall ? ring.fall.from : ring.hold ? ring.hold.until : Infinity;
  if (time >= fallFrom) {
    const level = ring.fall ? ring.fall.level : 1;
    if (ring.hold) return level * Math.exp((-T60 * (time - fallFrom)) / ring.hold.release);
    return Math.max(0, level * (1 - (time - fallFrom) / RELEASE));
  }
  const age = time - ring.start;
  if (age < ring.attack) return age / ring.attack;
  if (ring.hold) return 1;
  return Math.exp((-T60 * (age - ring.attack)) / ring.decay);
}

export const ringEnd = (ring: Ring) => {
  const over = ring.hold ? ring.hold.release : RELEASE;
  if (ring.fall) return ring.fall.from + over;
  return ring.hold ? ring.hold.until + ring.hold.release : ring.start + ring.attack + ring.decay;
};

/**
 * Let go of a note, as the box does on a re-hit or a choke: its release time is 20 ms (envelope in lib/box/sound.py),
 * so a ringing note falls from where it is to silence in RELEASE. A held note falls over its own release instead. A note
 * that has not started yet still plays, and a second let go changes nothing.
 */
export function letGo(ring: Ring, time: number) {
  ring.letGo = true;
  if (ring.hold && time >= ring.hold.until) return;           // already on its way out
  if (!ring.fall && time > ring.start && time < ringEnd(ring)) ring.fall = { from: time, level: ringLevel(ring, time) };
}

/** What a kit drum hit plays: its preview at a speed, a level, maybe cut short and darker. Times are in seconds. */
export interface KitPlan {
  drum: string;
  rate: number;                        // pitch / root_hz, 0.5..2: the box moves every note's frequency by it
  gain: number;                        // the recipe volume (the drum's own level is already in its preview)
  cutAt: number | null;                // LENGTH shorter than the drum: let go here, over RELEASE. Null: plays as made
  lowpassHz: number | null;            // tone_hz above 0, at most NOISE_TOP
}

/** Pure: a kit recipe -> what to play. Null for a drum the kit does not have. */
export function planKit(r: SoundRecipe, kit: Kit = KIT): KitPlan | null {
  const voice = r.kit ? kit.voices[r.kit] : undefined;
  if (r.wave !== 'kit' || !voice) return null;
  return {
    drum: r.kit!,
    rate: kitRatio(r, voice),
    gain: Math.min(1, Math.max(0, r.volume)),
    cutAt: Number.isFinite(r.decay_ms) && r.decay_ms < voice.length_ms ? Math.max(0, r.decay_ms) / 1000 : null,
    lowpassHz: r.tone_hz && r.tone_hz > 0 ? Math.min(r.tone_hz, NOISE_TOP) : null,
  };
}

// The box's render of each kit drum, at its root pitch, full length, with its level (firmware/sounds-preview).
// A glob, so a drum with no preview yet is simply silent here rather than breaking the build.
const PREVIEWS = import.meta.glob<string>('../../../firmware/sounds-preview/*.wav', { eager: true, query: '?url', import: 'default' });

/** Fetch a drum's preview WAV. Null when there is none or it does not load. */
export async function fetchPreview(drum: string): Promise<Uint8Array | null> {
  const url = Object.entries(PREVIEWS).find(([path]) => path.endsWith(`/${drum}.wav`))?.[1];
  if (!url) return null;
  try {
    const res = await fetch(url);
    return res.ok ? new Uint8Array(await res.arrayBuffer()) : null;
  } catch {
    return null;
  }
}

/** Which note makes room for a new one when all 24 are ringing: the quietest that was let go. Null: the new one is not
 *  played. This is find_channel_with_note in synthio. */
export function noteToReplace<R extends Ring>(rings: R[], time: number): R | null {
  let best: R | null = null;
  for (const ring of rings) if (ring.letGo && (!best || ringLevel(ring, time) < ringLevel(best, time))) best = ring;
  return best;
}

/** Recordings that can ring at once (loudness.CLIP_VOICES). */
const CLIP_PLAYERS = 4;
interface LiveClip { name: string; wav: Uint8Array; start: number; end: number; src: AudioBufferSourceNode; gain: GainNode }

interface LiveRing extends Ring {
  name: string; pad: number | null; choke: string | null; env: GainNode; stop: (at: number) => void;
  hit: number;                         // which hit it is part of: a chord or unison hit is several notes
  hz: number;                          // the note the hit was played at
}

/** Start a ringing note's fall from `t` on its gain: 20 ms straight down, or a held note's exponential release. */
function scheduleFall(ring: LiveRing, t: number) {
  ring.env.gain.cancelAndHoldAtTime(t);          // keeps the part of the rise before t. cancelScheduledValues would drop it all
  if (ring.hold) ring.env.gain.setTargetAtTime(0, t, ring.hold.release / T60);
  else ring.env.gain.linearRampToValueAtTime(0, ringEnd(ring));
  ring.stop(ringEnd(ring) + 0.01);
}

interface LiveKit {
  name: string; choke: string | null; start: number; end: number; env: GainNode; src: AudioBufferSourceNode;
  level: (t: number) => number;        // its gain at a time, so a let go can start a ramp from exactly there
}

// One full-volume note leaves the box at NOTE_PEAK of full scale, so drive and the mix-down get the level they get there.
// The last gain brings the whole box to a comfortable level for a Chromebook speaker.
const MASTER = 0.35 / NOTE_PEAK;
// A sound played from the page itself (Play here) plays as loud as the whole knob did before the loud stage, so a
// preview on the page stays clean and does not jump in level.
const PAGE_VOLUME = 1 / MAX_GAIN;
const Q_MIN = 0.1;                     // the least resonance project.py lets into a project
const KIT_Q = 0.7;                     // the tone filter a kit drum gets (a plain ratio, like the box)
// Time constants, in seconds. Settings change fast, but without a click.
const FADE = 0.004;
const CUT = 0.002;
const GATE = 0.001;
const GAP = 0.008;                     // the echo is silent for this long while its time jumps
// Chrome hands a loop of nodes its own sound one block late. So the loop's delay is one block short, and what goes
// into the loop waits one block: every repeat then comes when it does on the box.
const BLOCK = 128;

interface Parts {
  ctx: AudioContext;
  synth: GainNode;                     // every note lands here, already scaled for the curves
  dirty: GainNode;                     // after drive and lo-fi
  dry: GainNode;
  feed: GainNode;
  delay: DelayNode;
  gate: GainNode;
  back: GainNode;
  wet: GainNode;
  volume: GainNode;                    // the box volume's boost: the synth's effects and the clips both go through it
  loud: WaveShaperNode;                // then the loud stage's soft clip
  kit: GainNode;                       // kit previews land here: full scale in, the synth's level out
  noise: AudioBuffer;
}

export class VirtualBox {
  private parts: Parts | null = null;
  private rings: LiveRing[] = [];
  private kits: LiveKit[] = [];
  private dirt: { key: string; fade: GainNode; shaper: WaveShaperNode } | null = null;
  private echo: EchoSetting = { mix: 0, seconds: 0.25, feedback: 0 };
  private clips: LiveClip[] = [];      // the recordings that play, and a beat step's that waits its turn
  private page: VirtualBox | null = null;
  private buffers = new WeakMap<Uint8Array, AudioBuffer>();
  private waves = new Map<string, PeriodicWave>();
  private hits = 0;
  private lastNote = new Map<string, { hz: number; until: number }>();   // where a gliding sound glides from

  constructor(
    private makeContext: () => AudioContext = () => new AudioContext(),
    private loadPreview: (drum: string) => Promise<Uint8Array | null> = fetchPreview,
    private kit: Kit = KIT,
    private previews = new Map<string, Promise<AudioBuffer | null>>(),
    private ready = new Map<string, AudioBuffer | null>(),
    private volume = 1,
  ) {}

  /** The box's path: synth -> drive -> lo-fi -> echo -> volume -> loud. Clips join at the volume. */
  private ensure(): Parts {
    if (this.parts) return this.parts;
    const ctx = this.makeContext();
    const gain = (value: number) => {
      const node = ctx.createGain();
      node.gain.value = value;
      return node;
    };
    // Where the echo adds two sounds: the sums can pass full scale, so they are scaled down, then through the curve.
    const sum = () => {
      const into = gain(1 / ECHO_RANGE);
      const shaper = ctx.createWaveShaper();
      shaper.curve = echoCurve();
      into.connect(shaper);
      return { into, shaper };
    };
    const gains = echoGains(this.echo.mix);
    const parts: Parts = {
      ctx, synth: gain(NOTE_PEAK / SYNTH_RANGE), dirty: gain(1), dry: gain(gains.dry), feed: gain(gains.feed), gate: gain(1),
      delay: ctx.createDelay(1), back: gain(echoFeedback(this.echo.feedback)), wet: gain(gains.wet),
      volume: gain(loudGain(this.volume) / LOUD_RANGE), loud: ctx.createWaveShaper(),
      kit: gain(1 / NOTE_PEAK), noise: ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate),
    };
    parts.kit.connect(parts.synth);
    parts.delay.delayTime.value = loopSeconds(ctx, this.echo.seconds);
    const wait = ctx.createDelay(1);
    wait.delayTime.value = BLOCK / ctx.sampleRate;
    const kept = sum();
    const mixed = sum();
    parts.dirty.connect(parts.dry).connect(mixed.into);
    parts.dirty.connect(parts.feed).connect(wait).connect(kept.into);
    kept.shaper.connect(parts.delay).connect(parts.gate);
    parts.gate.connect(parts.back).connect(kept.into);
    parts.gate.connect(parts.wet).connect(mixed.into);
    parts.loud.curve = loudCurve();
    mixed.shaper.connect(parts.volume).connect(parts.loud);
    parts.loud.connect(gainTo(ctx, MASTER));
    const data = parts.noise.getChannelData(0);
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    this.parts = parts;
    this.setDirt({ drive: 0, crush: 0 });
    return parts;
  }

  /** Chrome lets a page make sound only after a click, so the click that starts the virtual box calls this. */
  unlock() {
    try {
      void this.ensure().ctx.resume();
      for (const drum of this.kit.names) void this.preview(drum);   // so the first hit of each drum is on time
    } catch {
      /* no audio here: the rest still works */
    }
  }

  /** A drum's preview as an AudioBuffer, loaded once. The page's own box shares the cache. */
  private preview(drum: string): Promise<AudioBuffer | null> {
    let known = this.previews.get(drum);
    if (!known) {
      const { ctx } = this.ensure();
      known = this.loadPreview(drum).then((wav) => {
        const sound = wav ? decodeWav(wav) : null;
        let buffer: AudioBuffer | null = null;
        if (sound?.samples.length) {
          buffer = ctx.createBuffer(1, sound.samples.length, sound.rate);
          buffer.getChannelData(0).set(sound.samples);
        }
        this.ready.set(drum, buffer);
        return buffer;
      }, () => {
        this.ready.set(drum, null);
        return null;
      });
      this.previews.set(drum, known);
    }
    return known;
  }

  play(recipe: SoundRecipe, hit: Hit = {}) {
    const { ctx } = this.ensure();
    if (hit.volume === undefined) {
      this.page ??= new VirtualBox(() => ctx, this.loadPreview, this.kit, this.previews, this.ready, PAGE_VOLUME);
      this.page.play(recipe, { ...hit, volume: PAGE_VOLUME });
      return;
    }
    if (ctx.state === 'suspended') void ctx.resume();
    // Settings take effect at once, in the order the box says them, and reach what is already ringing. A beat step waits
    // its turn, so if its settings waited too, an older step could undo a newer pad.
    this.setVolume(hit.volume);
    if (hit.dirt) this.setDirt(hit.dirt);
    if (hit.echo) this.setEcho(hit.echo);
    const t = ctx.currentTime + Math.max(0.005, (hit.at ?? 0) / 1000);
    if (recipe.wave === 'clip') {
      if (hit.clip) this.playClip(hit.name ?? '', hit.clip, recipe.volume, t);
      return;
    }
    const name = hit.name ?? '';
    const choke = recipe.choke ?? null;
    const mine = (x: { name: string; choke: string | null }) => x.name === name || (!!choke && x.choke === choke);
    if (recipe.wave === 'kit') {
      this.release(mine, t);
      const plan = planKit(recipe, this.kit);
      if (plan) this.drum(plan, name, choke, t);
      return;
    }
    const r = recipe as SynthRecipe;
    const hz = pitchOfRecipe(recipe);
    const held = hit.held === true || hit.pad !== undefined;
    if (hit.pitched && !r.glide_ms && (r.wave as string) !== 'noise') this.releasePoly(name, choke, hz, r.hold === true, t);
    else this.release(mine, t);                              // a re-hit cuts the last hit of the same sound
    const last = this.lastNote.get(name);
    const glideFromHz = r.glide_ms && last && last.until > t ? last.hz : null;
    const plans = planVoices(recipe, { stepMs: hit.stepMs, glideFromHz });
    const id = ++this.hits;
    for (const v of plans) this.note(v, name, hit.pad ?? null, choke, t, held, id, hz);
    const rings = (r.hold === true && held ? HOLD_SAFETY : Math.max(r.decay_ms, 5) / 1000);
    this.lastNote.set(name, { hz, until: t + rings });
  }

  /** Code plays a sound at a note of its own: a hit at the same note and the other sounds in its choke group are let
   *  go, and the oldest hits of this sound make room so at most POLY_NOTES ring (engine.play_sound). Held notes only
   *  make room by MAX_HELD, as on the box. */
  private releasePoly(name: string, choke: string | null, hz: number, hold: boolean, t: number) {
    this.release((x) => (x.name === name ? x.hz === hz : !!choke && x.choke === choke), t);
    if (hold) return;
    const ringing = this.rings.filter((ring) => ring.name === name && !ring.letGo && ringEnd(ring) > t);
    const hits = [...new Set(ringing.map((ring) => ring.hit))].sort((a, b) => a - b);
    while (hits.length >= POLY_NOTES) {
      const oldest = hits.shift();
      this.release((x) => x.name === name && x.hit === oldest, t);
    }
  }

  /** Let go of a sound's held notes (code stopped it, or the page's play button came up): each falls over its
   *  release_ms. Notes that do not hold are left to ring out. A recording that plays is cut. */
  stop(name: string) {
    this.page?.stop(name);
    this.letGoWhere((ring) => ring.name === name);
    const t = this.parts?.ctx.currentTime ?? 0;
    for (const clip of this.clips) if (clip.name === name && clip.start <= t + 0.005) cutClip(clip, t);
  }

  /** A pad came up on the pretend box: the held notes it started fall over their release_ms. */
  letGoPad(pad: number) {
    this.page?.letGoPad(pad);
    this.letGoWhere((ring) => ring.pad === pad);
  }

  private letGoWhere(which: (ring: LiveRing) => boolean) {
    if (!this.parts) return;
    const t = this.parts.ctx.currentTime;
    for (const ring of this.rings) {
      if (!which(ring) || !ring.hold || ring.fall || t >= ring.hold.until) continue;
      letGo(ring, t);
      if (ring.fall) scheduleFall(ring, t);
    }
  }

  /** The PeriodicWave a note plays: a band of a band-limited wave, or an extra wave. Made once. Null where Web Audio has
   *  none, or the wave is a plain one (then the plain type). */
  private periodic(v: VoicePlan): PeriodicWave | null {
    const { ctx } = this.parts!;
    if (typeof ctx.createPeriodicWave !== 'function') return null;
    const banded = v.band !== null && (BAND_WAVES as string[]).includes(v.wave);
    if (!banded && !isExtra(v.wave)) return null;
    const key = banded ? `${v.wave}${v.band}` : v.wave;
    let made = this.waves.get(key);
    if (!made) {
      const { real, imag } = banded ? bandSeries(v.wave as BandWave, v.band!) : extraSeries(v.wave as ExtraWave);
      made = ctx.createPeriodicWave(real, imag);
      this.waves.set(key, made);
    }
    return made;
  }

  /** Play a kit drum. Its preview may still be loading: then it plays as soon as it is here, if that is soon. */
  private drum(plan: KitPlan, name: string, choke: string | null, t: number) {
    const buffer = this.ready.get(plan.drum);
    if (buffer !== undefined) {
      if (buffer) this.startDrum(buffer, plan, name, choke, t);
      return;
    }
    void this.preview(plan.drum).then((loaded) => {
      const now = this.parts!.ctx.currentTime;
      if (loaded && now < t + 0.15) this.startDrum(loaded, plan, name, choke, Math.max(t, now + 0.005));
    });
  }

  private startDrum(buffer: AudioBuffer, plan: KitPlan, name: string, choke: string | null, t: number) {
    const { ctx, kit } = this.parts!;
    const src = ctx.createBufferSource();
    src.buffer = buffer;
    src.playbackRate.value = plan.rate;
    const env = ctx.createGain();
    env.gain.value = plan.gain;
    env.gain.setValueAtTime(plan.gain, t);
    let end = t + buffer.duration / plan.rate;
    if (plan.cutAt !== null && t + plan.cutAt < end) {
      env.gain.setValueAtTime(plan.gain, t + plan.cutAt);
      env.gain.linearRampToValueAtTime(0, t + plan.cutAt + RELEASE);
      end = t + plan.cutAt + RELEASE;
    }
    let node: AudioNode = src.connect(env);
    if (plan.lowpassHz) {
      const f = ctx.createBiquadFilter();
      f.type = 'lowpass';
      f.frequency.value = plan.lowpassHz;
      f.Q.value = 20 * Math.log10(KIT_Q);       // Web Audio wants dB here, the box's Q is a plain ratio
      node = node.connect(f);
    }
    node.connect(kit);
    const cut = plan.cutAt === null ? Infinity : t + plan.cutAt;
    const level = (at: number) => (at <= cut ? plan.gain : Math.max(0, plan.gain * (1 - (at - cut) / RELEASE)));
    const mine: LiveKit = { name, choke, start: t, end, env, src, level };
    src.onended = () => {
      env.disconnect();
      this.kits = this.kits.filter((k) => k !== mine);
    };
    src.start(t);
    src.stop(end + 0.01);
    this.kits.push(mine);
  }

  private setVolume(volume: number) {
    if (volume === this.volume) return;
    this.volume = volume;
    glide(this.parts!.volume.gain, loudGain(volume) / LOUD_RANGE, this.parts!.ctx.currentTime);
  }

  /** New drive or lo-fi: a new curve fades in as the old one fades out, so a ringing note changes without a click. */
  private setDirt(dirt: Dirt) {
    const key = JSON.stringify(dirtSettings(dirt));
    if (this.dirt?.key === key) return;
    const { ctx, synth, dirty } = this.parts!;
    const now = ctx.currentTime;
    const old = this.dirt;
    const shaper = ctx.createWaveShaper();
    shaper.curve = dirtCurve(dirt);
    const fade = ctx.createGain();
    fade.gain.value = old ? 0 : 1;
    synth.connect(shaper).connect(fade).connect(dirty);
    this.dirt = { key, fade, shaper };
    if (!old) return;
    glide(fade.gain, 1, now);
    glide(old.fade.gain, 0, now);
    setTimeout(() => {
      synth.disconnect(old.shaper);
      old.fade.disconnect();
    }, 200);
  }

  private setEcho(echo: EchoSetting) {
    const old = this.echo;
    if (old.mix === echo.mix && old.seconds === echo.seconds && old.feedback === echo.feedback) return;
    const p = this.parts!;
    const now = p.ctx.currentTime;
    this.echo = { ...echo };
    const gains = echoGains(echo.mix);
    glide(p.dry.gain, gains.dry, now);
    glide(p.wet.gain, gains.wet, now);
    glide(p.feed.gain, gains.feed, now);
    glide(p.back.gain, echoFeedback(echo.feedback), now);
    if (echoSamples(old.seconds) === echoSamples(echo.seconds)) return;
    // A new echo time jumps, as on the box. The jump happens while the echo is silent, so it makes no click.
    p.gate.gain.cancelScheduledValues(now);
    p.gate.gain.setTargetAtTime(0, now, GATE);
    p.delay.delayTime.cancelScheduledValues(now);
    p.delay.delayTime.setValueAtTime(loopSeconds(p.ctx, echo.seconds), now + GAP);
    p.gate.gain.setTargetAtTime(1, now + GAP, GATE);
  }

  /** The notes `mine` picks (the last hit of this sound, and any sound in its choke group) are let go as a new one
   *  starts: each falls to silence over RELEASE, like the box. */
  private release(mine: (x: { name: string; choke: string | null; hz?: number; hit?: number }) => boolean, t: number) {
    this.rings = this.rings.filter((ring) => ringEnd(ring) > t);
    for (const ring of this.rings) {
      if (!mine(ring)) continue;
      const before = ring.fall;
      letGo(ring, t);
      if (ring.fall !== before) scheduleFall(ring, t);
    }
    for (const hit of this.kits) {
      if (!mine(hit) || hit.start >= t || hit.end <= t + RELEASE) continue;   // not started yet, or already on its way out
      hit.env.gain.cancelAndHoldAtTime(t);
      hit.env.gain.setValueAtTime(hit.level(t), t);   // or the ramp would start from the hit's own start, not from t
      hit.env.gain.linearRampToValueAtTime(0, t + RELEASE);
      hit.end = t + RELEASE;
      hit.src.stop(hit.end + 0.01);
    }
  }

  private note(v: VoicePlan, name: string, pad: number | null, choke: string | null, t: number, held: boolean, hit = 0, hz = 0) {
    const { ctx, synth, noise } = this.parts!;
    if (v.hold) {
      // At most MAX_HELD held notes: one more lets the oldest still held go
      const holding = this.rings.filter((ring) => ring.hold && !ring.fall && ring.hold.until > t && ringEnd(ring) > t);
      if (holding.length >= MAX_HELD) {
        const oldest = holding.reduce((a, b) => (b.start < a.start ? b : a));
        letGo(oldest, t);
        if (oldest.fall) scheduleFall(oldest, t);
      }
    }
    if (this.rings.length >= MAX_NOTES) {
      const old = noteToReplace(this.rings, t);
      if (!old) return;
      old.env.gain.cancelAndHoldAtTime(t);
      old.env.gain.setTargetAtTime(0, t, CUT);
      old.stop(t + CUT * 8);
      this.rings = this.rings.filter((ring) => ring !== old);
    }
    const env = ctx.createGain();
    env.gain.value = 0;                // or it is at 1 until t, and a note cut before t would be held there
    env.gain.setValueAtTime(0, t);
    env.gain.linearRampToValueAtTime(v.gain, t + v.attack);
    // A held note stays at full level while a pad holds it (at most HOLD_SAFETY), or for decay_ms when nothing does
    // (code can never leave a drone). Then it falls 60 dB over its release.
    const hold = v.hold ? { until: t + v.attack + (held ? HOLD_SAFETY : v.decay), release: Math.max(v.release, 0.005) } : undefined;
    if (hold) {
      env.gain.setValueAtTime(v.gain, hold.until);
      env.gain.setTargetAtTime(0, hold.until, hold.release / T60);
    } else env.gain.setTargetAtTime(0, t + v.attack, v.decay / T60);   // decay_ms is a T60: 60 dB down at its end
    let src: AudioScheduledSourceNode;
    const others: AudioScheduledSourceNode[] = [];   // the LFOs and the ring tone: they start and stop with the note
    /** A sine at `hz` into `param`, scaled by `depth`. Returns the depth's gain, so it can fade in. */
    const lfo = (hz: number, depth: number, param: AudioParam) => {
      const o = ctx.createOscillator();
      o.frequency.value = hz;
      const g = ctx.createGain();
      g.gain.value = depth;
      o.connect(g).connect(param);
      others.push(o);
      return g;
    };
    if (v.type === 'noise') {
      const n = ctx.createBufferSource();
      n.buffer = noise;
      n.loop = true;
      src = n;
    } else {
      const o = ctx.createOscillator();
      const table = this.periodic(v);
      if (table && typeof o.setPeriodicWave === 'function') o.setPeriodicWave(table);
      else o.type = v.type;
      o.frequency.value = v.startHz;   // or Chrome starts the note at its own 440 Hz for up to 128 samples
      o.frequency.setValueAtTime(v.startHz, t);
      // The box's drop: Hz fall exponentially to the pitch, most of the way in drop.ms (drumlab common.drop_lfo)
      if (v.dropSeconds > 0) o.frequency.setTargetAtTime(v.endHz, t, v.dropSeconds / DROP_TAUS);
      // A glide and a vibrato ride on top in cents, so a drop, a glide and a vibrato add up as the box chains them
      if (v.glide && o.detune) {
        o.detune.value = v.glide.cents;
        o.detune.setValueAtTime(v.glide.cents, t);
        o.detune.linearRampToValueAtTime(0, t + v.glide.seconds);   // straight in cents: straight in octaves
      }
      if (v.vibrato && o.detune) {
        const { rateHz, cents, delay, fadeIn } = v.vibrato;
        const depth = lfo(rateHz, fadeIn ? 0 : cents, o.detune);
        if (fadeIn) {
          depth.gain.setValueAtTime(0, t + delay);
          depth.gain.linearRampToValueAtTime(cents, t + delay + fadeIn);
        }
      }
      src = o;
    }
    let node: AudioNode = src;
    if (v.ringHz) {
      // Ring mod: the note times a sine. A gain at 0 whose gain the sine drives is exactly that product
      const times = ctx.createGain();
      times.gain.value = 0;
      lfo(v.ringHz, 1, times.gain);
      node.connect(times);
      node = times;
    }
    const filter = (type: BiquadFilterType, hz: number | null, q: number) => {
      if (!hz) return;
      const f = ctx.createBiquadFilter();
      f.type = type;
      f.frequency.value = v.sweep ? v.sweep.fromHz : hz;
      f.Q.value = q;
      // A sweep falls from its start to the tone like a drop does; a wobble moves the cutoff in octaves (cents)
      if (v.sweep) {
        f.frequency.setValueAtTime(v.sweep.fromHz, t);
        f.frequency.setTargetAtTime(v.sweep.toHz, t, v.sweep.seconds / DROP_TAUS);
      } else if (v.wobble && f.detune) lfo(v.wobble.hz, v.wobble.octaves * 1200, f.detune);
      node.connect(f);
      node = f;
    };
    // Web Audio wants dB for a low-pass and high-pass Q, the box's Q is a plain ratio. A band-pass Q is a plain ratio
    filter('lowpass', v.lowpassHz, 20 * Math.log10(Math.max(v.q, Q_MIN)));
    filter('highpass', v.highpassHz, 20 * Math.log10(Math.max(v.q, Q_MIN)));
    filter('bandpass', v.bandpassHz, Math.max(v.q, Q_MIN));
    node.connect(env);
    env.connect(synth);
    src.onended = () => env.disconnect();
    const end = (hold ? hold.until + hold.release : t + v.attack + v.decay) + 0.05;
    for (const s of [src, ...others]) {
      s.start(t);
      s.stop(end);
    }
    this.rings.push({
      start: t, attack: v.attack, decay: v.decay, letGo: false, fall: null, name, pad: v.hold && held ? pad : null, choke, env,
      stop: (at) => { for (const s of [src, ...others]) s.stop(at); }, hit, hz, ...(hold ? { hold } : {}),
    });
  }

  /** A recording plays dry: no drive, lo-fi or echo, only the box volume. The box has four players for recordings
   *  (clipvoices.py). One that is hit again starts again; a fifth takes the place of the one that started first. */
  private playClip(name: string, wav: Uint8Array, volume: number, t: number) {
    const { ctx, volume: boxVolume } = this.parts!;
    const buffer = this.bufferOf(wav);
    if (!buffer) return;               // not a WAV the box can play
    const src = ctx.createBufferSource();
    const gain = ctx.createGain();
    const mine: LiveClip = { name, wav, start: t, end: t + buffer.duration, src, gain };
    gain.gain.value = volume;
    src.buffer = buffer;
    src.connect(gain).connect(boxVolume);
    src.onended = () => {
      gain.disconnect();
      this.clips = this.clips.filter((clip) => clip !== mine);
    };
    src.start(t);
    // A beat step comes early and waits its turn. A pad hit in that time plays until the step does, as on the box.
    for (const clip of this.clips.filter((c) => c.wav === wav)) {
      if (clip.start <= t) cutClip(clip, t);
      else cutClip(mine, clip.start);
    }
    this.clips.push(mine);
    // Hand out the players again in the order the recordings start: this one can move a waiting step to another player.
    this.clips.sort((a, b) => a.start - b.start);
    this.clips.forEach((clip, i) => {
      if (clip.start < t) return;
      const ringing = this.clips.slice(0, i).filter((c) => c.end > clip.start);
      if (ringing.length >= CLIP_PLAYERS) cutClip(ringing[0], clip.start);
    });
  }

  private bufferOf(wav: Uint8Array): AudioBuffer | null {
    const known = this.buffers.get(wav);
    if (known) return known;
    const sound = decodeWav(wav);
    if (!sound || !sound.samples.length) return null;
    const buffer = this.parts!.ctx.createBuffer(1, sound.samples.length, sound.rate);
    buffer.getChannelData(0).set(sound.samples);
    this.buffers.set(wav, buffer);
    return buffer;
  }
}

/** Cut a recording off at a time, without a click. A later cut never makes it longer. */
function cutClip(clip: LiveClip, t: number) {
  if (t >= clip.end) return;
  clip.end = t;
  if (t <= clip.start) {
    clip.src.stop(t);
    return;
  }
  clip.gain.gain.setTargetAtTime(0, t, CUT);
  clip.src.stop(t + CUT * 8);
}

const loopSeconds = (ctx: AudioContext, seconds: number) => echoSamples(seconds) / BOX_RATE - BLOCK / ctx.sampleRate;

/** Move a setting to a new value in about 12 ms, from wherever it is now. */
function glide(param: AudioParam, value: number, now: number) {
  param.setTargetAtTime(value, now, FADE);
}

function gainTo(ctx: AudioContext, value: number): GainNode {
  const node = ctx.createGain();
  node.gain.value = value;
  node.connect(ctx.destination);
  return node;
}

let preview: { ctx: AudioContext; src: AudioBufferSourceNode | null } | null = null;

/** Play plain samples (at the box's rate) once, with no effects, as loud as a recording on the virtual box. A new one
 *  stops the last one. Print uses it. */
export function playSamples(samples: Float32Array) {
  preview ??= { ctx: new AudioContext(), src: null };
  const { ctx } = preview;
  void ctx.resume();
  preview.src?.stop();
  const buffer = ctx.createBuffer(1, samples.length, BOX_RATE);
  buffer.getChannelData(0).set(samples);
  const src = ctx.createBufferSource();
  src.buffer = buffer;
  src.connect(gainTo(ctx, MASTER * 0.5));
  src.start();
  preview.src = src;
}
