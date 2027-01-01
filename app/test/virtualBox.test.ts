import { describe, expect, it } from 'vitest';
import { loudCurve, MAX_NOTES } from '../src/audio/effects';
import {
  BAND_TOPS, bandOf, bandSeries, harmonicsIn, HOLD_SAFETY, letGo, MAX_HELD, noteToReplace, planKit, planVoices, RELEASE, ringEnd,
  ringLevel, POLY_NOTES, VirtualBox, type Ring,
} from '../src/audio/virtualBox';
import { EXTRA_WAVES, extraSeries, extraShape, wobbleHz, type SynthRecipe } from '../src/audio/synthParts';
import { encodeWav } from '../src/audio/wav';
import { readKit } from '../src/project/soundRecipe';
import type { SoundRecipe } from '../src/project/types';
import { KIT_JSON } from './kitFixture';

const T60 = 3 * Math.LN10;

const ring = (over: Partial<Ring> = {}): Ring => ({ start: 1, attack: 0.1, decay: 0.4, letGo: false, fall: null, ...over });

describe('a ringing note', () => {
  it('rises over its attack, then falls exponentially: decay is the time to fall 60 dB, like the box', () => {
    expect(ringLevel(ring(), 0.5)).toBe(0);
    expect(ringLevel(ring(), 1.05)).toBeCloseTo(0.5, 9);
    expect(ringLevel(ring(), 1.1 + 0.4 / 3)).toBeCloseTo(0.1, 6);             // -20 dB a third of the way
    expect(ringLevel(ring(), 1.1 + 0.4 - 1e-9)).toBeCloseTo(0.001, 6);         // -60 dB at the end
    expect(ringLevel(ring(), 9)).toBe(0);
    expect(ringEnd(ring())).toBeCloseTo(1.5, 9);
  });
  it('is let go over 20 ms by a re-hit or a choke, from where it is', () => {
    const r = ring();
    const at = ringLevel(r, 1.2);
    letGo(r, 1.2);
    expect(r.letGo).toBe(true);
    expect(ringLevel(r, 1.2 + RELEASE / 2)).toBeCloseTo(at / 2, 9);
    expect(ringEnd(r)).toBeCloseTo(1.2 + RELEASE, 9);
    letGo(r, 1.21);                                            // a second let go changes nothing
    expect(ringEnd(r)).toBeCloseTo(1.2 + RELEASE, 9);
  });
  it('falls from where it is when it is let go during its attack', () => {
    const r = ring();
    letGo(r, 1.05);
    expect(ringLevel(r, 1.05)).toBeCloseTo(0.5, 9);
    expect(ringLevel(r, 1.06)).toBeCloseTo(0.25, 9);
    expect(ringEnd(r)).toBeCloseTo(1.07, 9);
  });
  it('a note that has not started yet still plays', () => {
    const r = ring();
    letGo(r, 0.9);
    expect(ringLevel(r, 1.1)).toBeCloseTo(1, 9);
  });
  it('gives up its place only once it was let go, quietest first', () => {
    const loud = ring({ letGo: true, start: 1 });
    const quiet = ring({ letGo: true, start: 0.8 });
    expect(noteToReplace([ring(), loud, quiet], 1.2)).toBe(quiet);
    expect(noteToReplace([ring(), ring()], 1.2)).toBeNull();
  });
});

/** Just enough Web Audio to see what is scheduled. Every node remembers what it was connected to. */
function fakeContext() {
  const sources: FakeNode[] = [];
  const nodes: FakeNode[] = [];
  type Event = { kind: 'set' | 'ramp' | 'target'; t: number; v: number; tc: number };
  /** Keeps its calls, and works out its value at any time by the rules of Web Audio. */
  class FakeParam {
    calls: [string, ...number[]][] = [];
    private events: Event[] = [];
    constructor(private first = 0) {}
    set value(v: number) { this.add({ kind: 'set', t: context.currentTime, v, tc: 0 }); }
    setValueAtTime(v: number, t: number) { this.calls.push(['set', v, t]); this.add({ kind: 'set', t, v, tc: 0 }); }
    linearRampToValueAtTime(v: number, t: number) { this.calls.push(['ramp', v, t]); this.add({ kind: 'ramp', t, v, tc: 0 }); }
    exponentialRampToValueAtTime(v: number, t: number) { this.calls.push(['exp', v, t]); }
    setTargetAtTime(v: number, t: number, tc: number) { this.calls.push(['target', v, t]); this.add({ kind: 'target', t, v, tc }); }
    cancelScheduledValues(t: number) { this.calls.push(['cancel', t]); this.events = this.events.filter((e) => e.t < t); }
    cancelAndHoldAtTime(t: number) {
      this.calls.push(['hold', t]);
      const v = this.at(t);
      const next = this.events.find((e) => e.t > t);
      this.events = this.events.filter((e) => e.t <= t);
      if (next?.kind === 'ramp') this.add({ ...next, t, v });
      else if (this.events.at(-1)?.kind === 'target') this.add({ kind: 'set', t, v, tc: 0 });
    }
    private add(event: Event) { this.events = [...this.events, event].sort((a, b) => a.t - b.t); }
    at(t: number): number {
      let from = this.first, since = 0;
      let target: Event | null = null;
      const now = (time: number) => (target ? target.v + (from - target.v) * Math.exp(-(time - since) / target.tc) : from);
      for (const e of this.events) {
        if (e.t > t) return e.kind === 'ramp' ? from + ((e.v - from) * (t - since)) / (e.t - since) : now(t);
        from = e.kind === 'target' ? now(e.t) : e.v;
        target = e.kind === 'target' ? e : null;
        since = e.t;
      }
      return now(t);
    }
  }
  class FakeNode {
    gain = new FakeParam(1);
    playbackRate = new FakeParam(1);
    frequency = new FakeParam();
    Q = new FakeParam();
    detune = new FakeParam();
    delayTime = new FakeParam();
    curve: Float32Array | null = null;
    buffer: unknown = null;
    to: FakeNode[] = [];
    started: number | null = null;
    stopped: number[] = [];
    onended: (() => void) | null = null;
    type = '';
    periodic: unknown = null;
    constructor(public kind: string) { nodes.push(this); }
    setPeriodicWave(w: unknown) { this.periodic = w; }
    connect(next: FakeNode | FakeParam) { if (next instanceof FakeNode) this.to.push(next); else this.params.push(next); return next; }
    params: FakeParam[] = [];             // the settings it drives (an LFO into a detune, a ring tone into a gain)
    disconnect() { this.to = []; }
    start(t: number) { this.started = t; }
    stop(t: number) { this.stopped.push(t); }
  }
  const source = (kind: string) => { const n = new FakeNode(kind); sources.push(n); return n; };
  const context = {
    currentTime: 0, sampleRate: 48000, state: 'running', destination: new FakeNode('speaker'),
    createGain: () => new FakeNode('gain'), createWaveShaper: () => new FakeNode('shaper'), createDelay: () => new FakeNode('delay'),
    createBiquadFilter: () => new FakeNode('filter'), createOscillator: () => source('osc'), createBufferSource: () => source('player'),
    createBuffer: (_c: number, length: number, rate: number) => ({ length, duration: length / rate, getChannelData: () => new Float32Array(length) }),
    resume: async () => undefined,
    createPeriodicWave: (real: Float32Array, imag: Float32Array) => ({ real, imag }),
  };
  const reaches = (from: FakeNode, kind: string, seen = new Set<FakeNode>()): boolean => {
    if (from.kind === kind) return true;
    if (seen.has(from)) return false;
    seen.add(from);
    return from.to.some((next) => reaches(next, kind, seen));
  };
  const loads: string[] = [];
  const kit = readKit(KIT_JSON);
  // Every drum's preview is half a second (11,025 samples at the box's rate); "cymbal" has none.
  const load = async (drum: string) => { loads.push(drum); return drum === 'cymbal' ? null : encodeWav(new Float32Array(11025).fill(0.1)); };
  return { context, sources, nodes, reaches, loads, box: new VirtualBox(() => context as unknown as AudioContext, load, kit) };
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

const tone: SoundRecipe = { wave: 'sine', pitch: 220, decay_ms: 400, volume: 0.8 };
const clipSound: SoundRecipe = { wave: 'clip', pitch: 220, decay_ms: 1000, volume: 0.5, clip: 'a.wav' };
const wav = encodeWav(new Float32Array(22050).fill(0.2));

describe('the virtual box', () => {
  it('lets the last hit go over 20 ms when the same sound is hit again', () => {
    const { box, sources, context } = fakeContext();
    box.play(tone, { name: 'a' });
    expect(sources[0].stopped).toEqual([0.4 + 0.005 + 0.001 + 0.05]);   // its own end
    context.currentTime = 0.1;
    box.play(tone, { name: 'a' });
    expect(sources).toHaveLength(2);
    const level = (t: number) => sources[0].to[0].gain.at(t);
    const at = level(0.105);
    expect(level(0.115)).toBeCloseTo(at / 2, 6);
    expect(level(0.125)).toBeCloseTo(0, 6);
    expect(sources[0].stopped.at(-1)).toBeCloseTo(0.135, 6);
  });
  it('falls exponentially, with decay_ms as the time to fall 60 dB', () => {
    const { box, sources } = fakeContext();
    box.play(tone, { name: 'a' });
    const level = (t: number) => sources[0].to[0].gain.at(t);
    expect(level(0.006)).toBeCloseTo(0.8, 6);
    expect(level(0.006 + 0.4 / 3)).toBeCloseTo(0.08, 4);
    expect(level(0.406)).toBeCloseTo(0.0008, 5);
  });
  it('drops in pitch exponentially, most of the way in drop.ms', () => {
    const { box, sources } = fakeContext();
    box.play({ ...tone, pitch: 50, drop: { octaves: 2, ms: 50 } }, { name: 'a' });
    const hz = (t: number) => sources[0].frequency.at(t);
    expect(hz(0.005)).toBeCloseTo(200, 6);
    expect(hz(0.005 + 0.05 / 3)).toBeCloseTo(50 + 150 * Math.exp(-1), 4);   // one time constant is a third of the drop (sound.py drop_points)
    expect(hz(0.055)).toBeLessThan(57.5);                                    // 95 % of the way down at drop.ms
  });
  it('plays at most as many notes as the box, and makes room with one that was let go', () => {
    const { box, sources } = fakeContext();
    for (let i = 0; i < MAX_NOTES + 3; i++) box.play(tone, { name: `s${i}` });
    expect(sources).toHaveLength(MAX_NOTES);                  // nothing was let go, so the last three had no place
    box.play(tone, { name: 's0' });
    expect(sources).toHaveLength(MAX_NOTES + 1);
    expect(sources[0].stopped).toHaveLength(2);
  });
  it('a note hit again in its attack keeps rising until it is let go, then falls from there', () => {
    const { box, sources, context } = fakeContext();
    const swell: SoundRecipe = { ...tone, attack_ms: 200, decay_ms: 600 };
    box.play(swell, { name: 'a' });                            // starts at 0.005
    context.currentTime = 0.1;
    box.play(swell, { name: 'a', at: 40 });                    // so it is let go at 0.14
    const level = (t: number) => sources[0].to[0].gain.at(t);
    expect(level(0.1)).toBeCloseTo(0.8 * 0.475, 6);
    expect(level(0.12)).toBeCloseTo(0.8 * 0.575, 6);           // no hole before the new hit
    expect(level(0.14)).toBeCloseTo(0.8 * 0.675, 6);
    expect(level(0.15)).toBeCloseTo(0.8 * 0.675 / 2, 6);
    expect(level(0.16)).toBeCloseTo(0, 6);
  });
  it('a note that makes room for a new one fades from where it is', () => {
    const { box, sources, context } = fakeContext();
    const long = { ...tone, decay_ms: 2000 };
    for (let i = 0; i < MAX_NOTES; i++) box.play(long, { name: 'a' });
    context.currentTime = 0.3;
    box.play(long, { name: 'a', at: 40 });                     // all were let go and are as quiet as each other: the first makes room
    const level = (t: number) => sources[0].to[0].gain.at(t);
    const before = level(0.3);
    expect(before).toBeGreaterThan(0.1);
    for (let t = 0.3; t < 0.4; t += 0.001) expect(level(t)).toBeLessThanOrEqual(before + 1e-9);
    expect(level(0.34)).toBeCloseTo(0.8 * Math.exp((-T60 * 0.334) / 2), 6);
    expect(level(0.356)).toBeLessThan(0.001);
  });
  it('a note that makes room before it ever starts stays silent', () => {
    const { box, sources, context } = fakeContext();
    for (let i = 0; i < MAX_NOTES; i++) box.play(tone, { name: 'a', at: 40 });
    context.currentTime = 0.001;
    box.play(tone, { name: 'a' });
    const cut = sources.find((s) => s.stopped.length === 2)!;
    for (let t = 0; t < 0.04; t += 0.001) expect(cut.to[0].gain.at(t)).toBe(0);
  });
  it('sends notes through the effects, and recordings only through the volume', () => {
    const { box, sources, reaches } = fakeContext();
    box.play(tone, { name: 'a' });
    box.play(clipSound, { name: 'b', clip: wav });
    expect(reaches(sources[0], 'shaper')).toBe(true);
    expect(reaches(sources[0], 'delay')).toBe(true);
    expect(reaches(sources[1], 'speaker')).toBe(true);
    expect(reaches(sources[1], 'delay')).toBe(false);
    // The only curve on a recording's way out is the loud stage's soft clip, which every sound goes through last
    const shapers: (typeof sources)[number][] = [];
    for (let node = sources[1].to[0]; node.kind !== 'speaker'; node = node.to[0]) if (node.kind === 'shaper') shapers.push(node);
    expect(shapers).toHaveLength(1);
    expect(shapers[0].curve).toEqual(loudCurve());
  });
  it('starts a recording again when it is hit again', () => {
    const { box, sources, context } = fakeContext();
    box.play(clipSound, { name: 'a', clip: wav });
    context.currentTime = 0.5;
    box.play(clipSound, { name: 'b', clip: wav });
    expect(sources[0].stopped[0]).toBeLessThan(0.53);
    expect(sources[1].started).toBeCloseTo(0.505, 6);
    expect(sources[1].stopped).toEqual([]);
  });
  it('plays four recordings at once, and a fifth takes the place of the first', () => {
    const { box, sources, context } = fakeContext();
    const wavs = [0, 1, 2, 3, 4].map(() => wav.slice());
    wavs.forEach((clip, i) => {
      context.currentTime = i * 0.1;
      box.play(clipSound, { name: `slot${i}`, clip });
    });
    expect(sources).toHaveLength(5);
    expect(sources[0].stopped[0]).toBeLessThan(0.43);
    expect(sources.slice(1).map((s) => s.stopped)).toEqual([[], [], [], []]);
  });
  it('stops a recording by its name, and leaves the others and a waiting beat step', () => {
    const { box, sources, context } = fakeContext();
    box.play(clipSound, { name: 'slot1', clip: wav });
    box.play(clipSound, { name: 'slot2', clip: wav.slice() });
    context.currentTime = 0.1;
    box.play(clipSound, { name: 'slot3', clip: wav.slice(), at: 40 });
    box.stop('slot1');
    box.stop('slot3');
    expect(sources[0].stopped[0]).toBeLessThan(0.13);
    expect(sources[1].stopped).toEqual([]);
    expect(sources[2].stopped).toEqual([]);
  });
  it('cancels an immediate recording stopped before its audio starts', () => {
    const { box, sources } = fakeContext();
    box.play(clipSound, { name: 'slot', clip: wav });
    box.stop('slot');
    expect(sources[0].stopped).toEqual([0]);
  });
  it('does not count a recording that ends before a scheduled beat step', () => {
    const { box, sources, context } = fakeContext();
    const short = encodeWav(new Float32Array(2205).fill(0.2));
    box.play(clipSound, { name: 'short', clip: short });
    for (let i = 0; i < 3; i++) box.play(clipSound, { name: `slot${i}`, clip: wav.slice() });
    context.currentTime = 0.05;
    box.play(clipSound, { name: 'beat', clip: wav.slice(), at: 100 });
    expect(sources.map((source) => source.stopped)).toEqual([[], [], [], [], []]);
  });
  it('never lets five ring, when a pad is hit while a beat step waits its turn', () => {
    const { box, sources, context } = fakeContext();
    const wavs = [0, 1, 2, 3, 4, 5].map(() => wav.slice());
    [0, 1, 2, 3].forEach((i) => {
      context.currentTime = i * 0.1;
      box.play(clipSound, { name: `slot${i}`, clip: wavs[i] });
    });
    context.currentTime = 0.4;
    box.play(clipSound, { name: 'beat', clip: wavs[4], at: 40 });
    context.currentTime = 0.408;
    box.play(clipSound, { name: 'pad', clip: wavs[5] });
    // the pad comes first and takes slot 0's player, then the step takes slot 1's
    expect(sources[0].stopped.at(-1)).toBeLessThan(0.44);
    expect(sources[1].stopped).toHaveLength(1);
    expect(sources[1].stopped[0]).toBeGreaterThan(0.44);
    expect(sources.slice(2).map((s) => s.stopped)).toEqual([[], [], [], []]);
  });
  it('lets a beat step take over from a pad, when the pad comes while the step waits its turn', () => {
    const { box, sources, context } = fakeContext();
    box.play(clipSound, { name: 'a', clip: wav });
    context.currentTime = 0.1;
    box.play(clipSound, { name: 'beat', clip: wav, at: 40 });
    context.currentTime = 0.108;
    box.play(clipSound, { name: 'pad', clip: wav });
    const [first, beat, pad] = sources;
    expect(first.stopped.at(-1)).toBeLessThan(0.13);          // cut by the pad, not by the later step
    expect(beat.stopped).toEqual([]);
    expect(pad.started).toBeCloseTo(0.113, 6);
    expect(pad.stopped.at(-1)).toBeCloseTo(0.156, 6);
    context.currentTime = 0.15;
    box.play(clipSound, { name: 'last', clip: wav });
    expect(pad.stopped.at(-1)).toBeCloseTo(0.156, 6);         // already cut: a later cut does not stretch it
    expect(beat.stopped.at(-1)).toBeLessThan(0.18);
  });
  it('plays nothing for a recording it can not read, and lets the last one ring', () => {
    const { box, sources } = fakeContext();
    box.play(clipSound, { name: 'a', clip: wav });
    box.play(clipSound, { name: 'b', clip: new Uint8Array(60) });
    box.play(clipSound, { name: 'c' });
    expect(sources).toHaveLength(1);
    expect(sources[0].stopped).toEqual([]);
  });
  it('changes the effects of notes already ringing, at once and only when they change', () => {
    const { box, nodes, context } = fakeContext();
    const shapers = () => nodes.filter((n) => n.kind === 'shaper').length;
    box.play(tone, { name: 'a', dirt: { drive: 0, crush: 0 }, echo: { mix: 0, seconds: 0.25, feedback: 0.3 }, volume: 0.6 });
    const before = shapers();
    const delay = nodes.find((n) => n.kind === 'delay')!;       // the loop's own delay: one 128-sample block short
    context.currentTime = 1;
    box.play(tone, { name: 'a', dirt: { drive: 0, crush: 0 }, echo: { mix: 0, seconds: 0.25, feedback: 0.3 }, volume: 0.6 });
    expect(shapers()).toBe(before);
    // A beat step that is due later must not hold its settings back: a newer pad could be undone by them.
    box.play(tone, { name: 'a', at: 40, dirt: { drive: 0.6, crush: 0 }, echo: { mix: 0.4, seconds: 0.4, feedback: 0.3 }, volume: 0.6 });
    expect(shapers()).toBe(before + 1);
    const faded = nodes.filter((n) => n.gain.calls.some((c) => c[0] === 'target' && c[2] === 1 && c[1] === 0));
    expect(faded.length).toBeGreaterThan(0);                  // the old curve fades out, it is not switched
    const jump = delay.delayTime.calls.at(-1)!;
    expect(jump[1]).toBeCloseTo(0.4 - 128 / 48000, 4);
    expect(jump[2]).toBeGreaterThan(1);                       // after the echo has gone quiet
  });
  it('gives the filter the same peak as the box, in the unit Web Audio wants', () => {
    const { box, nodes } = fakeContext();
    box.play({ ...tone, tone_hz: 2000, resonance: 5 }, { name: 'a' });
    expect(nodes.find((n) => n.kind === 'filter')!.Q.at(0)).toBeCloseTo(13.98, 2);
  });
  it('plays a sound from the page at full volume with no effects, whatever the box was set to', () => {
    const { box, sources, nodes, context, reaches } = fakeContext();
    box.play(tone, { name: 'a', dirt: { drive: 0.5, crush: 0 }, echo: { mix: 0.4, seconds: 0.4, feedback: 0.3 }, volume: 0 });
    const boxNodes = new Set(nodes);
    context.currentTime = 1;
    box.play(tone, { name: 'b' });
    box.play(clipSound, { name: 'c', clip: wav });
    for (const source of sources.slice(1)) {
      let node = source.to[0];
      const path = [];
      for (; node.kind !== 'speaker'; node = node.to[0]) path.push(node);
      expect(path.some((n) => boxNodes.has(n))).toBe(false);   // none of the box's own volume or effects is on the way
      expect(path.slice(1).map((n) => n.gain.at(2)).every((v) => v > 0)).toBe(true);
      expect(reaches(source, 'speaker')).toBe(true);
    }
  });
  it('leaves settings alone when a sound is played from the page', () => {
    const { box, nodes } = fakeContext();
    box.play(tone, { name: 'a', dirt: { drive: 0.5, crush: 0 }, echo: { mix: 0.4, seconds: 0.4, feedback: 0.3 }, volume: 0.6 });
    const before = nodes.map((n) => n.gain.calls.length).reduce((a, b) => a + b, 0);
    box.play(tone, { name: 'b' });
    expect(nodes.map((n) => n.gain.calls.length).reduce((a, b) => a + b, 0)).toBe(before + 3);   // only its own envelope
  });
});

const kick: SoundRecipe = { wave: 'kit', kit: 'kick', pitch: 50, decay_ms: 500, volume: 0.9 };
const hat = (name: 'hat_closed' | 'hat_open'): SoundRecipe => ({ wave: 'kit', kit: name, pitch: 8000, decay_ms: 1000, volume: 1, choke: 'hats' });

describe('a kit drum on the virtual box', () => {
  it('plans pitch as a speed, volume as a gain, a shorter LENGTH as a cut, and tone as a low-pass', () => {
    const kit = readKit(KIT_JSON);
    expect(planKit(kick, kit)).toEqual({ drum: 'kick', rate: 1, gain: 0.9, cutAt: null, lowpassHz: null });
    expect(planKit({ ...kick, pitch: 75, decay_ms: 200, tone_hz: 2000 }, kit)).toEqual({ drum: 'kick', rate: 1.5, gain: 0.9, cutAt: 0.2, lowpassHz: 2000 });
    expect(planKit({ ...kick, pitch: 1000 }, kit)!.rate).toBe(2);                  // at most an octave up
    expect(planKit({ ...kick, pitch: 1 }, kit)!.rate).toBe(0.5);                   // and down
    expect(planKit({ ...kick, decay_ms: 9000 }, kit)!.cutAt).toBeNull();          // longer plays as made
    expect(planKit({ ...kick, tone_hz: 20000 }, kit)!.lowpassHz).toBe(9700);
    expect(planKit({ ...kick, kit: 'banjo' }, kit)).toBeNull();
  });

  it('plays the drum\'s preview at its speed and volume, through the effects', async () => {
    const { box, sources, loads, reaches } = fakeContext();
    box.play(kick, { name: 'a' });
    await settle();
    expect(loads).toEqual(['kick']);
    expect(sources).toHaveLength(1);
    const [drum] = sources;
    expect(drum.kind).toBe('player');
    expect(drum.playbackRate.at(1)).toBe(1);
    expect(drum.to[0].gain.at(0.1)).toBeCloseTo(0.9, 9);
    expect(reaches(drum, 'shaper')).toBe(true);
    expect(drum.stopped.at(-1)).toBeCloseTo(0.005 + 0.5 + 0.01, 6);
    box.play({ ...kick, pitch: 100 }, { name: 'b' });
    expect(sources[1].playbackRate.at(1)).toBe(2);
    expect(sources[1].stopped.at(-1)).toBeCloseTo(0.005 + 0.25 + 0.01, 6);   // twice as fast is half as long
    expect(loads).toEqual(['kick']);                                            // loaded once
  });

  it('cuts a drum off at LENGTH with a 20 ms fall, and darkens it with tone', async () => {
    const { box, sources, nodes } = fakeContext();
    box.play({ ...kick, decay_ms: 100, tone_hz: 3000 }, { name: 'a' });
    await settle();
    const level = (t: number) => sources[0].to[0].gain.at(t);
    expect(level(0.1)).toBeCloseTo(0.9, 9);
    expect(level(0.105 + RELEASE / 2)).toBeCloseTo(0.45, 6);
    expect(level(0.105 + RELEASE)).toBeCloseTo(0, 9);
    const filter = nodes.find((n) => n.kind === 'filter')!;
    expect(filter.frequency.at(0)).toBe(3000);
    expect(filter.Q.at(0)).toBeCloseTo(20 * Math.log10(0.7), 6);
  });

  it('a hat cuts the other hat off over 20 ms, and a re-hit cuts its own last hit', async () => {
    const { box, sources, context } = fakeContext();
    box.play(hat('hat_open'), { name: 'hat_open' });
    await settle();
    context.currentTime = 0.1;
    box.play(hat('hat_closed'), { name: 'hat_closed' });
    await settle();
    const open = (t: number) => sources[0].to[0].gain.at(t);
    expect(open(0.104)).toBeCloseTo(1, 9);
    expect(open(0.105 + RELEASE)).toBeCloseTo(0, 9);
    expect(sources[0].stopped.at(-1)).toBeCloseTo(0.105 + RELEASE + 0.01, 6);
    context.currentTime = 0.2;
    box.play(hat('hat_closed'), { name: 'hat_closed' });
    expect(sources[1].to[0].gain.at(0.205 + RELEASE)).toBeCloseTo(0, 9);
    expect(sources[2].to[0].gain.at(0.3)).toBeCloseTo(1, 9);                    // the new hit plays on
  });

  it('a drum with no preview, or one the kit does not have, is silent and breaks nothing', async () => {
    const { box, sources } = fakeContext();
    box.play({ ...kick, kit: 'cymbal' }, { name: 'a' });
    box.play({ ...kick, kit: 'banjo' }, { name: 'b' });
    await settle();
    box.play({ ...kick, kit: 'cymbal' }, { name: 'a' });
    expect(sources).toHaveLength(0);
    box.play(tone, { name: 'c' });
    expect(sources).toHaveLength(1);
  });

  it('starts loading every drum when the box is unlocked, so the first hit is on time', async () => {
    const { box, loads } = fakeContext();
    box.unlock();
    await settle();
    expect(loads.sort()).toEqual(Object.keys(KIT_JSON.voices).sort());
  });
});

describe('band-limited waves, as on the box (lib/box/notes.py)', () => {
  it('picks the band from the pitch a note lands on, and a sine above the last one', () => {
    expect(bandOf(55)).toBe(0);
    expect(bandOf(110)).toBe(0);
    expect(bandOf(111)).toBe(1);
    expect(bandOf(3520)).toBe(5);
    expect(bandOf(4000)).toBe(5);
    expect(bandOf(4401)).toBe(BAND_TOPS.length);
  });

  it('keeps every harmonic of a band under 9 kHz', () => {
    expect(BAND_TOPS.map((_, b) => harmonicsIn(b))).toEqual([81, 40, 20, 10, 5, 2]);
    for (let b = 0; b < BAND_TOPS.length; b++) expect(harmonicsIn(b) * BAND_TOPS[b]).toBeLessThanOrEqual(9000);
  });

  it('a square has only odd harmonics, a saw all of them, the pulse its own cosines', () => {
    const square = bandSeries('square', 3);
    expect(square.imag.length).toBe(11);
    expect([...square.imag].filter((_, k) => k % 2 === 0).every((x) => x === 0)).toBe(true);
    expect(square.imag[1]).toBeGreaterThan(square.imag[3]);
    const saw = bandSeries('saw', 3);
    expect([...saw.imag].slice(1).every((x) => x > 0)).toBe(true);
    const pulse = bandSeries('pulse', 0);
    expect(pulse.real[4]).toBeCloseTo(0, 9);                  // a 25% pulse has no 4th harmonic
    expect(pulse.real[1]).toBeGreaterThan(0);
  });

  it('plans saw, square and pulse from the band of the target pitch, even through a drop or a rise', () => {
    const [zap] = planVoices({ wave: 'square', pitch: 523.25, drop: { octaves: 3, ms: 120 }, decay_ms: 200, volume: 0.4 });
    expect([zap.wave, zap.band, zap.startHz]).toEqual(['square', 3, 523.25 * 8]);
    const [rise] = planVoices({ wave: 'saw', pitch: 523.25, drop: { octaves: -3, ms: 2000 }, decay_ms: 2500, volume: 0.4 });
    expect([rise.band, rise.startHz, rise.endHz]).toEqual([3, 523.25 / 8, 523.25]);
    const [high] = planVoices({ wave: 'pulse', pitch: 5000, decay_ms: 200, volume: 0.4 });
    expect([high.wave, high.type, high.band]).toEqual(['sine', 'sine', null]);
    const [chip] = planVoices({ wave: 'pulse', pitch: 100, note: 'C5', decay_ms: 200, volume: 0.4 });
    expect([chip.endHz, chip.band, chip.type]).toEqual([523.25, 3, 'square']);
  });

  it('plays the band table where there is one', () => {
    const { box, sources } = fakeContext();
    box.play({ wave: 'saw', pitch: 220, decay_ms: 200, volume: 0.5 }, { name: 'a' });
    expect((sources[0] as unknown as { periodic: { imag: Float32Array } }).periodic.imag.length).toBe(harmonicsIn(1) + 1);
  });
});

describe('filter mode and layer semis', () => {
  const saw: SoundRecipe = { wave: 'saw', pitch: 110, decay_ms: 300, tone_hz: 800, resonance: 1.5, volume: 0.6 };

  it('the tone filter keeps the lows, the highs or a band', () => {
    const low = planVoices(saw)[0];
    expect([low.lowpassHz, low.highpassHz, low.bandpassHz]).toEqual([800, null, null]);
    const high = planVoices({ ...saw, filter: 'high' })[0];
    expect([high.lowpassHz, high.highpassHz, high.bandpassHz]).toEqual([null, 800, null]);
    const band = planVoices({ ...saw, filter: 'band' })[0];
    expect([band.lowpassHz, band.highpassHz, band.bandpassHz]).toEqual([null, null, 800]);
    const noise = planVoices({ wave: 'noise', pitch: 3000, decay_ms: 100, volume: 0.5, filter: 'high' })[0];
    expect(noise.bandpassHz).toBe(3000);                     // tone off: noise keeps its band at its pitch
  });

  it('puts a high-pass filter on the note', () => {
    const { box, nodes } = fakeContext();
    box.play({ ...saw, filter: 'high' }, { name: 'a' });
    const f = nodes.filter((n) => n.kind === 'filter');
    expect(f).toHaveLength(1);
    expect(f[0].type).toBe('highpass');
    expect(f[0].frequency.at(0)).toBe(800);
  });

  it('a layer with semis follows the note, so a new note keeps it in tune', () => {
    const layered: SoundRecipe = { ...saw, note: 'A2', layer: { wave: 'sine', pitch: 220, semis: 12, decay_ms: 200, volume: 0.3 } };
    expect(planVoices(layered)[1].endHz).toBeCloseTo(220, 6);
    expect(planVoices({ ...layered, note: 'E2' })[1].endHz).toBeCloseTo(82.41 * 2, 6);
    expect(planVoices({ ...layered, layer: { ...layered.layer!, semis: undefined } })[1].endHz).toBe(220);
  });
});

describe('hold', () => {
  const pad: SoundRecipe = { wave: 'triangle', pitch: 220, attack_ms: 10, decay_ms: 500, volume: 0.5, hold: true, release_ms: 300 };

  it('a held ring stays at full level, then falls 60 dB over its release once let go', () => {
    const r: Ring = { start: 0, attack: 0.01, decay: 0.5, letGo: false, fall: null, hold: { until: 10, release: 0.3 } };
    expect(ringLevel(r, 0.005)).toBeCloseTo(0.5, 9);
    expect(ringLevel(r, 5)).toBe(1);
    letGo(r, 2);
    expect(ringLevel(r, 2)).toBeCloseTo(1, 9);
    expect(ringLevel(r, 2.1)).toBeCloseTo(Math.exp(-T60 / 3), 9);
    expect(ringEnd(r)).toBeCloseTo(2.3, 9);
  });

  it('plays while held, and lets go over release_ms when stopped', () => {
    const { box, sources, context } = fakeContext();
    box.play(pad, { name: 'pad', held: true });
    const level = (t: number) => sources[0].to[0].gain.at(t);
    expect(level(2)).toBeCloseTo(0.5, 6);                     // no decay while it is held
    context.currentTime = 2;
    box.stop('pad');
    expect(level(2 + 0.3 / T60)).toBeCloseTo(0.5 / Math.E, 4);
    expect(level(2.3)).toBeLessThan(0.0006);
    expect(sources[0].stopped.at(-1)).toBeCloseTo(2.31, 6);
  });

  it('a pad coming up lets go only the notes that pad holds', () => {
    const { box, sources, context } = fakeContext();
    box.play(pad, { name: 'pad', pad: 3 });
    box.play(pad, { name: 'other', pad: 4 });
    context.currentTime = 1;
    box.letGoPad(3);
    expect(sources[0].to[0].gain.at(1.5)).toBeLessThan(0.01);
    expect(sources[1].to[0].gain.at(1.5)).toBeCloseTo(0.5, 6);
  });

  it('with nothing holding it (code played it), it holds for decay_ms, then releases', () => {
    const { box, sources } = fakeContext();
    box.play(pad, { name: 'pad' });
    const level = (t: number) => sources[0].to[0].gain.at(t);
    expect(level(0.4)).toBeCloseTo(0.5, 6);
    expect(level(0.515 + 0.3)).toBeLessThan(0.001);
  });

  it('never holds longer than the safety cut', () => {
    const { box, sources } = fakeContext();
    box.play(pad, { name: 'pad', held: true });
    expect(sources[0].stopped[0]).toBeCloseTo(0.005 + 0.01 + HOLD_SAFETY + 0.3 + 0.05, 6);
    expect(sources[0].to[0].gain.at(HOLD_SAFETY + 0.5)).toBeLessThan(0.001);
  });

  it('stop leaves a note that does not hold to ring out', () => {
    const { box, sources, context } = fakeContext();
    box.play(tone, { name: 'a', held: true });
    context.currentTime = 0.1;
    box.stop('a');
    expect(sources[0].stopped).toHaveLength(1);
  });

  it(`at most ${MAX_HELD} held notes: one more lets the oldest go`, () => {
    const { box, sources, context } = fakeContext();
    for (let i = 0; i < MAX_HELD; i++) box.play(pad, { name: `p${i}`, held: true });
    context.currentTime = 1;
    box.play(pad, { name: 'one_more', held: true });
    expect(sources[0].stopped).toHaveLength(2);
    expect(sources[1].stopped).toHaveLength(1);
    expect(sources[0].to[0].gain.at(1.5)).toBeLessThan(0.01);
  });

  it('a re-hit of the same sound lets the held note go over its release', () => {
    const { box, sources, context } = fakeContext();
    box.play(pad, { name: 'pad', held: true });
    context.currentTime = 1;
    box.play(pad, { name: 'pad', held: true });
    expect(sources[0].to[0].gain.at(1.005 + 0.3 / T60)).toBeCloseTo(0.5 / Math.E, 4);
  });
});

describe('chords, unison, sweeps, wobbles, glides and the new waves (lib/box/sound.py, voicing.py)', () => {
  const saw: SynthRecipe = { wave: 'saw', pitch: 220, decay_ms: 400, volume: 0.8 };
  const ratio = (cents: number) => 2 ** (cents / 1200);

  it('a chord plays one note per chord tone, each at volume / their count', () => {
    const plans = planVoices({ ...saw, chord: 'min7' } as SoundRecipe);
    expect(plans).toHaveLength(4);
    plans.forEach((p, i) => expect(p.endHz).toBeCloseTo(220 * 2 ** ([0, 3, 7, 10][i] / 12), 6));
    expect(plans.map((p) => p.gain)).toEqual([0.2, 0.2, 0.2, 0.2]);
    expect(planVoices({ ...saw, chord: '5', voices: 3, detune_cents: 20 } as SoundRecipe)).toHaveLength(2);   // a chord plays 1 voice each
    const layered = planVoices({ ...saw, chord: 'maj', layer: { wave: 'sine', pitch: 110, decay_ms: 200, volume: 0.3 } } as SoundRecipe);
    expect(layered).toHaveLength(4);
    expect(layered[3].gain).toBe(0.3);                         // the layer keeps its own volume
    expect(planVoices({ wave: 'noise', pitch: 3000, decay_ms: 100, volume: 0.5, chord: 'maj' } as SoundRecipe)).toHaveLength(1);
  });

  it('unison copies sit detune_cents either side, sharing the volume', () => {
    const three = planVoices({ ...saw, voices: 3, detune_cents: 20 } as SoundRecipe);
    expect(three.map((p) => p.endHz / 220)).toEqual([ratio(-20), 1, ratio(20)].map((x) => expect.closeTo(x, 9)));
    expect(three[0].gain).toBeCloseTo(0.8 / 3, 9);
    const two = planVoices({ ...saw, voices: 2, detune_cents: 12 } as SoundRecipe);
    expect(two.map((p) => p.endHz / 220)).toEqual([ratio(-12), ratio(12)].map((x) => expect.closeTo(x, 9)));
    expect(two[1].gain).toBeCloseTo(0.4, 9);
    expect(planVoices({ ...saw, voices: 2, detune_cents: 0 } as SoundRecipe).map((p) => p.endHz)).toEqual([220, 220]);
  });

  it('a sweep starts the cutoff at tone x 2^octaves and falls to the tone over ms, inside 30..9700 Hz', () => {
    const [v] = planVoices({ ...saw, tone_hz: 1000, sweep: { octaves: 2, ms: 300 } } as SoundRecipe);
    expect(v.sweep).toEqual({ fromHz: 4000, toHz: 1000, seconds: 0.3 });
    expect(planVoices({ ...saw, tone_hz: 5000, sweep: { octaves: 2, ms: 300 } } as SoundRecipe)[0].sweep!.fromHz).toBe(9700);
    expect(planVoices({ ...saw, tone_hz: 100, sweep: { octaves: -4, ms: 300 } } as SoundRecipe)[0].sweep!.fromHz).toBe(30);
    expect(planVoices({ ...saw, sweep: { octaves: 2, ms: 300 } } as SoundRecipe)[0].sweep).toBeNull();   // tone off: no sweep

    const { box, nodes } = fakeContext();
    box.play({ ...saw, tone_hz: 1000, sweep: { octaves: 2, ms: 300 } } as SoundRecipe, { name: 'a', volume: 1 });
    const f = nodes.find((n) => n.kind === 'filter')!;
    expect(f.frequency.at(0.005)).toBeCloseTo(4000, 6);
    expect(f.frequency.at(0.005 + 0.1)).toBeCloseTo(1000 + 3000 * Math.exp(-1), 3);   // a time constant of ms / 3
    expect(f.frequency.at(5)).toBeCloseTo(1000, 3);
  });

  it('a wobble at "1/8" is 4 Hz at 120 BPM, and wins over a sweep', () => {
    const step = 60000 / 120 / 4;
    expect(wobbleHz('1/8', step)).toBeCloseTo(4, 9);
    expect(wobbleHz('1/8t', step)).toBeCloseTo(6, 9);
    expect(wobbleHz(2.5, step)).toBe(2.5);
    const recipe = { ...saw, tone_hz: 800, wobble: { rate: '1/8', octaves: 1.5 }, sweep: { octaves: 2, ms: 300 } } as SoundRecipe;
    const [v] = planVoices(recipe, { stepMs: step });
    expect(v.wobble).toEqual({ hz: 4, octaves: 1.5 });
    expect(v.sweep).toBeNull();
    expect(planVoices(recipe, { stepMs: 60000 / 90 / 4 })[0].wobble!.hz).toBeCloseTo(3, 9);   // follows the beat

    const { box, nodes, sources } = fakeContext();
    box.play(recipe, { name: 'a', volume: 1, stepMs: step });
    const f = nodes.find((n) => n.kind === 'filter')!;
    const depth = nodes.find((n) => n.params.includes(f.detune))!;
    expect(depth.gain.at(0)).toBe(1800);                       // 1.5 octaves, in cents
    expect(sources.find((s) => s.to.includes(depth))!.frequency.at(0)).toBe(4);
  });

  it('a glide starts at the last note while it still rings, and slides straight to the new one', () => {
    const glider = { ...saw, glide_ms: 200 } as SoundRecipe;
    expect(planVoices(glider, { glideFromHz: 110 })[0].glide).toEqual({ cents: -1200, seconds: 0.2 });
    expect(planVoices(glider)[0].glide).toBeNull();
    expect(planVoices({ ...saw } as SoundRecipe, { glideFromHz: 110 })[0].glide).toBeNull();   // no glide_ms: no glide

    const { box, sources, context } = fakeContext();
    box.play(glider, { name: 'g', volume: 1 });
    context.currentTime = 0.1;
    box.play({ ...glider, pitch: 440 }, { name: 'g', volume: 1, pitched: true });
    const second = sources[1];
    expect(second.frequency.at(0.2)).toBe(440);
    expect(second.detune.at(0.105)).toBeCloseTo(-1200, 6);     // starts at 220 Hz
    expect(second.detune.at(0.205)).toBeCloseTo(-600, 6);      // half way, in octaves
    expect(second.detune.at(0.305)).toBeCloseTo(0, 6);
    expect(sources[0].to[0].gain.at(0.125)).toBeCloseTo(0, 6);   // a gliding sound is mono: the last note is let go
    context.currentTime = 2;                                     // the last note has stopped ringing: no glide
    box.play(glider, { name: 'g', volume: 1, pitched: true });
    expect(sources[2].detune.calls).toEqual([]);
  });

  it('a vibrato wobbles the pitch, fading in after its delay', () => {
    const [v] = planVoices({ ...saw, vibrato: { rate_hz: 6, cents: 30, delay_ms: 400 } } as SoundRecipe);
    expect(v.vibrato).toEqual({ rateHz: 6, cents: 30, delay: 0.4, fadeIn: 0.15 });
    const { box, nodes, sources } = fakeContext();
    box.play({ ...saw, vibrato: { rate_hz: 6, cents: 30, delay_ms: 400 } } as SoundRecipe, { name: 'a', volume: 1 });
    const depth = nodes.find((n) => n.params.includes(sources[0].detune))!;
    expect(depth.gain.at(0.3)).toBe(0);
    expect(depth.gain.at(0.405 + 0.075)).toBeCloseTo(15, 6);
    expect(depth.gain.at(1)).toBeCloseTo(30, 6);
  });

  it('ring mod multiplies the note by a sine at ratio x pitch, skipped at 11 kHz and up', () => {
    expect(planVoices({ ...saw, ring_ratio: 1.5 } as SoundRecipe)[0].ringHz).toBeCloseTo(330, 9);
    expect(planVoices({ ...saw, pitch: 1000, ring_ratio: 11 } as SoundRecipe)[0].ringHz).toBeNull();
    expect(planVoices({ wave: 'noise', pitch: 3000, decay_ms: 100, volume: 0.5, ring_ratio: 2 } as SoundRecipe)[0].ringHz).toBeNull();
    const { box, nodes, sources } = fakeContext();
    box.play({ ...saw, ring_ratio: 2 } as SoundRecipe, { name: 'a', volume: 1 });
    const times = sources[0].to[0];
    expect(times.gain.at(0)).toBe(0);
    const tone = sources.find((s) => s !== sources[0] && s.frequency.at(0) === 440)!;
    expect(nodes.find((n) => n.params.includes(times.gain))).toBe(tone.to[0]);
    expect(tone.stopped).toEqual(sources[0].stopped);           // it ends with the note
  });

  it('the new waves are the box tables, played from a PeriodicWave', () => {
    for (const wave of EXTRA_WAVES) {
      const { real, imag } = extraSeries(wave);
      expect(Math.hypot(real[1], imag[1])).toBeGreaterThan(0.1);
    }
    const organ = extraSeries('organ').imag;
    expect([organ[1], organ[2], organ[3], organ[4]].map((x) => x / organ[1])).toEqual([1, 0.7, 0.5, 0.4].map((x) => expect.closeTo(x, 6)));
    const warm = extraSeries('warm').imag;
    expect(warm[3] / warm[1]).toBeCloseTo(0.125 / 1.125, 6);   // 1.5 sin - 0.5 sin^3 = 1.125 sin + 0.125 sin 3x
    expect(new Set(Array.from({ length: 512 }, (_, i) => extraShape('chip_tri', i))).size).toBe(16);
    expect(extraShape('pulse12', 0)).toBe(1);
    expect(Array.from({ length: 512 }, (_, i) => extraShape('pulse12', i)).reduce((a, b) => a + b)).toBeCloseTo(0, 9);   // no DC
    expect(Array.from({ length: 512 }, (_, i) => Math.abs(extraShape('dirty', i))).every((x) => x <= 1)).toBe(true);

    const { box, sources } = fakeContext();
    box.play({ ...saw, wave: 'organ' } as unknown as SoundRecipe, { name: 'a', volume: 1 });
    const [v] = planVoices({ ...saw, wave: 'organ' } as unknown as SoundRecipe);
    expect([v.wave, v.band, v.type]).toEqual(['organ', null, 'sine']);
    expect((sources[0] as unknown as { periodic: { imag: Float32Array } }).periodic.imag[2]).toBeCloseTo(organ[2], 9);
  });

  it(`code playing other notes lets them ring together, ${POLY_NOTES} at most; the same note cuts`, () => {
    const { box, sources, context } = fakeContext();
    const level = (i: number, t: number) => sources[i].to[0].gain.at(t);
    [220, 277, 330].forEach((pitch) => box.play({ ...saw, pitch }, { name: 'k', volume: 1, pitched: true }));
    expect([0, 1, 2].every((i) => level(i, 0.05) > 0.3)).toBe(true);           // all three ring
    context.currentTime = 0.02;
    box.play({ ...saw, pitch: 220 }, { name: 'k', volume: 1, pitched: true });   // the same note again: the first goes
    expect(level(0, 0.06)).toBeCloseTo(0, 6);
    expect(level(1, 0.06)).toBeGreaterThan(0.3);
    box.play({ ...saw, pitch: 392 }, { name: 'k', volume: 1, pitched: true });
    box.play({ ...saw, pitch: 440 }, { name: 'k', volume: 1, pitched: true });   // a 5th note: the oldest left goes
    expect(level(1, 0.06)).toBeCloseTo(0, 6);
    expect(level(2, 0.06)).toBeGreaterThan(0.3);
    context.currentTime = 0.04;
    box.play({ ...saw, pitch: 494 }, { name: 'k', volume: 1 });                    // not pitched: cuts them all
    expect([2, 3, 4, 5].map((i) => level(i, 0.07))).toEqual([0, 0, 0, 0]);
  });
});
