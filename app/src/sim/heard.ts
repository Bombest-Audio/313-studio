// A sound the pretend box says it played, turned into something the page can play (audio/virtualBox.ts).
import type { Hit } from '../audio/virtualBox';
import type { Heard } from '../serial/link';

/** Beat steps play this long after the box says they are due. It hides the few ms each message takes to get here. */
export const BEAT_DELAY_MS = 40;

export function hitOf(heard: Heard, pageMs: number, clips: Record<string, Uint8Array>): Hit {
  const { mix, time_ms, feedback } = heard.echo ?? {};
  const clip = heard.recipe.clip?.replace(/\.wav$/, '');
  return {
    name: heard.sound,
    at: heard.beat ? Math.max(0, heard.at + BEAT_DELAY_MS - pageMs) : 0,
    volume: heard.volume ?? 1,
    echo: { mix: mix ?? 0, seconds: (time_ms ?? 250) / 1000, feedback: feedback ?? 0 },
    clip: clip ? clips[clip] : undefined,
  };
}
