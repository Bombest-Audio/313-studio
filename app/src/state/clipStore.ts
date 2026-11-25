// Recordings made with the Chromebook mic, kept in IndexedDB so a reload does not lose them before Save to box or
// Export. Pure logic with the storage passed in, so it is tested without a browser. The hook is useClips.ts.
import { clipForBox } from '../audio/wav';
import { CLIP_NAME, type Clips } from '../project/projectFile';
import { readBig, updateBig } from '../storage';
import type { SoundRecipe } from '../project/types';

export const CLIPS_KEY = 'clips';
/** About 60 two-second recordings (22,050 Hz mono 16-bit is about 88 KB each). Past this, new ones are not kept. A store
 *  that was full at the old 16 kHz rate still fits here after its recordings are converted. */
export const CLIP_LIMIT_BYTES = 5_600_000;

export interface ClipBackend {
  read(key: string): Promise<{ ok: true; value: unknown } | { ok: false }>;
  update(key: string, change: (current: unknown) => { value: unknown } | null): Promise<boolean>;
}

const indexedDbBackend: ClipBackend = { read: readBig, update: updateBig };

const storedRevision = (value: unknown): string | null => {
  if (!value || typeof value !== 'object' || !('revision' in value)) return null;
  return typeof value.revision === 'string' ? value.revision : null;
};

/** kept: stored. not-kept: this Chromebook cannot store them. too-big: over CLIP_LIMIT_BYTES. waiting: not read yet. */
export type KeepStatus = 'kept' | 'not-kept' | 'too-big' | 'waiting';

export const clipBytes = (clips: Clips) => Object.values(clips).reduce((sum, wav) => sum + wav.length, 0);

/** Clips in a stored value from any version: safe names and readable WAVs only, at the box's rate (older ones were
 *  16 kHz). A clip that can't be read is left out, and the others still load. */
export function readStoredClips(value: unknown): Clips {
  const out: Clips = Object.create(null);
  if (!value || typeof value !== 'object' || Array.isArray(value)) return out;
  for (const [name, wav] of Object.entries(value)) {
    if (!CLIP_NAME.test(name) || !(wav instanceof Uint8Array)) continue;
    try {
      const clip = clipForBox(wav);
      if (clip) out[name] = clip;
    } catch {
      console.warn(`Left out a recording that can't be read: ${name}`);
    }
  }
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
  const kept: Clips = Object.create(null);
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
  private queue: Promise<KeepStatus> = Promise.resolve('waiting');
  private revision: string | null = null;

  constructor(private backend: ClipBackend = indexedDbBackend) {}

  /** ok is false when IndexedDB is missing or blocked. Then nothing is written this session. */
  async load(): Promise<{ clips: Clips; ok: boolean }> {
    try {
      const read = await this.backend.read(CLIPS_KEY);
      if (read.ok) {
        this.revision = storedRevision(read.value);
        const value = this.revision ? (read.value as { clips?: unknown }).clips : read.value;
        this.state = 'read';
        return { clips: readStoredClips(value), ok: true };
      }
    } catch {
      // The page can still record or export without storage.
    }
    this.state = 'unavailable';
    return { clips: {}, ok: false };
  }

  save(clips: Clips): Promise<KeepStatus> {
    if (this.state === 'unread') return Promise.resolve('waiting');
    if (this.state === 'unavailable') return Promise.resolve('not-kept');
    if (clipBytes(clips) > CLIP_LIMIT_BYTES) return Promise.resolve('too-big');
    this.queue = this.queue.then(async () => {
      const revision = crypto.randomUUID();
      const ok = await this.backend.update(CLIPS_KEY, (value) =>
        storedRevision(value) === this.revision ? { value: { revision, clips } } : null,
      );
      if (!ok) return 'not-kept';
      this.revision = revision;
      return 'kept';
    }).catch(() => 'not-kept');
    return this.queue;
  }
}

/** The note under the recorder, or '' when there is nothing to warn about. */
export function keepNote(status: KeepStatus, clipCount: number): string {
  if (!clipCount && status !== 'not-kept') return '';
  if (status === 'not-kept') {
    return clipCount
      ? 'This tab could not save your recording changes. Save to box or Export before you reload.'
      : 'This tab could not save your recording changes. Check your project before you reload.';
  }
  if (status === 'too-big') {
    return 'You have too many recordings to keep here. New ones are lost on reload. Save to box or Export to keep them.';
  }
  return '';
}
