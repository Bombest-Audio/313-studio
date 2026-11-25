import { describe, expect, it } from 'vitest';
import {
  afterLoad, CLIP_LIMIT_BYTES, ClipKeeper, CLIPS_KEY, keepNote, keepUsed, readStoredClips, type ClipBackend,
} from '../src/state/clipStore';
import { BOX_RATE, decodeWav, encodeWav } from '../src/audio/wav';
import type { Clips } from '../src/project/projectFile';

const wav = (n: number, fill = 1) => encodeWav(new Float32Array(n).fill(fill / 100), BOX_RATE);

/** IndexedDB stand-in: a Map, with structured cloning like the real thing. */
function memoryBackend(start: Record<string, unknown> = {}, fail: { read?: boolean; write?: boolean } = {}) {
  const data = new Map(Object.entries(start));
  const writes: unknown[] = [];
  const backend: ClipBackend = {
    read: async (key) => (fail.read ? { ok: false } : { ok: true, value: structuredClone(data.get(key)) }),
    update: async (key, change) => {
      const next = change(structuredClone(data.get(key)));
      if (!next) return false;
      writes.push(next.value);
      if (fail.write) return false;
      data.set(key, structuredClone(next.value));
      return true;
    },
  };
  return { backend, data, writes };
}

describe('recorded clips kept on this Chromebook', () => {
  it('round-trips the bytes through the store', async () => {
    const { backend } = memoryBackend();
    const first = new ClipKeeper(backend);
    expect(await first.load()).toEqual({ clips: {}, ok: true });
    const clips: Clips = { my_recording: wav(64_044, 7), my_recording_2: wav(100, 3) };
    expect(await first.save(clips)).toBe('kept');

    const after = await new ClipKeeper(backend).load();   // a reload
    expect(after.ok).toBe(true);
    expect(after.clips.my_recording).toBeInstanceOf(Uint8Array);
    expect([...after.clips.my_recording]).toEqual([...clips.my_recording]);
    expect([...after.clips.my_recording_2]).toEqual([...clips.my_recording_2]);
  });

  it('writes nothing before the stored clips have been read, so a fresh page does not wipe them', async () => {
    const stored = { my_recording: wav(50, 9) };
    const { backend, data, writes } = memoryBackend({ [CLIPS_KEY]: stored });
    const keeper = new ClipKeeper(backend);
    expect(await keeper.save({})).toBe('waiting');
    expect(writes).toEqual([]);
    const { clips } = await keeper.load();
    expect([...clips.my_recording]).toEqual([...stored.my_recording]);
    expect([...(data.get(CLIPS_KEY) as Clips).my_recording]).toEqual([...stored.my_recording]);
  });

  it('adds clips recorded before the store answered, unless the page replaced its clips', () => {
    const stored = { old: wav(10) };
    const now = { fresh: wav(20) };
    expect(Object.keys(afterLoad(stored, now, false)).sort()).toEqual(['fresh', 'old']);
    expect(afterLoad(stored, {}, false)).toEqual(stored);
    expect(afterLoad(stored, now, true)).toBe(now);
  });

  it('prunes only the clips no sound points at', () => {
    const clips = { a: wav(10), b: wav(10), gone: wav(10) };
    const sounds = {
      kick: { wave: 'sine' as const },
      one: { wave: 'clip' as const, clip: 'a.wav' },
      two: { wave: 'sine' as const, clip: 'b.wav' },        // tried another wave: the recording stays
    };
    const kept = keepUsed(sounds, clips);
    expect(Object.keys(kept).sort()).toEqual(['a', 'b']);
    expect(kept.a).toBe(clips.a);
    const same = { a: wav(1) };
    expect(keepUsed(sounds, same)).toBe(same);                // nothing to prune: same object, no write
    expect(keepUsed({}, clips)).toEqual({});                  // a new starting point with no recordings
  });

  it('keeps clips in memory and writes nothing when IndexedDB is not there', async () => {
    const { backend, writes } = memoryBackend({}, { read: true });
    const keeper = new ClipKeeper(backend);
    expect(await keeper.load()).toEqual({ clips: {}, ok: false });
    const clips = { my_recording: wav(100) };
    expect(await keeper.save(clips)).toBe('not-kept');
    expect(writes).toEqual([]);
    expect(clips.my_recording).toEqual(wav(100));
    expect(keepNote('not-kept', 1)).toMatch(/before you reload/);
    expect(keepNote('not-kept', 0)).toMatch(/could not save/);
  });

  it('says not kept when a write fails, like a full disk', async () => {
    const { backend } = memoryBackend({}, { write: true });
    const keeper = new ClipKeeper(backend);
    await keeper.load();
    expect(await keeper.save({ a: wav(10) })).toBe('not-kept');
  });

  it('stops storing past the size limit and says so', async () => {
    const { backend, writes } = memoryBackend();
    const keeper = new ClipKeeper(backend);
    await keeper.load();
    expect(await keeper.save({ big: wav(CLIP_LIMIT_BYTES + 1) })).toBe('too-big');
    expect(writes).toEqual([]);
    expect(keepNote('too-big', 1)).toMatch(/too many recordings/);
    expect(keepNote('kept', 3)).toBe('');
  });

  it('writes in the order it was asked', async () => {
    const order: string[] = [];
    let current: unknown;
    const backend: ClipBackend = {
      read: async () => ({ ok: true, value: undefined }),
      update: async (_key, change) => {
        const next = change(current);
        if (!next) return false;
        const name = Object.keys((next.value as { clips: Clips }).clips)[0];
        await new Promise((r) => setTimeout(r, name === 'first' ? 20 : 0));
        current = next.value;
        order.push(name);
        return true;
      },
    };
    const keeper = new ClipKeeper(backend);
    await keeper.load();
    await Promise.all([keeper.save({ first: wav(1) }), keeper.save({ second: wav(1) })]);
    expect(order).toEqual(['first', 'second']);
  });

  it('does not let a stale tab overwrite recordings kept by another tab', async () => {
    const { backend } = memoryBackend();
    const first = new ClipKeeper(backend);
    const stale = new ClipKeeper(backend);
    await Promise.all([first.load(), stale.load()]);
    expect(await first.save({ new_clip: wav(50, 9) })).toBe('kept');
    expect(await stale.save({})).toBe('not-kept');
    expect((await new ClipKeeper(backend).load()).clips).toEqual({ new_clip: wav(50, 9) });
  });

  it('can load a snapshot from before revisions were added', async () => {
    const { backend } = memoryBackend({ [CLIPS_KEY]: { old: wav(10) } });
    const keeper = new ClipKeeper(backend);
    expect((await keeper.load()).clips).toEqual({ old: wav(10) });
    expect(await keeper.save({ next: wav(20) })).toBe('kept');
    expect((await new ClipKeeper(backend).load()).clips).toEqual({ next: wav(20) });
  });

  it('reads only safe names and bytes from a stored value', () => {
    expect(readStoredClips(undefined)).toEqual({});
    expect(readStoredClips([1, 2])).toEqual({});
    const read = readStoredClips({ ok_name: wav(4), 'bad/name': wav(4), text: 'not bytes' });
    expect(Object.keys(read)).toEqual(['ok_name']);
  });

  it('leaves out a recording it cannot read, or one that would grow too big, and keeps the rest', () => {
    const slow = encodeWav(new Float32Array(90_000).fill(0.2), 4000);             // 180 KB that says it is 22 seconds long
    const wrong = encodeWav(new Float32Array(100).fill(0.2), 8);
    for (const bad of [slow, wrong, new Uint8Array(100).fill(7), new Uint8Array(0), new Uint8Array(300_000)]) {
      expect(readStoredClips({ bad, good: wav(50) })).toEqual({ good: wav(50) });
    }
  });

  it('converts recordings kept at the old 16 kHz rate', () => {
    const old = encodeWav(new Float32Array(1600).fill(0.2), 16000);
    const read = readStoredClips({ old });
    expect(decodeWav(read.old)).toMatchObject({ rate: BOX_RATE, plain: true });
    expect(readStoredClips(read).old).toBe(read.old);
  });

  it('notes are short and plain for students', () => {
    for (const note of [keepNote('not-kept', 1), keepNote('too-big', 1)]) {
      for (const sentence of note.split(/(?<=\.)\s+/)) expect(sentence.split(/\s+/).length).toBeLessThan(25);
      expect(note).not.toMatch(/[-–—]/);
    }
  });
});
