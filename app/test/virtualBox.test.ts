import { describe, expect, it } from 'vitest';
import { MAX_NOTES } from '../src/audio/effects';
import { letGo, noteToReplace, ringEnd, ringLevel, VirtualBox, type Ring } from '../src/audio/virtualBox';
import { encodeWav } from '../src/audio/wav';
import type { SoundRecipe } from '../src/project/types';

const ring = (over: Partial<Ring> = {}): Ring => ({ start: 1, attack: 0.1, decay: 0.4, letGo: false, fall: null, ...over });

describe('a ringing note', () => {
  it('rises over its attack and falls in a straight line, like the box envelope', () => {
    expect(ringLevel(ring(), 0.5)).toBe(0);
    expect(ringLevel(ring(), 1.05)).toBeCloseTo(0.5, 9);
    expect(ringLevel(ring(), 1.3)).toBeCloseTo(0.5, 9);
    expect(ringLevel(ring(), 9)).toBe(0);
    expect(ringEnd(ring())).toBeCloseTo(1.5, 9);
  });
  it('is not cut by a re-hit: the box lets go at the speed it was falling anyway', () => {
    const r = ring();
    letGo(r, 1.2);
    expect(ringLevel(r, 1.3)).toBeCloseTo(ringLevel(ring(), 1.3), 9);
    expect(ringEnd(r)).toBeCloseTo(1.5, 9);
    expect(r.letGo).toBe(true);
  });
  it('falls from where it is when it is let go during its attack', () => {
    const r = ring();
    letGo(r, 1.05);
    expect(ringLevel(r, 1.05)).toBeCloseTo(0.5, 9);
    expect(ringLevel(r, 1.15)).toBeCloseTo(0.25, 9);
    expect(ringEnd(r)).toBeCloseTo(1.25, 9);
    letGo(r, 1.1);                                             // a second let go changes nothing
    expect(ringEnd(r)).toBeCloseTo(1.25, 9);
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
  class FakeParam {
    calls: [string, ...number[]][] = [];
    constructor(public value = 0) {}
    setValueAtTime(v: number, t: number) { this.calls.push(['set', v, t]); this.value = v; }
    linearRampToValueAtTime(v: number, t: number) { this.calls.push(['ramp', v, t]); }
    exponentialRampToValueAtTime(v: number, t: number) { this.calls.push(['exp', v, t]); }
    setTargetAtTime(v: number, t: number) { this.calls.push(['target', v, t]); this.value = v; }
    cancelScheduledValues(t: number) { this.calls.push(['cancel', t]); }
  }
  class FakeNode {
    gain = new FakeParam(1);
    frequency = new FakeParam();
    Q = new FakeParam();
    delayTime = new FakeParam();
    curve: Float32Array | null = null;
    buffer: unknown = null;
    to: FakeNode[] = [];
    started: number | null = null;
    stopped: number[] = [];
    onended: (() => void) | null = null;
    constructor(public kind: string) { nodes.push(this); }
    connect(next: FakeNode) { this.to.push(next); return next; }
    disconnect() { this.to = []; }
    start(t: number) { this.started = t; }
    stop(t: number) { this.stopped.push(t); }
  }
  const source = (kind: string) => { const n = new FakeNode(kind); sources.push(n); return n; };
  const context = {
    currentTime: 0, sampleRate: 48000, state: 'running', destination: new FakeNode('speaker'),
    createGain: () => new FakeNode('gain'), createWaveShaper: () => new FakeNode('shaper'), createDelay: () => new FakeNode('delay'),
    createBiquadFilter: () => new FakeNode('filter'), createOscillator: () => source('osc'), createBufferSource: () => source('player'),
    createBuffer: (_c: number, length: number) => ({ length, getChannelData: () => new Float32Array(length) }),
    resume: async () => undefined,
  };
  const reaches = (from: FakeNode, kind: string, seen = new Set<FakeNode>()): boolean => {
    if (from.kind === kind) return true;
    if (seen.has(from)) return false;
    seen.add(from);
    return from.to.some((next) => reaches(next, kind, seen));
  };
  return { context, sources, nodes, reaches, box: new VirtualBox(() => context as unknown as AudioContext) };
}

const tone: SoundRecipe = { wave: 'sine', pitch: 220, decay_ms: 400, volume: 0.8 };
const clipSound: SoundRecipe = { wave: 'clip', pitch: 220, decay_ms: 1000, volume: 0.5, clip: 'a.wav' };
const wav = encodeWav(new Float32Array(100).fill(0.2));

describe('the virtual box', () => {
  it('rings on when the same sound is hit again', () => {
    const { box, sources, context } = fakeContext();
    box.play(tone, { name: 'a' });
    context.currentTime = 0.1;
    box.play(tone, { name: 'a' });
    expect(sources).toHaveLength(2);
    expect(sources[0].stopped).toHaveLength(1);              // only its own end
    expect(sources[0].stopped[0]).toBeCloseTo(0.4 + 0.005 + 0.001 + 0.05, 3);
  });
  it('plays at most as many notes as the box, and makes room with one that was let go', () => {
    const { box, sources } = fakeContext();
    for (let i = 0; i < MAX_NOTES + 3; i++) box.play(tone, { name: `s${i}` });
    expect(sources).toHaveLength(MAX_NOTES);                  // nothing was let go, so the last three had no place
    box.play(tone, { name: 's0' });
    expect(sources).toHaveLength(MAX_NOTES + 1);
    expect(sources[0].stopped).toHaveLength(2);
  });
  it('sends notes through the effects, and recordings only through the volume', () => {
    const { box, sources, reaches } = fakeContext();
    box.play(tone, { name: 'a' });
    box.play(clipSound, { name: 'b', clip: wav });
    expect(reaches(sources[0], 'shaper')).toBe(true);
    expect(reaches(sources[0], 'delay')).toBe(true);
    expect(reaches(sources[1], 'speaker')).toBe(true);
    expect(reaches(sources[1], 'shaper')).toBe(false);
    expect(reaches(sources[1], 'delay')).toBe(false);
  });
  it('cuts the last recording when another one plays', () => {
    const { box, sources, context } = fakeContext();
    box.play(clipSound, { name: 'a', clip: wav });
    context.currentTime = 0.5;
    box.play(clipSound, { name: 'b', clip: wav });
    expect(sources[0].stopped[0]).toBeLessThan(0.53);
    expect(sources[1].started).toBeCloseTo(0.505, 6);
    expect(sources[1].stopped).toEqual([]);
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
  it('leaves settings alone when a sound is played from the page', () => {
    const { box, nodes } = fakeContext();
    box.play(tone, { name: 'a', dirt: { drive: 0.5, crush: 0 }, echo: { mix: 0.4, seconds: 0.4, feedback: 0.3 }, volume: 0.6 });
    const before = nodes.map((n) => n.gain.calls.length).reduce((a, b) => a + b, 0);
    box.play(tone, { name: 'b' });
    expect(nodes.map((n) => n.gain.calls.length).reduce((a, b) => a + b, 0)).toBe(before + 3);   // only its own envelope
  });
});
