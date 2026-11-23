// Recordings made with the Chromebook mic, kept in IndexedDB so a reload does not lose them before Save to box or
// Export. Pure logic with the storage passed in, so it is tested without a browser. The hook is useClips.ts.
import { CLIP_NAME, type Clips } from '../project/projectFile';
import { readBig, writeBig } from '../storage';
import type { SoundRecipe } from '../project/types';

export const CLIPS_KEY = 'clips';
/** About 60 two-second recordings (16 kHz mono 16-bit is about 64 KB each). Past this, new ones are not kept. */
export const CLIP_LIMIT_BYTES = 4_000_000;

export interface ClipBackend {
  read(key: string): Promise<{ ok: true; value: unknown } | { ok: false }>;
  write(key: string, value: unknown): Promise<boolean>;
}

export const indexedDbBackend: ClipBackend = { read: readBig, write: writeBig };

/** kept: stored. not-kept: this Chromebook cannot store them. too-big: over CLIP_LIMIT_BYTES. waiting: not read yet. */
export type KeepStatus = 'kept' | 'not-kept' | 'too-big' | 'waiting';

export const clipBytes = (clips: Clips) => Object.values(clips).reduce((sum, wav) => sum + wav.length, 0);

/** Clips in a stored value from any version: safe names and bytes only. */
export function readStoredClips(value: unknown): Clips {
  const out: Clips = {};
  if (!value || typeof value !== 'object' || Array.isArray(value)) return out;
  for (const [name, wav] of Object.entries(value)) if (CLIP_NAME.test(name) && wav instanceof Uint8Array) out[name] = wav;
  return out;
}

/**
 * The clips some sound still points at. A sound counts whatever its wave is, so trying "sine" and switching back
 * to "clip" keeps the recording. Gives back the same object when nothing goes, so callers can skip a write.
 */
export function keepUsed(sounds: Record<string, Partial<SoundRecipe>>, clips: Clips): Clips {
  const used = new Set<string>();
  for (const sound of Object.values(sounds)) {
    if (typeof sound?.clip === 'string') used.add(sound.clip.replace(/\.wav$/i, ''));
  }
  const names = Object.keys(clips);
  if (names.every((name) => used.has(name))) return clips;
  const kept: Clips = {};
  for (const name of names) if (used.has(name)) kept[name] = clips[name];
  return kept;
}

/**
 * What this page holds once the stored clips arrive. Clips recorded before then are added to them. If the page
 * already replaced its clips (an import or a new starting point), the stored ones are old and are dropped.
 */
export function afterLoad(stored: Clips, now: Clips, replaced: boolean): Clips {
  return replaced ? now : { ...stored, ...now };
}

/** Reads once, then writes in order. Never writes before the stored clips have been read, so it never wipes them. */
export class ClipKeeper {
  private state: 'unread' | 'read' | 'unavailable' = 'unread';
  private queue: Promise<unknown> = Promise.resolve();

  constructor(private backend: ClipBackend = indexedDbBackend) {}

  /** ok is false when IndexedDB is missing or blocked. Then nothing is written this session. */
  async load(): Promise<{ clips: Clips; ok: boolean }> {
    const read = await this.backend.read(CLIPS_KEY);
    this.state = read.ok ? 'read' : 'unavailable';
    return { clips: read.ok ? readStoredClips(read.value) : {}, ok: read.ok };
  }

  save(clips: Clips): Promise<KeepStatus> {
    if (this.state === 'unread') return Promise.resolve('waiting');
    if (this.state === 'unavailable') return Promise.resolve('not-kept');
    if (clipBytes(clips) > CLIP_LIMIT_BYTES) return Promise.resolve('too-big');
    const write = this.queue.then(() => this.backend.write(CLIPS_KEY, clips));
    this.queue = write.catch(() => false);
    return write.then((ok) => (ok ? 'kept' : 'not-kept'), () => 'not-kept');
  }
}

/** The note under the recorder, or '' when there is nothing to warn about. */
export function keepNote(status: KeepStatus, clipCount: number): string {
  if (!clipCount) return '';
  if (status === 'not-kept') {
    return 'This Chromebook cannot keep your recordings. A reload will lose them. Save to box or Export to keep them.';
  }
  if (status === 'too-big') {
    return 'You have too many recordings to keep here. New ones are lost on reload. Save to box or Export to keep them.';
  }
  return '';
}
