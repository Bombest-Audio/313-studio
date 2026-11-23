// Turns an answer pasted from the team's AI chat ("Describe a sound") into a sound recipe the box accepts.
// The ranges match lib/box/project.py. Out-of-range numbers are pulled in; unknown waves are refused.
import { extractBlock } from '../ai/replyBlocks';
import type { Layer, SoundRecipe, Wave } from './types';

const SYNTH_WAVES = ['sine', 'triangle', 'square', 'saw', 'noise'];

export type RecipeResult = { ok: true; recipe: SoundRecipe } | { ok: false; message: string };

function between(value: unknown, lo: number, hi: number, fallback: number): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) return fallback;
  return Math.min(hi, Math.max(lo, value));
}

function readLayer(raw: unknown): Layer | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as Record<string, unknown>;
  return {
    wave: SYNTH_WAVES.includes(r.wave as string) ? (r.wave as Layer['wave']) : 'sine',
    pitch: between(r.pitch, 20, 12000, 220),
    decay_ms: between(r.decay_ms, 5, 5000, 200),
    volume: between(r.volume, 0, 1, 0.5),
  };
}

export function parseRecipe(reply: string): RecipeResult {
  const text = extractBlock(reply, 'json') ?? reply.trim();
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    return { ok: false, message: "Could not read a sound from that answer. Ask your team's AI chat to reply with one JSON block." };
  }
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return { ok: false, message: 'The answer should be one JSON object that describes the sound.' };
  }
  const r = raw as Record<string, unknown>;
  if (!SYNTH_WAVES.includes(r.wave as string)) {
    return { ok: false, message: `The wave "${String(r.wave)}" is not one the box has. Use ${SYNTH_WAVES.join(', ')}.` };
  }
  const drop = r.drop && typeof r.drop === 'object' ? (r.drop as Record<string, unknown>) : null;
  return {
    ok: true,
    recipe: {
      wave: r.wave as Wave,
      pitch: between(r.pitch, 20, 12000, 220),
      drop: drop ? { octaves: between(drop.octaves, 0, 6, 1), ms: between(drop.ms, 1, 2000, 60) } : null,
      attack_ms: between(r.attack_ms, 0, 2000, 1),
      decay_ms: between(r.decay_ms, 5, 5000, 200),
      tone_hz: between(r.tone_hz, 0, 12000, 0),
      volume: between(r.volume, 0, 1, 0.8),
      layer: readLayer(r.layer),
    },
  };
}

/** A name for a new sound that no existing sound uses: "my_sound", "my_sound_2", ... */
export function freshName(existing: string[], base = 'my_sound'): string {
  if (!existing.includes(base)) return base;
  let n = 2;
  while (existing.includes(`${base}_${n}`)) n++;
  return `${base}_${n}`;
}
