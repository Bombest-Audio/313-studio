// Turns an answer pasted from the team's AI chat ("Describe a sound") into a sound recipe the box accepts, and knows
// the drum kit, the presets ("like"), note names and the moves. The ranges match lib/box/project.py. Out-of-range
// numbers are pulled in; unknown waves, presets and moves are refused with the closest name.
import { extractBlock } from '../ai/replyBlocks';
import { editDistance } from '../errors/friendly';
import type { Chord, Layer, SoundRecipe, Wave, WobbleRate } from './types';

const SYNTH_WAVES = ['sine', 'triangle', 'square', 'saw', 'pulse', 'noise', 'warm', 'dirty', 'organ', 'chip_tri', 'pulse12'];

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

/** Round half up to `places` decimals, as the box does (lib/box/notes.py _rd), so both sides store the same number. */
export function rd(x: number, places: number): number {
  const f = 10 ** places;
  return Math.floor(x * f + 0.5) / f;
}

const clampTo = (x: number, lo: number, hi: number) => (x < lo ? lo : x > hi ? hi : x);
const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

// ---------- note names (lib/box/notes.py) ----------

const LETTERS: Record<string, number> = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
const SHARP_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
/** "C3", "F#2", "Bb4", "c3": a letter, then # or b, then an octave. C4 is middle C, A4 is 440 Hz. */
export const NOTE_PATTERN = /^([A-Ga-g])([#b]?)(-?[0-9]+)$/;
export const NOTE_HINT = 'A note is a name like "C3", "F#2" or "Bb4" (C4 is middle C).';

/** Spaces off the ends, and the music signs for sharp and flat as # and b (an AI chat may answer with them), as the
 *  box does (lib/box/notes.py _clean). */
const cleanNote = (name: string) => name.trim().replace(/\u266f/g, '#').replace(/\u266d/g, 'b');

/** A note name's MIDI number (C4 = 60, A4 = 69), or null. Octaves -1 to 9, as the box reads them. */
export function noteMidi(name: unknown): number | null {
  if (typeof name !== 'string') return null;
  const m = cleanNote(name).match(NOTE_PATTERN);
  if (!m) return null;
  const octave = Number(m[3]);
  if (octave < -1 || octave > 9) return null;
  return 12 * (octave + 1) + LETTERS[m[1].toUpperCase()] + (m[2] === '#' ? 1 : m[2] === 'b' ? -1 : 0);
}

/** A note name in Hz, rounded to 2 places as the box stores it, or null when it is not a note the box plays (20 Hz to
 *  12 kHz). Never a MIDI number: a number is always Hz. */
export function noteHz(name: unknown): number | null {
  const midi = noteMidi(name);
  if (midi === null) return null;
  const hz = rd(440 * 2 ** ((midi - 69) / 12), 2);
  return hz >= 20 && hz <= 12000 ? hz : null;
}

/** A note name as it is kept: the letter in capitals, the rest as written ("bb4" -> "Bb4"). */
export const noteLabel = (name: string) => cleanNote(name).charAt(0).toUpperCase() + cleanNote(name).slice(1);

/** The nearest note name to a pitch, with sharps: 220 -> "A3", 65.41 -> "C2". Null outside C0..B8. */
export function noteOf(hz: number): string | null {
  if (!Number.isFinite(hz) || hz <= 0) return null;
  const midi = Math.round(69 + 12 * Math.log2(hz / 440));
  if (midi < 12 || midi > 119) return null;
  return `${SHARP_NAMES[midi % 12]}${Math.floor(midi / 12) - 1}`;
}

/** The pitch a recipe plays in Hz: its note when that is a note the box plays (the note wins), else its pitch. */
export function pitchOfRecipe(r: Pick<SoundRecipe, 'pitch' | 'note'>): number {
  return (r.note ? noteHz(r.note) : null) ?? r.pitch;
}

// ---------- presets (docs/presets.json, the one source of truth; the box gets lib/box/presets.py made from it) ----------

export interface Preset {
  name: string;
  family: string;          // bass, lead, pad, keys, bell, pluck, stab, fx
  tags: string[];          // kinds of music it suits
  about: string;           // one line for students
  recipe: Record<string, unknown>;   // project.json sound fields ("note", not Hz)
}

export interface Presets {
  names: string[];         // the closed list a "like" may name
  list: Preset[];          // in file order
  byName: Record<string, Preset>;
  moves: { name: string; about: string }[];   // what each move does, in words
}

const META_KEYS = ['name', 'family', 'tags', 'about', 'description', 'sound', 'recipe'];

/** Read presets.json: {"moves": [{name, about}], "presets": [{name, family, tags, about, sound}]}. Anything malformed
 *  is left out rather than trusted. */
export function readPresets(raw: unknown): Presets {
  const top = raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : {};
  const list: Preset[] = [];
  for (const p of Array.isArray(top.presets) ? top.presets : []) {
    if (!p || typeof p !== 'object') continue;
    const r = p as Record<string, unknown>;
    const name = r.name;
    if (typeof name !== 'string' || !/^[a-z][a-z0-9_]*$/.test(name) || list.some((x) => x.name === name)) continue;
    const nested = [r.sound, r.recipe].find((x) => x && typeof x === 'object' && !Array.isArray(x)) as Record<string, unknown> | undefined;
    const recipe = nested ? structuredClone(nested) : Object.fromEntries(Object.entries(r).filter(([k]) => !META_KEYS.includes(k)));
    if (typeof recipe.wave !== 'string') continue;
    const tags = (Array.isArray(r.tags) ? r.tags : []).filter((t): t is string => typeof t === 'string');
    const about = typeof r.about === 'string' ? r.about : typeof r.description === 'string' ? r.description : '';
    list.push({ name, family: typeof r.family === 'string' ? r.family : 'other', tags, about, recipe });
  }
  const moves = (Array.isArray(top.moves) ? top.moves : [])
    .filter((m): m is { name: string; about?: unknown } => !!m && typeof m === 'object' && typeof (m as { name?: unknown }).name === 'string')
    .map((m) => ({ name: m.name, about: typeof m.about === 'string' ? m.about : '' }));
  return { names: list.map((p) => p.name), list, byName: Object.fromEntries(list.map((p) => [p.name, p])), moves };
}

// A glob, like kit.json, so the app still builds while presets.json is being made.
const PRESET_FILE = import.meta.glob<unknown>('../../../docs/presets.json', { eager: true, import: 'default' });
export const PRESETS: Presets = readPresets(Object.values(PRESET_FILE)[0]);

/** The name in a list nearest to a word (a typo, other case, spaces for underscores), as lib/box/notes.py closest(). */
export function closestName(word: string, names: readonly string[]): string | null {
  const want = String(word).trim().toLowerCase().replace(/[ -]/g, '_');
  let best: string | null = null;
  let bestD = Infinity;
  for (const n of names) {
    const d = editDistance(want, n);
    if (d < bestD) [best, bestD] = [n, d];
  }
  return best;
}

/** Why a preset name is not one there is, in words for students, or null when it is fine. */
export function presetProblem(name: unknown, presets: Presets = PRESETS): string | null {
  if (typeof name === 'string' && presets.byName[name]) return null;
  if (!presets.names.length) return 'This app has no presets yet. Describe the sound with its settings instead.';
  const said = typeof name === 'string' && name ? `There is no preset called "${name.slice(0, 40)}".` : 'A "like" needs the name of a preset.';
  const near = typeof name === 'string' && name ? closestName(name, presets.names) : presets.names[0];
  return `${said} Did you mean "${near}"?`;
}

// ---------- moves: small whole-number steps on the sound as it is now (lib/box/notes.py) ----------

/** The moves, in the order they are applied. Each takes a whole number from -3 to 3. */
export const MOVES = ['bright', 'punch', 'length', 'space', 'fat', 'grit', 'motion', 'octave', 'louder'] as const;
export type Move = (typeof MOVES)[number];
export type Moves = Partial<Record<Move, number>>;
export const MOVE_MAX = 3;
/** Words an AI may try as moves that are not: the note does that. */
const NOT_MOVES = ['lower', 'higher', 'pitch'];

export const FILTERS = ['low', 'high', 'band'] as const;
export const RELEASE = { min: 5, max: 3000, fallback: 150 };
export const DROP_OCTAVES = { min: -4, max: 6 };
export const LAYER_SEMIS = { min: -24, max: 24 };
/** The most resonance a synth wave gets: more clips inside the box's filter, whatever the volume. Noise keeps 10. */
export const SYNTH_RESONANCE_TOP = 2;
const SYNTH = ['sine', 'triangle', 'square', 'saw', 'pulse', 'warm', 'dirty', 'organ', 'chip_tri', 'pulse12'];
/** grit steps a wave along its ladder: one rung per step, two at most (lib/box/notes.py GRIT_LADDERS). */
const GRIT_LADDERS: Wave[][] = [['sine', 'warm', 'dirty'], ['triangle', 'saw'], ['square', 'pulse', 'pulse12']];
/** motion wobbles the filter of a sound under this pitch, a noise or a slow pad; anything else gets vibrato. */
const WOBBLE_BELOW = 200;
const PAD_ATTACK = 300;
export const CHORDS = ['5', 'maj', 'min', 'sus4', 'maj7', 'min7', 'min9'] as const;
export const WOBBLE_RATES = ['1/1', '1/2', '1/4', '1/8', '1/8t', '1/16'] as const;
const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const nameOf = (m: number) => `${NOTE_NAMES[((m % 12) + 12) % 12]}${Math.floor(m / 12) - 1}`;
const TONE_MOVE = { min: 40, max: 9700 };

/** Read a moves object as the box does (check_moves): each known move a whole step -3..3 (0 is left out). A move that
 *  is not one is skipped, and what was wrong is said in notes. */
export function readMoves(raw: unknown, where = 'moves'): { moves: Moves; notes: string[] } {
  const moves: Moves = {};
  const notes: string[] = [];
  if (raw === undefined || raw === null) return { moves, notes };
  if (typeof raw !== 'object' || Array.isArray(raw)) {
    notes.push(`${where} should be a group like {"bright": 1}`);
    return { moves, notes };
  }
  for (const [key, m] of Object.entries(raw as Record<string, unknown>)) {
    if (!(MOVES as readonly string[]).includes(key)) {
      notes.push(NOT_MOVES.includes(key)
        ? `${where}: ${key} is not a move. Use octave (-1 is lower), or set "note", like "C3"`
        : `${where}: there is no move called ${key}. Did you mean ${closestName(key, MOVES)}? Moves: ${MOVES.join(', ')}`);
      continue;
    }
    if (!isNum(m)) {
      notes.push(`${where}.${key} should be a whole number from -3 to 3`);
      continue;
    }
    let step = Math.floor(Math.abs(m) + 0.5) * (m >= 0 ? 1 : -1);
    if (Math.abs(step) > MOVE_MAX) {
      step = clampTo(step, -MOVE_MAX, MOVE_MAX);
      notes.push(`${where}.${key} is ${m}; moves go from -3 to 3, so it used ${step}`);
    }
    if (step) moves[key as Move] = step;
  }
  return { moves, notes };
}

/**
 * Apply moves (from readMoves) to a sound as it is now, not to a preset. Pure; the same math as apply_moves in
 * lib/box/notes.py, checked against firmware/tests/fixtures/sound_moves.json. In MOVES order:
 *   bright m: tone_hz * 2^(0.5 m), whole Hz in 40..9700. Tone off is fully open: m > 0 leaves it off, m < 0
 *             starts from 9700.
 *   punch m:  attack_ms * 0.5^m (m > 0) or max(attack_ms, 1) * 3^-m (m < 0); decay_ms * 0.9^m;
 *             m > 0 also adds 0.25 m octaves to a drop above 0.
 *   length m: decay_ms and release_ms (150 when not set) * 1.6^m.
 *   space m:  fx + 0.15 m, in 0..1.
 *   fat m:    m < 0: no layer. m > 0: a layer's volume + 0.35 m, or a new layer 12 half steps down at 0.35 m
 *             (the sound's own wave, sine for noise). Not on a kit drum or a recording.
 *   grit m:   the wave steps along its ladder (sine-warm-dirty, triangle-saw, square-pulse-pulse12), at most 2
 *             rungs; a tone * 1.2^m; m >= 3 also resonance + 0.5 (at most 2).
 *   motion m: a bass (under 200 Hz), noise or slow pad gets a filter wobble (octaves + 0.6 m, a tone of 4x the
 *             pitch if it had none; noise its band), anything else vibrato (cents + 10 m). m < 0 halves it per step.
 *   octave m: pitch * 2^m (the note name moves with it); a layer with its own pitch moves too.
 *   louder m: volume * 1.25^m.
 * ms are kept to 1 place, levels and octaves to 3, Hz to 2.
 */
export function applyMoves(recipe: SoundRecipe, moves: Moves): SoundRecipe {
  const s: SoundRecipe = { ...recipe, layer: recipe.layer ? { ...recipe.layer } : recipe.layer };
  if (recipe.drop) s.drop = { ...recipe.drop };
  if (recipe.wobble) s.wobble = { ...recipe.wobble };
  if (recipe.vibrato) s.vibrato = { ...recipe.vibrato };
  if (recipe.sweep) s.sweep = { ...recipe.sweep };
  for (const key of MOVES) {
    const m = moves[key] ?? 0;
    if (!m) continue;
    if (key === 'bright') {
      const t = s.tone_hz || 0;
      if (t || m < 0) {   // tone off is fully open: brighter leaves it off, darker starts at the top
        s.tone_hz = clampTo(Math.floor((t || TONE_MOVE.max) * 2 ** (0.5 * m) + 0.5), TONE_MOVE.min, TONE_MOVE.max);
      }
    } else if (key === 'punch') {
      const a0 = s.attack_ms ?? 1;
      const a = m > 0 ? a0 * 0.5 ** m : Math.max(a0, 1) * 3 ** -m;
      s.attack_ms = clampTo(rd(a, 1), 0, 2000);
      s.decay_ms = clampTo(rd(s.decay_ms * 0.9 ** m, 1), 5, 5000);
      if (m > 0 && s.drop && s.drop.octaves > 0) s.drop.octaves = clampTo(rd(s.drop.octaves + 0.25 * m, 3), DROP_OCTAVES.min, DROP_OCTAVES.max);
    } else if (key === 'length') {
      s.decay_ms = clampTo(rd(s.decay_ms * 1.6 ** m, 1), 5, 5000);
      s.release_ms = clampTo(rd((s.release_ms ?? RELEASE.fallback) * 1.6 ** m, 1), RELEASE.min, RELEASE.max);
    } else if (key === 'space') {
      s.fx = clampTo(rd((s.fx ?? 0) + 0.15 * m, 3), 0, 1);
    } else if (key === 'fat') {
      if (s.wave === 'kit' || s.wave === 'clip') continue;
      if (m <= -1) s.layer = null;
      else if (s.layer) s.layer.volume = clampTo(rd(s.layer.volume + 0.35 * m, 3), 0, 1);
      else {
        s.layer = {
          wave: (SYNTH.includes(s.wave) ? s.wave : 'sine') as Layer['wave'],
          pitch: rd(s.pitch * 2 ** (-12 / 12), 2),
          semis: -12,
          decay_ms: s.decay_ms,
          volume: clampTo(rd(0.35 * m, 3), 0, 1),
        };
      }
    } else if (key === 'grit') {
      grit(s, m);
    } else if (key === 'motion') {
      motion(s, m);
    } else if (key === 'octave') {
      const target = rd(s.pitch * 2 ** m, 2);
      s.pitch = clampTo(target, 20, 12000);
      if (s.note) {
        const n = noteMidi(s.note);
        if (n === null || s.pitch !== target) delete s.note;
        else s.note = nameOf(n + 12 * m);
      }
      if (s.layer && (s.layer.semis === undefined || s.layer.semis === null)) {
        s.layer.pitch = clampTo(rd(s.layer.pitch * 2 ** m, 2), 20, 12000);
      }
    } else if (key === 'louder') {
      s.volume = clampTo(rd(s.volume * 1.25 ** m, 3), 0, 1);
    }
  }
  return s;
}

function grit(s: SoundRecipe, m: number): void {
  const wave = s.wave;
  for (const ladder of GRIT_LADDERS) {
    const i = ladder.indexOf(wave);
    if (i < 0) continue;
    const to = ladder[clampTo(i + clampTo(m, -2, 2), 0, ladder.length - 1)];
    s.wave = to;
    if (s.layer && s.layer.wave === wave) s.layer.wave = to as Layer['wave'];
  }
  if (s.tone_hz) s.tone_hz = clampTo(Math.floor(s.tone_hz * 1.2 ** m + 0.5), TONE_MOVE.min, TONE_MOVE.max);
  if (m >= 3 && wave !== 'noise' && wave !== 'kit' && wave !== 'clip') {
    s.resonance = clampTo(rd((s.resonance ?? 0.7) + 0.5, 3), 0.1, 2);
  }
}

function motion(s: SoundRecipe, m: number): void {
  if (s.wave === 'kit' || s.wave === 'clip') return;
  if (s.wave === 'noise' || s.pitch < WOBBLE_BELOW || (s.attack_ms ?? 1) >= PAD_ATTACK) {
    const w = s.wobble ?? null;
    if (m > 0) {
      if (!s.tone_hz) {
        const noise = s.wave === 'noise';
        s.tone_hz = clampTo(Math.floor(s.pitch * (noise ? 1 : 4) + 0.5), TONE_MOVE.min, TONE_MOVE.max);
        if (noise) s.filter = 'band';
      }
      const rate = w?.rate || ((s.attack_ms ?? 1) >= PAD_ATTACK ? 0.3 : '1/8');
      s.wobble = { rate, octaves: clampTo(rd((w?.octaves ?? 0) + 0.6 * m, 3), 0, 4) };
      s.sweep = null;
    } else if (w) {
      const o = rd(w.octaves * 0.5 ** -m, 3);
      s.wobble = o >= 0.05 ? { ...w, octaves: o } : null;
    }
    return;
  }
  const v = s.vibrato ?? null;
  if (m > 0) {
    s.vibrato = { rate_hz: v?.rate_hz ?? 5.5, cents: clampTo(rd((v?.cents ?? 0) + 10 * m, 1), 0, 1200), delay_ms: v?.delay_ms ?? 250 };
  } else if (v) {
    const c = rd(v.cents * 0.5 ** -m, 1);
    s.vibrato = c >= 1 ? { ...v, cents: c } : null;
  }
}

// ---------- reading a recipe: from project fields, a preset, or an answer from the team's AI chat ----------

function readLayer(raw: unknown, notes: string[]): Layer | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as Record<string, unknown>;
  if (r.wave !== undefined && !SYNTH_WAVES.includes(r.wave as string)) notes.push('layer.wave must be a synth wave; used sine');
  const layer: Layer = {
    wave: SYNTH_WAVES.includes(r.wave as string) ? (r.wave as Layer['wave']) : 'sine',
    pitch: between(r.pitch, 20, 12000, 220),
    decay_ms: between(r.decay_ms, 5, 5000, 200),
    volume: between(r.volume, 0, 1, 0.5),
  };
  // The layer follows the main note at this interval (the box works its Hz out when it plays)
  if (r.semis !== undefined && r.semis !== null) layer.semis = between(r.semis, LAYER_SEMIS.min, LAYER_SEMIS.max, 0);
  return layer;
}

/** Pull a synth recipe's fields into what the box plays, as lib/box/project.py normalize_sound does: a note wins over
 *  pitch (pitch becomes its Hz), and a note the box can't read is dropped with a note in words. */
export function clampSynth(r: Record<string, unknown>, notes: string[] = []): SoundRecipe {
  let pitch = between(r.pitch, 20, 12000, 220);
  let note: string | null = null;
  if (r.note !== undefined && r.note !== null) {
    const hz = noteHz(r.note);
    if (hz === null) notes.push(`note: ${typeof r.note === 'string' && noteMidi(r.note) !== null
      ? `${r.note} is outside what the box plays (20 to 12000 Hz)` : `"${String(r.note).slice(0, 20)}" is not a note name. ${NOTE_HINT}`}`);
    else [pitch, note] = [hz, noteLabel(r.note as string)];
  }
  const drop = r.drop && typeof r.drop === 'object' ? (r.drop as Record<string, unknown>) : null;
  const recipe: SoundRecipe = {
    wave: r.wave as Wave,
    pitch,
    drop: drop ? { octaves: between(drop.octaves, DROP_OCTAVES.min, DROP_OCTAVES.max, 1), ms: between(drop.ms, 1, 2000, 60) } : null,
    attack_ms: between(r.attack_ms, 0, 2000, 1),
    decay_ms: between(r.decay_ms, 5, 5000, 200),
    tone_hz: between(r.tone_hz, 0, TONE_TOP, 0),
    volume: between(r.volume, 0, 1, 0.8),
    layer: readLayer(r.layer, notes),
  };
  if (note) recipe.note = note;
  if (r.resonance !== undefined) {
    const top = SYNTH.includes(recipe.wave) ? SYNTH_RESONANCE_TOP : 10;
    if (isNum(r.resonance) && r.resonance > top) notes.push(`resonance is ${r.resonance}; a ${recipe.wave} wave allows up to ${top}`);
    recipe.resonance = between(r.resonance, 0.1, top, 0.7);
  }
  if (r.fx !== undefined) recipe.fx = between(r.fx, 0, 1, 0);
  if (r.filter !== undefined && r.filter !== 'low') {
    if ((FILTERS as readonly unknown[]).includes(r.filter)) recipe.filter = r.filter as SoundRecipe['filter'];
    else notes.push(`filter "${String(r.filter).slice(0, 20)}" is not one of low, high, band`);
  }
  if (r.hold === true) recipe.hold = true;
  if (r.release_ms !== undefined) recipe.release_ms = between(r.release_ms, RELEASE.min, RELEASE.max, RELEASE.fallback);
  if (typeof r.choke === 'string' && /^[a-z0-9_]{1,20}$/.test(r.choke)) recipe.choke = r.choke;
  if (typeof r.like === 'string') recipe.like = r.like;
  readMotion(r, recipe, notes);
  return recipe;
}

const group = (v: unknown) => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : null);

/** sweep, wobble, vibrato, chord, voices, glide and ring, as lib/box/project.py _motion_parts checks them. Only the ones
 *  given are kept, so a plain sound stays plain. */
function readMotion(r: Record<string, unknown>, recipe: SoundRecipe, notes: string[]): void {
  const sweep = group(r.sweep);
  if (sweep) recipe.sweep = { octaves: between(sweep.octaves, -4, 4, 2), ms: between(sweep.ms, 20, 4000, 200) };
  const wobble = group(r.wobble);
  if (wobble) {
    let rate: WobbleRate = '1/8';
    if (typeof wobble.rate === 'string') {
      if ((WOBBLE_RATES as readonly string[]).includes(wobble.rate)) rate = wobble.rate as WobbleRate;
      else notes.push(`wobble.rate "${wobble.rate.slice(0, 10)}" is not one of ${WOBBLE_RATES.join(', ')}, or a number of Hz`);
    } else if (wobble.rate !== undefined) rate = between(wobble.rate, 0.05, 12, 2);
    recipe.wobble = { rate, octaves: between(wobble.octaves, 0, 4, 1) };
    if (recipe.sweep) {
      notes.push('a sound has a sweep or a wobble: the wobble moves the filter, the sweep was left out');
      delete recipe.sweep;
    }
  }
  const vib = group(r.vibrato);
  if (vib) recipe.vibrato = { rate_hz: between(vib.rate_hz, 0.5, 10, 5.5), cents: between(vib.cents, 0, 1200, 15), delay_ms: between(vib.delay_ms, 0, 2000, 0) };
  if (r.chord !== undefined && r.chord !== null) {
    if ((CHORDS as readonly unknown[]).includes(r.chord)) recipe.chord = r.chord as Chord;
    else notes.push(`chord "${String(r.chord).slice(0, 10)}" is not one of ${CHORDS.join(', ')}`);
  }
  if (r.voices !== undefined) {
    recipe.voices = Math.floor(between(r.voices, 1, 3, 1) + 0.5);
    if (recipe.chord && recipe.voices > 1) {
      notes.push('a chord plays 1 voice per note');
      recipe.voices = 1;
    }
  }
  if (r.detune_cents !== undefined) recipe.detune_cents = between(r.detune_cents, 0, 40, 0);
  if (r.glide_ms !== undefined) recipe.glide_ms = between(r.glide_ms, 0, 1000, 0);
  if (r.ring_ratio !== undefined) {
    const ring = between(r.ring_ratio, 0, 16, 0);
    recipe.ring_ratio = ring > 0 && ring < 0.25 ? 0.25 : ring;
  }
}

const INSTRUCTION_KEYS = ['moves', 'edit', 'new', 'name', 'pad'];

export type Resolved = { ok: true; recipe: SoundRecipe; notes: string[] } | { ok: false; message: string };

/**
 * Resolve a sound the way the box does (normalize_sound in lib/box/project.py): with "like", the preset's fields are the
 * base and the given fields go on top (a pitch given here drops the preset's note); without, the given fields are the
 * sound. Then a note wins over pitch, ranges are pulled in, and the moves change the result. Moves are never kept.
 * Checked against firmware/tests/fixtures/sound_moves.json.
 */
export function resolveSound(given: Record<string, unknown>, presets: Presets = PRESETS, kit: Kit = KIT): Resolved {
  const notes: string[] = [];
  let raw: Record<string, unknown> = Object.fromEntries(Object.entries(given).filter(([k]) => !INSTRUCTION_KEYS.includes(k)));
  if (raw.like !== undefined && raw.like !== null) {
    const problem = presetProblem(raw.like, presets);
    if (problem) return { ok: false, message: problem };
    const base = structuredClone(presets.byName[raw.like as string].recipe);
    if ('pitch' in raw && !('note' in raw)) delete base.note;     // a pitch given here wins over the preset's note
    raw = { ...base, ...raw };
  } else delete raw.like;
  const read = readMoves(given.moves);
  notes.push(...read.notes);
  let recipe: SoundRecipe;
  if (raw.wave === 'kit') {
    const problem = kitProblem(raw.kit, kit);
    if (problem) return { ok: false, message: problem };
    recipe = clampKit(raw, kit.voices[raw.kit as string]);
    if (raw.fx !== undefined) recipe.fx = between(raw.fx, 0, 1, 0);
  } else if (raw.wave === undefined) {
    return { ok: false, message: 'Say which sound to start from: a preset with "like", or a wave.' };
  } else if (!SYNTH_WAVES.includes(raw.wave as string)) {
    return { ok: false, message: `The wave "${String(raw.wave).slice(0, 40)}" is not one the box has. Use ${[...SYNTH_WAVES, 'kit'].join(', ')}.` };
  } else recipe = clampSynth(raw, notes);
  return { ok: true, recipe: applyMoves(recipe, read.moves), notes };
}

export type RecipeResult = { ok: true; recipe: SoundRecipe; edit: string | null; notes: string[] } | { ok: false; message: string };

function between(value: unknown, lo: number, hi: number, fallback: number): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) return fallback;
  return Math.min(hi, Math.max(lo, value));
}

/**
 * Read the answer a team pasted from its AI chat: one JSON object, maybe with "like" (a preset), "note", "moves" and
 * "edit" (the name of a sound to change). Moves or a note with no wave and no preset change the sound named by "edit",
 * or else `current` (the sound the team is looking at): they start from that sound as it is now.
 */
export function parseRecipe(
  reply: string,
  kit: Kit = KIT,
  sounds: Record<string, SoundRecipe> = {},
  current: string | null = null,
  presets: Presets = PRESETS,
): RecipeResult {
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
  let edit: string | null = null;
  if (typeof r.edit === 'string') {
    if (!sounds[r.edit]) {
      const names = Object.keys(sounds);
      return { ok: false, message: `There is no sound called "${r.edit.slice(0, 30)}".${names.length ? ` Your sounds: ${names.join(', ')}.` : ''}` };
    }
    edit = r.edit;
  }
  const fresh = r.wave !== undefined || r.like !== undefined;
  const target = edit ?? (!fresh && current && sounds[current] ? current : null);
  const before = target ? sounds[target] : null;
  let given: Record<string, unknown> = r;
  if (!fresh && before) {
    // Start from the sound as it is now. A new note replaces its pitch; a new pitch replaces its note
    const now = structuredClone(before) as unknown as Record<string, unknown>;
    if ('pitch' in r && !('note' in r)) delete now.note;
    delete now.like;
    given = { ...now, ...r };
  } else if (before && r.like !== undefined && r.note === undefined && r.pitch === undefined && before.wave !== 'kit') {
    // A new preset on a sound that is already there keeps the sound's note, unless the answer gives one
    given = { ...r, ...(before.note && noteHz(before.note) !== null ? { note: before.note } : { pitch: before.pitch }) };
  }
  const out = resolveSound(given, presets, kit);
  if (!out.ok) return out;
  return { ok: true, recipe: out.recipe, edit: target, notes: out.notes };
}

/** A name for a new sound that no existing sound uses: "my_sound", "my_sound_2", ... */
export function freshName(existing: string[], base = 'my_sound'): string {
  if (!existing.includes(base)) return base;
  let n = 2;
  while (existing.includes(`${base}_${n}`)) n++;
  return `${base}_${n}`;
}
