// The virtual box: plays sound recipes through the Chromebook speaker with Web Audio, so teammates can work
// without the hardware. A close preview of the box's synthio voice, not an exact match (the UI says so).
import type { Layer, SoundRecipe } from '../project/types';

export interface VoicePlan {
  type: OscillatorType | 'noise';
  startHz: number;
  endHz: number;
  dropSeconds: number;
  attack: number;
  decay: number;
  gain: number;
  lowpassHz: number | null;
  q: number;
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
    lowpassHz: r.tone_hz ? r.tone_hz : r.wave === 'noise' ? Math.min(r.pitch * 1.5, 18000) : null,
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
    lowpassHz: l.wave === 'noise' ? Math.min(l.pitch * 1.5, 18000) : null, q: 0.7,
  };
}

/** How a sound the pretend box played is heard: when, how loud, and what it cuts off. */
export interface Hit {
  name?: string;                       // a sound cuts its own last hit, like on the box
  at?: number;                         // ms from now; a beat step arrives a little early and waits its turn
  volume?: number;                     // the box volume, 0..1
  echo?: { mix: number; seconds: number; feedback: number };
  clip?: Uint8Array;                   // the WAV, for a recorded sound
}

const MASTER = 0.35;
const MAX_FEEDBACK = 0.9;

export class VirtualBox {
  private ctx: AudioContext | null = null;
  private master: GainNode | null = null;
  private noise: AudioBuffer | null = null;
  private delay: DelayNode | null = null;
  private wet: GainNode | null = null;
  private back: GainNode | null = null;
  private ringing = new Map<string, { out: GainNode; choke: string | null }>();

  private ensure(): AudioContext {
    if (!this.ctx) {
      this.ctx = new AudioContext();
      this.master = this.ctx.createGain();
      this.master.gain.value = MASTER;
      this.master.connect(this.ctx.destination);
      this.delay = this.ctx.createDelay(2);
      this.wet = this.ctx.createGain();
      this.back = this.ctx.createGain();
      this.wet.gain.value = 0;
      this.delay.connect(this.wet).connect(this.master);
      this.delay.connect(this.back).connect(this.delay);
      const len = this.ctx.sampleRate;
      this.noise = this.ctx.createBuffer(1, len, this.ctx.sampleRate);
      const data = this.noise.getChannelData(0);
      for (let i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
    }
    return this.ctx;
  }

  /** Chrome lets a page make sound only after a click, so the click that starts the virtual box calls this. */
  unlock() {
    try {
      void this.ensure().resume();
    } catch {
      /* no audio here: the rest still works */
    }
  }

  play(recipe: SoundRecipe, hit: Hit = {}) {
    const ctx = this.ensure();
    if (ctx.state === 'suspended') void ctx.resume();
    const t = ctx.currentTime + Math.max(0.005, (hit.at ?? 0) / 1000);
    const out = ctx.createGain();
    out.gain.value = hit.volume ?? 1;
    out.connect(this.master!);
    if (hit.echo) this.setEcho(hit.echo, t);
    out.connect(this.delay!);
    if (hit.name) this.cut(hit.name, recipe.choke ?? null, t, out);
    if (recipe.wave === 'clip') {
      if (hit.clip) void this.playClip(hit.clip, recipe.volume, out, t);
      return;
    }
    let ends = t;
    for (const v of planVoices(recipe)) {
      ends = Math.max(ends, t + v.attack + v.decay + 0.05);
      this.voice(ctx, v, out, t);
    }
    setTimeout(() => out.disconnect(), (ends - ctx.currentTime) * 1000 + 200);
  }

  private setEcho(echo: NonNullable<Hit['echo']>, t: number) {
    this.wet!.gain.setValueAtTime(echo.mix, t);
    this.back!.gain.setValueAtTime(Math.min(MAX_FEEDBACK, echo.feedback), t);
    this.delay!.delayTime.setValueAtTime(Math.min(2, echo.seconds), t);
  }

  /** The last hit of this sound, and any sound in its choke group, stops as this one starts. */
  private cut(name: string, choke: string | null, t: number, out: GainNode) {
    for (const [other, ring] of this.ringing) {
      if (other !== name && !(choke && ring.choke === choke)) continue;
      ring.out.gain.cancelScheduledValues(t);
      ring.out.gain.setTargetAtTime(0, t, 0.004);
      this.ringing.delete(other);
    }
    this.ringing.set(name, { out, choke });
  }

  private async playClip(wav: Uint8Array, volume: number, out: GainNode, t: number) {
    try {
      const buffer = await this.ensure().decodeAudioData(wav.slice().buffer);
      const src = this.ctx!.createBufferSource();
      const gain = this.ctx!.createGain();
      gain.gain.value = volume;
      src.buffer = buffer;
      src.connect(gain).connect(out);
      src.onended = () => out.disconnect();
      src.start(Math.max(t, this.ctx!.currentTime));
    } catch {
      out.disconnect();                // not a WAV this browser can read
    }
  }

  private voice(ctx: AudioContext, v: VoicePlan, out: AudioNode, t: number) {
    const env = ctx.createGain();
    env.gain.setValueAtTime(0, t);
    env.gain.linearRampToValueAtTime(v.gain, t + v.attack);
    env.gain.linearRampToValueAtTime(0, t + v.attack + v.decay);
    let src: AudioScheduledSourceNode;
    if (v.type === 'noise') {
      const n = ctx.createBufferSource();
      n.buffer = this.noise;
      n.loop = true;
      src = n;
    } else {
      const o = ctx.createOscillator();
      o.type = v.type;
      o.frequency.setValueAtTime(v.startHz, t);
      if (v.dropSeconds > 0) o.frequency.exponentialRampToValueAtTime(v.endHz, t + v.dropSeconds);
      src = o;
    }
    let node: AudioNode = src;
    if (v.lowpassHz) {
      const f = ctx.createBiquadFilter();
      f.type = 'lowpass';
      f.frequency.value = v.lowpassHz;
      f.Q.value = v.q;
      node.connect(f);
      node = f;
    }
    node.connect(env);
    env.connect(out);
    src.start(t);
    src.stop(t + v.attack + v.decay + 0.05);
  }
}
