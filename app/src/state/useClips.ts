// The recorded clips (name -> WAV bytes), kept on this Chromebook. Logic and tests: clipStore.ts.
import { useEffect, useRef, useState } from 'preact/hooks';
import type { Clips } from '../project/projectFile';
import type { SoundRecipe } from '../project/types';
import { afterLoad, ClipKeeper, keepNote, keepUsed, type KeepStatus } from './clipStore';

let latest: Clips = {};
let latestSounds: Record<string, unknown> = {};

/** The clips the page holds right now, for a panel that is not handed them (PrintPanel). */
export const latestClips = () => latest;

/** The project's sound names right now, for a recording that ends after its panel was closed (Sounds). */
export const latestSoundNames = () => Object.keys(latestSounds);

/**
 * Clips start empty and fill in when IndexedDB answers. Clips no sound points at are dropped when the project
 * changes, so a new starting point does not leave old audio taking space. note is a warning for the recorder.
 */
export function useClips(sounds: Record<string, Partial<SoundRecipe>>) {
  const [clips, setClips] = useState<Clips>({});
  const [loaded, setLoaded] = useState(false);
  const [status, setStatus] = useState<KeepStatus>('waiting');
  const keeper = useRef<ClipKeeper | null>(null);
  keeper.current ??= new ClipKeeper();
  const replaced = useRef(false);
  const changed = useRef(false);
  const saved = useRef<Clips | null>(null);

  useEffect(() => {
    keeper.current!.load().then(({ clips: stored, ok }) => {
      if (!ok && changed.current) setStatus('not-kept');
      setClips((now) => afterLoad(stored, now, replaced.current));
      setLoaded(true);
    });
  }, []);

  useEffect(() => {
    if (!loaded || !changed.current) return;
    const kept = keepUsed(sounds, clips);
    if (kept !== clips) {
      setClips(kept);
      return;
    }
    if (saved.current === clips) return;
    saved.current = clips;
    keeper.current!.save(clips).then((result) => {
      if (saved.current === clips) setStatus(result);
    });
  }, [loaded, clips, sounds]);

  const addClip = (name: string, wav: Uint8Array) => {
    changed.current = true;
    setClips((c) => ({ ...c, [name]: wav }));
  };
  const replaceClips = (next: Clips) => {
    replaced.current = true;
    changed.current = true;
    setClips(next);
  };
  latest = keepUsed(sounds, clips);
  latestSounds = sounds;
  return { clips: latest, loaded, addClip, replaceClips, note: keepNote(status, Object.keys(clips).length) };
}
