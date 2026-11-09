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

export class VirtualBox {
  private ctx: AudioContext | null = null;
  private master: GainNode | null = null;
  private noise: AudioBuffer | null = null;

  private ensure(): AudioContext {
    if (!this.ctx) {
      this.ctx = new AudioContext();
      this.master = this.ctx.createGain();
      this.master.gain.value = 0.35;
      this.master.connect(this.ctx.destination);
      const len = this.ctx.sampleRate;
      this.noise = this.ctx.createBuffer(1, len, this.ctx.sampleRate);
      const data = this.noise.getChannelData(0);
      for (let i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
    }
    return this.ctx;
  }

  play(recipe: SoundRecipe) {
    const ctx = this.ensure();
    const t = ctx.currentTime + 0.005;
    for (const v of planVoices(recipe)) {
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
      env.connect(this.master!);
      src.start(t);
      src.stop(t + v.attack + v.decay + 0.05);
    }
  }
}
