// The virtual box: plays sound recipes through the Chromebook speaker with Web Audio, so teammates can work
// without the hardware. A close preview of the box's synthio voice, not an exact match (the UI says so).
import type { Layer, SoundRecipe } from '../project/types';
import {
  dirtCurve, dirtSettings, ECHO_RANGE, echoCurve, echoFeedback, echoGains, echoSamples, LOUD_RANGE, loudCurve, loudGain, MAX_GAIN, MAX_NOTES, NOTE_PEAK,
  SYNTH_RANGE,
  type Dirt, type EchoSetting,
} from './effects';
import { BOX_RATE, decodeWav } from './wav';

export interface VoicePlan {
  type: OscillatorType | 'noise';
  startHz: number;
  endHz: number;
  dropSeconds: number;
  attack: number;
  decay: number;
  gain: number;
  lowpassHz: number | null;
  bandpassHz: number | null;           // noise with the tone off: a band at its pitch, like the box (lib/box/sound.py)
  q: number;
}

/** The highest band centre the box can play: just under half its sample rate. Same as NOISE_TOP in lib/box/sound.py. */
export const NOISE_TOP = 9900;
const NOISE_Q = 0.7;                   // a noise layer's band width, as on the box

function noiseBand(wave: string, pitch: number, toneHz?: number): number | null {
  return wave === 'noise' && !toneHz ? Math.min(Math.max(pitch, 30), NOISE_TOP) : null;
}

/** Pure: recipe -> what to schedule. Tested in test/virtualBox.test.ts. */
export function planVoices(r: SoundRecipe): VoicePlan[] {
  if (r.wave === 'clip') return [];
  const main: VoicePlan = {
    type: r.wave === 'saw' ? 'sawtooth' : r.wave,
    startHz: r.drop && r.drop.octaves > 0 ? r.pitch * 2 ** r.drop.octaves : r.pitch,
    endHz: r.pitch,
    dropSeconds: r.drop ? r.drop.ms / 1000 : 0,
    attack: Math.max(r.attack_ms ?? 1, 0.5) / 1000,
    decay: Math.max(r.decay_ms, 5) / 1000,
    gain: r.volume,
    lowpassHz: r.tone_hz ? r.tone_hz : null,
    bandpassHz: noiseBand(r.wave, r.pitch, r.tone_hz),
    q: r.resonance ?? 0.7,
  };
  const out = [main];
  if (r.layer) out.push(layerPlan(r.layer));
  return out;
}

function layerPlan(l: Layer): VoicePlan {
  return {
    type: l.wave === 'saw' ? 'sawtooth' : l.wave,
    startHz: l.pitch, endHz: l.pitch, dropSeconds: 0,
    attack: 0.001, decay: Math.max(l.decay_ms, 5) / 1000, gain: l.volume,
    lowpassHz: null, bandpassHz: noiseBand(l.wave, l.pitch), q: NOISE_Q,
  };
}

/** How a sound is heard: when, how loud, and through which effects. The pretend box always says its volume. A hit with
 *  no volume is from the page itself (Play here): it plays on its own, as loud as the old full volume (PAGE_VOLUME), and
 *  leaves the box's settings be.
 *  Effects that are left out stay as they were. */
export interface Hit {
  name?: string;                       // a sound lets go of its own last hit, like on the box
  at?: number;                         // ms from now; a beat step arrives a little early and waits its turn
  volume?: number;                     // the box volume, 0..1. Missing: the page plays this sound, not the box
  echo?: EchoSetting;
  dirt?: Dirt;
  clip?: Uint8Array;                   // the WAV, for a recorded sound
}

/** One synth note that is ringing. Times are in seconds. */
export interface Ring {
  start: number;
  attack: number;
  decay: number;
  letGo: boolean;                      // released on the box, so a new note may take its place
  fall: { from: number; level: number } | null;   // let go during its attack: it falls from this level
}

/** How loud a ringing note is at a time, 0 to 1 of its own peak. */
export function ringLevel(ring: Ring, time: number): number {
  if (time <= ring.start) return 0;
  if (ring.fall && time >= ring.fall.from) return Math.max(0, ring.fall.level - (time - ring.fall.from) / ring.decay);
  const age = time - ring.start;
  if (age < ring.attack) return age / ring.attack;
  return Math.max(0, 1 - (age - ring.attack) / ring.decay);
}

export const ringEnd = (ring: Ring) => ring.fall ? ring.fall.from + ring.fall.level * ring.decay : ring.start + ring.attack + ring.decay;

/**
 * Let go of a note, as synthio does (release in shared-module/synthio/__init__.c). The box's notes have a release time
 * equal to their decay time (envelope in lib/box/sound.py), so a note that is already falling keeps falling as it was:
 * a re-hit or a choke does not cut it. Only a note still in its attack changes. It starts to fall from where it is.
 */
export function letGo(ring: Ring, time: number) {
  ring.letGo = true;
  if (!ring.fall && time > ring.start && time < ring.start + ring.attack) ring.fall = { from: time, level: ringLevel(ring, time) };
}

/** Which note makes room for a new one when all 24 are ringing: the quietest that was let go. Null: the new one is not
 *  played. This is find_channel_with_note in synthio. */
export function noteToReplace<R extends Ring>(rings: R[], time: number): R | null {
  let best: R | null = null;
  for (const ring of rings) if (ring.letGo && (!best || ringLevel(ring, time) < ringLevel(best, time))) best = ring;
  return best;
}

interface LiveClip { start: number; end: number; src: AudioBufferSourceNode; gain: GainNode }

interface LiveRing extends Ring { name: string; choke: string | null; env: GainNode; stop: (at: number) => void }

// One full-volume note leaves the box at NOTE_PEAK of full scale, so drive and the mix-down get the level they get there.
// The last gain brings the whole box to a comfortable level for a Chromebook speaker.
const MASTER = 0.35 / NOTE_PEAK;
// A sound played from the page itself (Play here) plays as loud as the whole knob did before the loud stage, so a
// preview on the page stays clean and does not jump in level.
const PAGE_VOLUME = 1 / MAX_GAIN;
const Q_MIN = 0.1;                     // the least resonance project.py lets into a project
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
  noise: AudioBuffer;
}

export class VirtualBox {
  private parts: Parts | null = null;
  private rings: LiveRing[] = [];
  private dirt: { key: string; fade: GainNode; shaper: WaveShaperNode } | null = null;
  private echo: EchoSetting = { mix: 0, seconds: 0.25, feedback: 0 };
  private clips: LiveClip[] = [];      // the recording that plays, and a beat step's that waits its turn
  private page: VirtualBox | null = null;
  private buffers = new WeakMap<Uint8Array, AudioBuffer>();

  constructor(private makeContext: () => AudioContext = () => new AudioContext(), private volume = 1) {}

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
      noise: ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate),
    };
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
    } catch {
      /* no audio here: the rest still works */
    }
  }

  play(recipe: SoundRecipe, hit: Hit = {}) {
    const { ctx } = this.ensure();
    if (hit.volume === undefined) {
      this.page ??= new VirtualBox(() => ctx, PAGE_VOLUME);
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
      if (hit.clip) this.playClip(hit.clip, recipe.volume, t);
      return;
    }
    const name = hit.name ?? '';
    const choke = recipe.choke ?? null;
    this.release(name, choke, t);
    for (const v of planVoices(recipe)) this.note(v, name, choke, t);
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

  /** The last hit of this sound, and any sound in its choke group, is let go as this one starts. */
  private release(name: string, choke: string | null, t: number) {
    this.rings = this.rings.filter((ring) => ringEnd(ring) > t);
    for (const ring of this.rings) {
      if (ring.name !== name && !(choke && ring.choke === choke)) continue;
      const before = ring.fall;
      letGo(ring, t);
      if (ring.fall === before) continue;
      ring.env.gain.cancelAndHoldAtTime(t);        // keeps the part of the rise before t. cancelScheduledValues would drop it all
      ring.env.gain.linearRampToValueAtTime(0, ringEnd(ring));
    }
  }

  private note(v: VoicePlan, name: string, choke: string | null, t: number) {
    const { ctx, synth, noise } = this.parts!;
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
    env.gain.linearRampToValueAtTime(0, t + v.attack + v.decay);
    let src: AudioScheduledSourceNode;
    if (v.type === 'noise') {
      const n = ctx.createBufferSource();
      n.buffer = noise;
      n.loop = true;
      src = n;
    } else {
      const o = ctx.createOscillator();
      o.type = v.type;
      o.frequency.value = v.startHz;   // or Chrome starts the note at its own 440 Hz for up to 128 samples
      o.frequency.setValueAtTime(v.startHz, t);
      if (v.dropSeconds > 0) o.frequency.exponentialRampToValueAtTime(v.endHz, t + v.dropSeconds);
      src = o;
    }
    let node: AudioNode = src;
    if (v.lowpassHz) {
      const f = ctx.createBiquadFilter();
      f.type = 'lowpass';
      f.frequency.value = v.lowpassHz;
      f.Q.value = 20 * Math.log10(Math.max(v.q, Q_MIN));   // Web Audio wants dB here, the box's Q is a plain ratio
      node.connect(f);
      node = f;
    }
    if (v.bandpassHz) {
      const f = ctx.createBiquadFilter();
      f.type = 'bandpass';
      f.frequency.value = v.bandpassHz;
      f.Q.value = Math.max(v.q, Q_MIN);                  // a band-pass Q is a plain ratio in Web Audio too
      node.connect(f);
      node = f;
    }
    node.connect(env);
    env.connect(synth);
    src.onended = () => env.disconnect();
    src.start(t);
    src.stop(t + v.attack + v.decay + 0.05);
    this.rings.push({
      start: t, attack: v.attack, decay: v.decay, letGo: false, fall: null, name, choke, env, stop: (at) => src.stop(at),
    });
  }

  /** A recording plays dry: no drive, lo-fi or echo, only the box volume. The box has one player for recordings, so a
   *  new one cuts the last one. */
  private playClip(wav: Uint8Array, volume: number, t: number) {
    const { ctx, volume: boxVolume } = this.parts!;
    const buffer = this.bufferOf(wav);
    if (!buffer) return;               // not a WAV the box can play
    const src = ctx.createBufferSource();
    const gain = ctx.createGain();
    const mine: LiveClip = { start: t, end: Infinity, src, gain };
    gain.gain.value = volume;
    src.buffer = buffer;
    src.connect(gain).connect(boxVolume);
    src.onended = () => {
      gain.disconnect();
      this.clips = this.clips.filter((clip) => clip !== mine);
    };
    src.start(t);
    // A beat step comes early and waits its turn. A pad hit in that time plays until the step does, as on the box.
    for (const clip of this.clips) {
      if (clip.start <= t) cutClip(clip, t);
      else cutClip(mine, clip.start);
    }
    this.clips.push(mine);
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
