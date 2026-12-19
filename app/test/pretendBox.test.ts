import { readFileSync } from 'node:fs';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { BOX_FILES, boxFiles } from '../scripts/pretendBox';
import { precacheList } from '../scripts/stampSw';
import { BEAT_DELAY_MS, hitOf } from '../src/sim/heard';
import { keepPyodide, PYODIDE_CACHE, PYODIDE_URLS } from '../src/sim/pyodideFiles';
import type { FromWorker, ToWorker } from '../src/sim/messages';
import { DOWNLOAD_TIMEOUT_MS, START_TIMEOUT_MS, STUCK_MS, STUCK_TEXT, WorkerWire, type BoxWorker } from '../src/sim/workerWire';
import { explain } from '../src/errors/friendly';
import { adoptFromBox, keepNewRows, waitsForSave } from '../src/project/adopt';
import { starter } from '../src/project/starter';
import type { Heard } from '../src/serial/link';

const FIRMWARE = new URL('../../firmware', import.meta.url).pathname;

class FakeWorker implements BoxWorker {
  sent: ToWorker[] = [];
  dead = false;
  onmessage: ((event: { data: FromWorker }) => void) | null = null;
  onerror: ((event: { message?: string }) => void) | null = null;
  postMessage(message: ToWorker) { this.sent.push(message); }
  terminate() { this.dead = true; }
  say(data: FromWorker) { this.onmessage?.({ data }); }
}

describe('the cable to the pretend box', () => {
  let made: FakeWorker[];
  let now: number;
  const disks: boolean[] = [];
  const wire = () => new WorkerWire(() => { const w = new FakeWorker(); made.push(w); return w; },
    (safe) => { disks.push(safe); return {}; }, () => now);
  const pass = async (ms: number, alive?: FakeWorker) => {
    for (let t = 0; t < ms; t += 1000) {
      now += 1000;
      alive?.say({ alive: true });
      await vi.advanceTimersByTimeAsync(1000);
    }
  };

  beforeEach(() => { vi.useFakeTimers(); made = []; now = 0; disks.length = 0; });
  afterEach(() => vi.useRealTimers());

  it('opens when the box is ready, and passes text both ways', async () => {
    const w = wire();
    const heard: string[] = [];
    w.onData = (t) => heard.push(t);
    const opened = w.open();
    made[0].say({ ready: true });
    await opened;
    made[0].say({ data: 'hello' });
    await w.write('hi');
    expect(heard).toEqual(['hello']);
    expect(made[0].sent.at(-1)).toEqual({ write: 'hi' });
    await w.close();
    expect(made[0].dead).toBe(true);
  });
  it('says why when it can not start', async () => {
    const opened = wire().open();
    made[0].say({ failed: 'no memory' });
    await expect(opened).rejects.toThrow('no memory');
    const slow = expect(wire().open()).rejects.toThrow('too long to start');
    made[1].say({ loaded: true });
    await vi.advanceTimersByTimeAsync(START_TIMEOUT_MS + 1);
    await slow;
    expect(made.every((m) => m.dead)).toBe(true);
  });
  it('gives a slow download its own long clock, then starts the start clock', async () => {
    const opened = wire().open();
    await vi.advanceTimersByTimeAsync(START_TIMEOUT_MS * 2);         // event Wi-Fi: two minutes and still downloading
    made[0].say({ loaded: true });
    await vi.advanceTimersByTimeAsync(START_TIMEOUT_MS - 1000);
    made[0].say({ ready: true });
    await expect(opened).resolves.toBeUndefined();
    const stuck = expect(wire().open()).rejects.toThrow('took too long to download');
    await vi.advanceTimersByTimeAsync(DOWNLOAD_TIMEOUT_MS + 1);
    await stuck;
  });
  it('starts again without the team code when that gets stuck, and says so', async () => {
    const w = wire();
    const heard: string[] = [];
    w.onData = (t) => heard.push(t);
    const opened = w.open();
    made[0].say({ ready: true });
    await opened;
    await pass(5000, made[0]);
    expect(made).toHaveLength(1);
    await pass(STUCK_MS + 2000);
    expect(made).toHaveLength(2);
    expect(made[0].dead).toBe(true);
    expect(disks).toEqual([false, true]);
    expect(heard.join('')).toContain(STUCK_TEXT.slice(0, 40));
    made[1].say({ ready: true });
    await vi.advanceTimersByTimeAsync(0);
    expect(heard.join('')).toContain(STUCK_TEXT.slice(0, 40));
    expect(JSON.stringify(made[1].sent)).toContain('hello');
    expect(JSON.stringify(made[1].sent)).toContain('watch');
  });
  it('does not blame the code when the Chromebook slept', async () => {
    const w = wire();
    const opened = w.open();
    made[0].say({ ready: true });
    await opened;
    now += 600_000;                           // the lid was closed: no timer ran
    await vi.advanceTimersByTimeAsync(1000);
    expect(made).toHaveLength(1);
  });
  it('a message from a replaced worker is ignored', async () => {
    const w = wire();
    const heard: string[] = [];
    w.onData = (t) => heard.push(t);
    const opened = w.open();
    made[0].say({ ready: true });
    await opened;
    await pass(STUCK_MS + 2000);
    const before = heard.length;
    made[0].say({ data: 'late' });
    expect(heard).toHaveLength(before);
  });
  it('the stuck message reads as plain words', () => {
    expect(explain(STUCK_TEXT).message).toMatch(/stuck/);
  });
});

describe('playing what the pretend box played', () => {
  const heard: Heard = { sound: 'kick', recipe: { wave: 'sine', pitch: 55, decay_ms: 300, volume: 1 }, beat: true, at: 1000, volume: 0.5, echo: { mix: 0.2, time_ms: 250, feedback: 0.3 } };
  it('plays a beat step at its own time, and a pad at once', () => {
    expect(hitOf(heard, 1000, {}).at).toBe(BEAT_DELAY_MS);
    expect(hitOf(heard, 1015, {}).at).toBe(BEAT_DELAY_MS - 15);
    expect(hitOf(heard, 9000, {}).at).toBe(0);
    expect(hitOf({ ...heard, beat: false }, 1000, {}).at).toBe(0);
  });
  it('carries the volume, the echo and the recording', () => {
    const wav = new Uint8Array([1]);
    const hit = hitOf({ ...heard, recipe: { ...heard.recipe, wave: 'clip', clip: 'clap.wav' } }, 0, { clap: wav });
    expect(hit).toMatchObject({ volume: 0.5, echo: { mix: 0.2, seconds: 0.25, feedback: 0.3 }, clip: wav });
    expect(hitOf({ ...heard, volume: null, echo: {} }, 0, {})).toMatchObject({ volume: 1, echo: { mix: 0 } });
  });
  it('carries drive and lo-fi, and takes an older message without them as off', () => {
    expect(hitOf({ ...heard, dirt: { drive: 0.6, crush: 0.2 } }, 0, {}).dirt).toEqual({ drive: 0.6, crush: 0.2 });
    expect(hitOf(heard, 0, {}).dirt).toEqual({ drive: 0, crush: 0 });
    expect(hitOf({ ...heard, dirt: {} }, 0, {}).dirt).toEqual({ drive: 0, crush: 0 });
  });
});

describe('chords on the pretend box', () => {
  it('turns off the thumb rule through a name the simulator still reads', () => {
    const read = (path: string) => new TextDecoder().decode(readFileSync(new URL(path, import.meta.url)));
    expect(read('../src/sim/boxWorker.ts')).toContain('fake.ROLL_OFF_MS = 0');
    expect(read('../../firmware/sim/fake_hardware.py')).toMatch(/RollOff\(LEFT_PADS, RIGHT_PADS, ROLL_OFF_MS\)/);
  });
});

describe('the files the pretend box needs', () => {
  it('holds the engine, the simulator and the starter files, and no caches', () => {
    const files = boxFiles(FIRMWARE);
    const names = Object.keys(files);
    for (const name of ['sim/web.py', 'CIRCUITPY/lib/box/engine.py', 'CIRCUITPY/project.json', 'CIRCUITPY/my_box.py', 'CIRCUITPY/splash.bin']) expect(names).toContain(name);
    const kit = JSON.stringify(JSON.parse(atob(files['CIRCUITPY/sounds/kit/kit.json'])));
    const tables = [...new Set([...kit.matchAll(/"([\w.-]+\.wav)"/g)].map((m) => m[1]))];
    expect(tables.length).toBeGreaterThan(5);
    for (const table of tables) expect(names, table).toContain(`CIRCUITPY/sounds/kit/${table}`);   // else kit drums play a blip
    expect(names.some((n) => n.includes('__pycache__'))).toBe(false);
  });
  it('are precached with the app, but Pyodide is not', () => {
    const urls = precacheList([BOX_FILES, 'pyodide/0.1/pyodide.asm.wasm', 'index.html']);
    expect(urls).toContain('./' + BOX_FILES);
    expect(urls.join()).not.toContain('pyodide/');
  });
  it('keeps Pyodide once, fetches only what is missing, and drops an old one', async () => {
    const kept = new Set([PYODIDE_URLS[0]]);
    const added: string[] = [];
    const deleted: string[] = [];
    const store = {
      keys: async () => ['313-studio-x', '313-pyodide-0.0.1', PYODIDE_CACHE],
      delete: async (n: string) => { deleted.push(n); return true; },
      open: async () => ({ match: async (u: string) => kept.has(u) || undefined, add: async (u: string) => { added.push(u); } }),
    } as unknown as CacheStorage;
    expect(await keepPyodide(store)).toBe(true);
    expect(added).toEqual(PYODIDE_URLS.slice(1));
    expect(deleted).toEqual(['313-pyodide-0.0.1']);
    expect(await keepPyodide({ keys: async () => { throw new Error('no'); } } as unknown as CacheStorage)).toBe(false);
  });
});

describe('a sound the box does not have yet', () => {
  const box = ['kick', 'snare'];
  it('waits for Save to box', () => {
    expect(waitsForSave('sounds.mine.pitch', 60, box)).toBe(true);
    expect(waitsForSave('pads.0', 'mine', box)).toBe(true);
    expect(waitsForSave('beat.patterns.0.mine', 'x...', box)).toBe(true);
    expect(waitsForSave('sounds.kick.pitch', 60, box)).toBe(false);
    expect(waitsForSave('pads.0', null, box)).toBe(false);
    expect(waitsForSave('beat.tempo', 90, box)).toBe(false);
    expect(waitsForSave('pads.0', 'mine', null)).toBe(false);
  });
  it('is not lost when the box refuses something else about sounds', () => {
    const project = { ...starter(), sounds: { ...starter().sounds, mine: starter().sounds.kick } };
    expect(adoptFromBox(project, 'sounds.kick.nothing', starter()).sounds.mine).toBeDefined();
  });
  it('keeps its row when the beat comes back from the box', () => {
    const ours = starter();
    ours.sounds.mine = ours.sounds.kick;
    ours.beat.patterns[0] = { ...ours.beat.patterns[0], mine: 'x...............' };
    const saved = keepNewRows(ours, { ...ours, beat: starter().beat }, Object.keys(starter().sounds));
    expect(saved.beat.patterns[0].mine).toBe('x...............');
    expect(saved.beat.patterns[0].kick).toBe(starter().beat.patterns[0].kick);
  });
});
