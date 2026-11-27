// Turns an answer pasted from the team's AI chat ("Describe a sound") into a sound recipe the box accepts, and knows
// the drum kit. The ranges match lib/box/project.py. Out-of-range numbers are pulled in; unknown waves are refused.
import { extractBlock } from '../ai/replyBlocks';
import { editDistance } from '../errors/friendly';
import type { Layer, SoundRecipe, Wave } from './types';

const SYNTH_WAVES = ['sine', 'triangle', 'square', 'saw', 'noise'];

// ---------- the drum kit (firmware/CIRCUITPY/sounds/kit/kit.json, the one source of truth) ----------

/** One drum in kit.json. The app reads only what a recipe needs; the notes are the box's business. */
export interface KitVoice {
  root_hz: number;        // the pitch the drum was made at: a recipe pitch of root_hz plays it as made
  length_ms: number;      // how long the drum rings: LENGTH can only make it shorter
  choke: string | null;   // "hats": the hats cut each other off
  level: number;
}

export interface Kit {
  names: string[];        // the closed list: a kit recipe may name only these
  voices: Record<string, KitVoice>;
}

/** Pitch can move a drum at most an octave down or up (the box clamps pitch / root_hz to 0.5..2). */
export const KIT_PITCH = { min: 0.5, max: 2 };
/** The highest tone_hz and noise band centre the box plays (the box's filter limit; see docs/research-drum-synthesis.md). */
export const TONE_TOP = 9700;

/** Read kit.json into the few fields the app uses. Anything malformed is left out rather than trusted. */
export function readKit(raw: unknown): Kit {
  const voices: Record<string, KitVoice> = {};
  const all = raw && typeof raw === 'object' ? (raw as { voices?: unknown }).voices : null;
  if (all && typeof all === 'object') {
    for (const [name, v] of Object.entries(all as Record<string, unknown>)) {
      if (!/^[a-z][a-z0-9_]*$/.test(name) || !v || typeof v !== 'object') continue;
      const r = v as Record<string, unknown>;
      const num = (x: unknown) => (typeof x === 'number' && Number.isFinite(x) && x > 0 ? x : null);
      const root = num(r.root_hz);
      const length = num(r.length_ms);
      if (root === null || length === null) continue;
      voices[name] = { root_hz: root, length_ms: length, choke: typeof r.choke === 'string' ? r.choke : null, level: num(r.level) ?? 1 };
    }
  }
  return { names: Object.keys(voices), voices };
}

// A glob, not a plain import, so the app still builds while kit.json is being made. test/kit.test.ts fails if the
// starter project names a drum this list does not have.
const KIT_FILE = import.meta.glob<unknown>('../../../firmware/CIRCUITPY/sounds/kit/kit.json', { eager: true, import: 'default' });
export const KIT: Kit = readKit(Object.values(KIT_FILE)[0]);

/** The kit drum whose name is nearest to a wrong one, for "did you mean". Null when the kit is empty. */
export function closestKit(name: string, kit: Kit = KIT): string | null {
  let best: string | null = null;
  let bestScore = Infinity;
  for (const n of kit.names) {
    const score = editDistance(name.toLowerCase(), n);
    if (score < bestScore) [best, bestScore] = [n, score];
  }
  return best;
}

/** Why a kit name is not one the box has, in words for students, or null when it is fine. */
export function kitProblem(name: unknown, kit: Kit = KIT): string | null {
  if (typeof name === 'string' && kit.names.includes(name)) return null;
  if (!kit.names.length) return 'This app has no drum kit yet. Pick a wave instead.';
  const said = typeof name === 'string' && name ? `There is no kit drum called "${name.slice(0, 40)}".` : 'A kit sound needs the name of a drum.';
  const near = typeof name === 'string' && name ? closestKit(name, kit) : null;
  return `${said} Try "${near ?? kit.names[0]}". The kit has ${kit.names.join(', ')}.`;
}

/** A kit drum as it was made: root pitch, full length, tone off, and its own choke group. */
export function kitRecipe(name: string, volume = 0.8, kit: Kit = KIT): SoundRecipe {
  const v = kit.voices[name];
  const recipe: SoundRecipe = { wave: 'kit', kit: name, pitch: v.root_hz, decay_ms: v.length_ms, tone_hz: 0, volume };
  if (v.choke) recipe.choke = v.choke;
  return recipe;
}

/** The ratio a kit recipe plays its drum at, clamped as the box clamps it. */
export function kitRatio(r: Pick<SoundRecipe, 'pitch'>, v: KitVoice): number {
  const ratio = Number.isFinite(r.pitch) && r.pitch > 0 ? r.pitch / v.root_hz : 1;
  return Math.min(KIT_PITCH.max, Math.max(KIT_PITCH.min, ratio));
}

/** Pull a kit recipe's numbers into what the box plays. No layer: a kit drum is already its own layers. */
export function clampKit(raw: Record<string, unknown>, voice: KitVoice): SoundRecipe {
  const name = raw.kit as string;
  const pitch = between(raw.pitch, voice.root_hz * KIT_PITCH.min, voice.root_hz * KIT_PITCH.max, voice.root_hz);
  const recipe: SoundRecipe = {
    wave: 'kit',
    kit: name,
    pitch,
    decay_ms: between(raw.decay_ms, 5, voice.length_ms, voice.length_ms),
    tone_hz: between(raw.tone_hz, 0, TONE_TOP, 0),
    volume: between(raw.volume, 0, 1, 0.8),
  };
  const choke = raw.choke === undefined ? voice.choke : raw.choke;
  if (typeof choke === 'string' && /^[a-z0-9_]{1,20}$/.test(choke)) recipe.choke = choke;
  return recipe;
}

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

export function parseRecipe(reply: string, kit: Kit = KIT): RecipeResult {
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
  if (r.wave === 'kit') {
    const problem = kitProblem(r.kit, kit);
    return problem ? { ok: false, message: problem } : { ok: true, recipe: clampKit(r, kit.voices[r.kit as string]) };
  }
  if (!SYNTH_WAVES.includes(r.wave as string)) {
    return { ok: false, message: `The wave "${String(r.wave).slice(0, 40)}" is not one the box has. Use ${[...SYNTH_WAVES, 'kit'].join(', ')}.` };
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
      tone_hz: between(r.tone_hz, 0, TONE_TOP, 0),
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
