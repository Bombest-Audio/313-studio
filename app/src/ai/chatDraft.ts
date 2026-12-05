// Working with the team's AI chat: the app makes the prompt, the team pastes it into its AI chat, pastes the answer
// back, and the app shows the changes to accept. Nothing here goes over the network.
// The drafts live in app.tsx, not in the Code and Sounds panels, so opening another panel loses nothing.
import { askedEntry } from './aiLog';
import { findBlock, lineDiff, proseOf, SOUND_BOOK, type AiLogEntry, type DiffLine } from './promptPack';
import { editDistance } from '../errors/friendly';
import {
  freshName, KIT, kitProblem, noteHz, noteLabel, noteOf, parseRecipe, PRESETS, resolveSound, TONE_TOP, type Kit, type Presets,
} from '../project/soundRecipe';
import type { SoundRecipe } from '../project/types';
import { MOVE_MAX, MOVE_MIN, type SoundBook } from './soundWords';

/** A note name the box plays, written as it is kept ("bb2" -> "Bb2"), or null. */
const tidyNote = (x: unknown): string | null => (noteHz(x) !== null ? noteLabel(x as string) : null);

export type CodeMode = 'code' | 'explain' | 'fix';

/** The last prompt copied, and whether the clipboard took it. When it did not, the page shows it to copy by hand. */
export interface Copied {
  prompt: string;
  copied: boolean | null;
}

export interface ChatDraft {
  request: string;          // "What do you want?" (Code page) or the sound idea (Sounds page)
  pasted: string;           // the answer pasted back from the team's AI chat
  copy: Copied | null;
  entryId: string | null;   // the AI log entry made when that prompt was copied
}

export interface CodeChatDraft extends ChatDraft {
  mode: CodeMode;
  shownAgainst: string | null;    // the exact source the team reviewed against
}

export const EMPTY_CHAT: ChatDraft = { request: '', pasted: '', copy: null, entryId: null };
export const EMPTY_CODE_CHAT: CodeChatDraft = { ...EMPTY_CHAT, mode: 'code', shownAgainst: null };

export const COPIED_NOTE = "Copied. Paste it into your team's AI chat with Ctrl+V. Then paste its answer in the box below.";
export const SELECT_LABEL = 'Select the text and press Ctrl+C';

/** Put text on the clipboard. False when the browser blocks it, so the page can show the text to copy by hand. */
export async function copyText(text: string, clipboard: Pick<Clipboard, 'writeText'> | undefined = navigator.clipboard): Promise<boolean> {
  try {
    if (!clipboard) return false;
    await clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export type PatchDraft<T> = (patch: Partial<T> | ((current: T) => Partial<T>)) => void;

export async function copyChatPrompt<T extends ChatDraft>(
  prompt: string, draft: T, patch: PatchDraft<T>, onLog: (entry: AiLogEntry) => void,
  kind: Exclude<AiLogEntry['kind'], 'outside'>, request: string,
): Promise<void> {
  if (!prompt || (draft.copy?.prompt === prompt && draft.copy.copied === null)) return;
  const previous = draft.copy?.prompt === prompt ? draft.entryId : null;
  const entryId = previous ?? newEntryId();
  patch((current) => ({ ...current, copy: { prompt, copied: null }, entryId }));
  if (!previous) onLog(askedEntry(kind, request, entryId));
  const copied = await copyText(prompt);
  patch((current) => current.entryId === entryId && current.copy?.prompt === prompt
    ? { ...current, copy: { prompt, copied } } : current);
}

export type AnswerView =
  | { kind: 'empty' }
  | { kind: 'text'; words: string }                                                       // an explanation: read it
  | { kind: 'diff'; code: string; diff: DiffLine[]; added: number; removed: number; words: string }
  | { kind: 'none'; message: string; words: string };                                     // nothing to accept

/**
 * What to show for a pasted answer. An explanation is shown as text. For code, the first whole python block becomes a
 * diff against the current my_box.py. A block that was cut off is never offered: accepting it would delete the rest of
 * the file.
 */
export function answerView(mode: CodeMode, pasted: string, current: string): AnswerView {
  if (!pasted.trim()) return { kind: 'empty' };
  const words = proseOf(pasted);
  if (mode === 'explain') return { kind: 'text', words: words || pasted.trim() };
  const found = findBlock(pasted);
  if (!found.code) {
    return {
      kind: 'none', words,
      message: found.cutOff
        ? 'That answer was cut off before the code ended, so there is nothing to accept. Copy the whole answer, or ask for a smaller change.'
        : "There is no Python code block in that answer, so there is nothing to accept. Ask your team's AI chat for the whole my_box.py.",
    };
  }
  const diff = lineDiff(current, found.code);
  const added = diff.filter((d) => d.type === 'add').length;
  const removed = diff.filter((d) => d.type === 'del').length;
  if (!added && !removed) return { kind: 'none', words, message: 'That code is the same as yours, so there is nothing to change.' };
  return { kind: 'diff', code: found.code, diff, added, removed, words };
}

/** A new id for an AI log entry. */
function newEntryId(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`;
}

// ---------- reading a Sounds answer: changes to sounds, by preset, note and moves ----------

/**
 * One change a Sounds answer asks for, before any numbers are worked out. The resolver turns it into the sound's raw
 * fields at once (project/soundRecipe.ts): start from the preset in `like` (or from the sound as it is now), put in the
 * note and `set`, then apply each move once to those fields. Nothing here is stored as it is: like and moves are an
 * instruction, not part of the sound.
 */
export interface SoundEdit {
  sound: string;                     // the sound to change, or the new sound's name
  isNew: boolean;
  like: string | null;               // a preset name from docs/presets.json
  kit: string | null;                // a kit drum (a new drum sound, or a sound switched to that drum)
  note: string | null;               // a note name, "C3". A changed sound with a new `like` and no note keeps its own
  moves: Record<string, number>;     // move name -> whole steps, -3..3, never 0
  set: Record<string, unknown>;      // raw fields, already checked: hold, filter, volume, and the expert fields
  pad: number | null;                // 0-15: put the sound on this pad
  recipe: SoundRecipe | null;        // an old-style answer that wrote the whole recipe (wave, pitch, ...) itself
}

export type SoundAnswer =
  | { ok: true; edits: SoundEdit[]; notes: string[]; words: string }
  | { ok: false; message: string };

const MAX_CHANGES = 4;
const NEW_NAME = /^[a-z][a-z0-9_]{0,15}$/;
const ANSWER_WAVES = ['sine', 'triangle', 'square', 'saw', 'pulse', 'noise', 'warm', 'dirty', 'organ', 'chip_tri', 'pulse12'];
const FILTERS = ['low', 'high', 'band'];
const FILTER_WORDS: Record<string, string> = { lowpass: 'low', low_pass: 'low', highpass: 'high', high_pass: 'high', bandpass: 'band', band_pass: 'band' };
const WAVE_WORDS: Record<string, string> = { sawtooth: 'saw', sin: 'sine', tri: 'triangle', pulse25: 'pulse' };
// Number fields an answer may set, with the box's range for a synth sound (lib/box/project.py; resonance is capped at
// 2 for synth waves).
const NUMBERS: Record<string, [number, number]> = {
  volume: [0, 1], attack_ms: [0, 2000], decay_ms: [5, 5000], release_ms: [5, 3000], tone_hz: [0, TONE_TOP],
  resonance: [0.1, 2], fx: [0, 1], voices: [1, 3], detune_cents: [0, 40], glide_ms: [0, 1000], ring_ratio: [0, 16],
};
/** Motion groups an answer may set: a group or null. The resolver checks their fields as the box does. */
const GROUPS = ['sweep', 'wobble', 'vibrato'];
const TARGET_KEYS = ['sound', 'edit', 'new', 'name'];
const KNOWN = new Set([...TARGET_KEYS, 'like', 'kit', 'note', 'moves', 'hold', 'filter', 'pad', 'wave', 'pitch', 'drop',
  'layer', 'choke', 'chord', ...GROUPS, ...Object.keys(NUMBERS)]);

/** JSON as a chat writes it: // and /* comments and trailing commas are taken out (never inside a string). */
export function looseJson(text: string): unknown {
  let out = '';
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === '"') {
      let j = i + 1;
      while (j < text.length && text[j] !== '"') j += text[j] === '\\' ? 2 : 1;
      out += text.slice(i, j + 1);
      i = j;
    } else if (c === '/' && text[i + 1] === '/') {
      while (i < text.length && text[i] !== '\n') i++;
      out += '\n';
    } else if (c === '/' && text[i + 1] === '*') {
      const end = text.indexOf('*/', i + 2);
      i = end < 0 ? text.length : end + 1;
    } else out += c;
  }
  return JSON.parse(out.replace(/,(\s*[}\]])/g, '$1'));
}

function closestOf(word: string, list: readonly string[]): string | null {
  let best: string | null = null;
  let score = Infinity;
  for (const n of list) {
    const d = editDistance(word.toLowerCase(), n);
    if (d < score) [best, score] = [n, d];
  }
  return best;
}

const tidyName = (x: string) => x.trim().toLowerCase().replace(/[\s-]+/g, '_');

/** The sounds a target names: one sound, or every sound a "prefix*" matches. Null when it names none. */
function targets(word: string, names: readonly string[]): string[] | null {
  if (word.endsWith('*') && word.length > 1) {
    const prefix = word.slice(0, -1);
    const hit = names.filter((n) => n.startsWith(prefix));
    return hit.length ? hit : null;
  }
  if (names.includes(word)) return [word];
  const tidy = names.find((n) => n === tidyName(word));
  return tidy ? [tidy] : null;
}

type Read<T> = { ok: true; value: T } | { ok: false; message: string };

function readMoves(raw: unknown, moves: readonly string[], notes: string[]): Read<Record<string, number>> {
  if (raw === undefined || raw === null) return { ok: true, value: {} };
  if (typeof raw !== 'object' || Array.isArray(raw)) return { ok: false, message: `moves should look like {"bright": 1}. The moves are ${moves.join(', ')}.` };
  const out: Record<string, number> = {};
  for (const [key, v] of Object.entries(raw as Record<string, unknown>)) {
    const name = tidyName(key);
    if (!moves.includes(name)) {
      const near = closestOf(name, moves);
      return { ok: false, message: `There is no move called "${key.slice(0, 30)}". Try "${near}". The moves are ${moves.join(', ')}.` };
    }
    const n = typeof v === 'number' ? v : typeof v === 'string' && /^[+-]?\d+(\.\d+)?$/.test(v.trim()) ? Number(v) : NaN;
    if (!Number.isFinite(n)) return { ok: false, message: `The move ${name} needs a whole number from ${MOVE_MIN} to ${MOVE_MAX}.` };
    const step = Math.min(MOVE_MAX, Math.max(MOVE_MIN, Math.round(n)));
    if (step !== n) notes.push(`${name} ${n} is not a step from ${MOVE_MIN} to ${MOVE_MAX}: used ${step}.`);
    if (step) out[name] = step;
  }
  return { ok: true, value: out };
}

function readNumber(key: string, v: unknown, notes: string[]): number | null {
  if (typeof v !== 'number' || !Number.isFinite(v)) {
    notes.push(`${key} should be a number: left as it was.`);
    return null;
  }
  const [lo, hi] = NUMBERS[key];
  const n = Math.min(hi, Math.max(lo, v));
  if (n !== v) notes.push(`${key} ${v} is past the end: used ${n}.`);
  return n;
}

/** The raw fields of a change: hold, filter, wave and the number settings. Anything else is listed and left out. */
function readSet(r: Record<string, unknown>, notes: string[]): Read<Record<string, unknown>> {
  const set: Record<string, unknown> = {};
  for (const key of Object.keys(r)) if (!KNOWN.has(key)) notes.push(`"${key.slice(0, 30)}" is not a sound setting: left out.`);
  for (const key of Object.keys(NUMBERS)) {
    if (r[key] === undefined) continue;
    const n = readNumber(key, r[key], notes);
    if (n !== null) set[key] = n;
  }
  if (r.hold !== undefined) {
    const h = r.hold === 'true' ? true : r.hold === 'false' ? false : r.hold;
    if (typeof h !== 'boolean') return { ok: false, message: 'hold should be true or false.' };
    set.hold = h;
  }
  if (r.filter !== undefined) {
    const f = typeof r.filter === 'string' ? FILTER_WORDS[tidyName(r.filter)] ?? tidyName(r.filter) : '';
    if (!FILTERS.includes(f)) return { ok: false, message: 'filter should be "low", "high" or "band".' };
    set.filter = f;
  }
  if (r.wave !== undefined && r.wave !== 'kit') {
    const w = typeof r.wave === 'string' ? WAVE_WORDS[tidyName(r.wave)] ?? tidyName(r.wave) : '';
    if (!ANSWER_WAVES.includes(w)) return { ok: false, message: `The wave "${String(r.wave).slice(0, 30)}" is not one the box has. Use ${ANSWER_WAVES.join(', ')}.` };
    set.wave = w;
  }
  if (r.pitch !== undefined) {
    if (typeof r.pitch === 'string' && tidyNote(r.pitch)) set.note = tidyNote(r.pitch);
    else if (typeof r.pitch === 'number' && r.pitch >= 20 && r.pitch <= 12000) set.pitch = r.pitch;
    else return { ok: false, message: 'pitch should be a note name like "C3" (or Hz from 20 to 12000).' };
  }
  if (r.drop !== undefined) {
    const d = r.drop && typeof r.drop === 'object' ? (r.drop as Record<string, unknown>) : null;
    if (r.drop === null) set.drop = null;
    else if (!d || typeof d.octaves !== 'number' || !Number.isFinite(d.octaves)) return { ok: false, message: 'drop should look like {"octaves": 2, "ms": 60}, or null.' };
    else {
      const ms = typeof d.ms === 'number' && Number.isFinite(d.ms) ? Math.min(2000, Math.max(1, d.ms)) : 60;
      set.drop = { octaves: Math.min(6, Math.max(-4, d.octaves)), ms };
    }
  }
  if (r.layer !== undefined) {
    if (r.layer === null) set.layer = null;
    else if (!r.layer || typeof r.layer !== 'object' || Array.isArray(r.layer)) return { ok: false, message: 'layer should be a group of settings, or null.' };
    else set.layer = r.layer;            // the resolver and the box check a layer's own fields
  }
  if (r.choke !== undefined) {
    if (r.choke === null || (typeof r.choke === 'string' && /^[a-z0-9_]{1,20}$/.test(r.choke))) set.choke = r.choke;
    else notes.push('choke should be a short group name: left out.');
  }
  for (const key of GROUPS) {
    if (r[key] === undefined) continue;
    if (r[key] === null || (typeof r[key] === 'object' && !Array.isArray(r[key]))) set[key] = r[key];
    else notes.push(`${key} should be a group of settings, or null: left out.`);
  }
  if (r.chord !== undefined) {
    if (r.chord === null || typeof r.chord === 'string') set.chord = r.chord;
    else notes.push('chord should be a name like "min7": left out.');
  }
  return { ok: true, value: set };
}

/** The note a change asks for: a note name (tidied), or null when it gives none. A number is refused. */
function readNote(raw: unknown): Read<string | null> {
  if (raw === undefined || raw === null) return { ok: true, value: null };
  const tidy = tidyNote(raw);
  if (tidy) return { ok: true, value: tidy };
  return { ok: false, message: `The note ${JSON.stringify(raw).slice(0, 20)} is not a note name. Write one like "C3", "F#2" or "Bb4" (C4 is middle C).` };
}

function readChange(raw: unknown, sounds: Record<string, SoundRecipe>, taken: string[], book: SoundBook, kit: Kit, notes: string[]): Read<SoundEdit[]> {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return { ok: false, message: 'Each change should be one JSON object like {"sound": "bass", "moves": {"bright": 1}}.' };
  const r = raw as Record<string, unknown>;
  const names = Object.keys(sounds);
  const presets = book.presets.map((p) => p.name);
  const moves = book.moves.map((m) => m.name);
  const targetKey = TARGET_KEYS.find((k) => typeof r[k] === 'string' && (r[k] as string).trim());
  // An old-style answer: a whole recipe with a wave and no name or preset. It becomes a new sound, as before.
  if (!targetKey && r.like === undefined && r.kit === undefined && r.wave !== undefined) {
    const old = parseRecipe(JSON.stringify(r), kit);
    if (!old.ok) return old;
    notes.push(...old.notes);
    const name = freshName([...names, ...taken]);
    return { ok: true, value: [{ sound: name, isNew: true, like: null, kit: null, note: null, moves: {}, set: {}, pad: null, recipe: old.recipe }] };
  }
  if (!targetKey) return { ok: false, message: `Each change needs "sound": the name of the sound to change. Your sounds: ${names.join(', ')}.` };
  const word = (r[targetKey] as string).trim();

  let like: string | null = null;
  if (r.like !== undefined && r.like !== null) {
    const name = typeof r.like === 'string' ? tidyName(r.like) : '';
    if (!presets.includes(name)) {
      return { ok: false, message: `There is no preset called "${String(r.like).slice(0, 30)}". Try "${closestOf(name || 'pluck', presets)}". The presets are ${presets.join(', ')}.` };
    }
    like = name;
  }
  let drum: string | null = null;
  if (r.kit !== undefined && r.kit !== null) {
    const problem = kitProblem(r.kit, kit);
    if (problem) return { ok: false, message: problem };
    drum = r.kit as string;
  }
  if (like && drum) return { ok: false, message: 'A change can start from a preset ("like") or a kit drum ("kit"), not both.' };
  const note = readNote(r.note);
  if (!note.ok) return note;
  const mv = readMoves(r.moves, moves, notes);
  if (!mv.ok) return mv;
  const set = readSet(r, notes);
  if (!set.ok) return set;
  if (typeof set.value.note === 'string' && !note.value) note.value = set.value.note as string;
  delete set.value.note;
  let pad: number | null = null;
  if (r.pad !== undefined && r.pad !== null) {
    if (typeof r.pad !== 'number' || !Number.isInteger(r.pad) || r.pad < 1 || r.pad > 16) return { ok: false, message: 'pad should be a whole number from 1 to 16 (pad 1 is bottom left).' };
    pad = r.pad - 1;
  }

  const found = targetKey === 'new' ? null : targets(word, names);
  if (!found) {
    const starts = like || drum || set.value.wave;
    if (!starts) {
      const near = closestOf(tidyName(word), names);
      const hint = near && editDistance(tidyName(word), near) <= 2 ? ` Did you mean "${near}"?` : '';
      return { ok: false, message: `There is no sound called "${word.slice(0, 30)}".${hint} Your sounds: ${names.join(', ')}. A new sound needs "like".` };
    }
    let name = tidyName(word).replace(/[^a-z0-9_]/g, '').replace(/^[^a-z]+/, '').slice(0, 16);
    if (!NEW_NAME.test(name) || names.includes(name) || taken.includes(name)) name = freshName([...names, ...taken], NEW_NAME.test(name) ? name : 'my_sound');
    if (name !== word) notes.push(`The new sound is called ${name}.`);
    taken.push(name);
    return { ok: true, value: [{ sound: name, isNew: true, like, kit: drum, note: note.value, moves: mv.value, set: set.value, pad, recipe: null }] };
  }
  if (found.length > 1 && pad !== null) return { ok: false, message: 'One pad can hold one sound: leave "pad" out when a change names many sounds.' };
  const nothing = !like && !drum && !note.value && !Object.keys(mv.value).length && !Object.keys(set.value).length && pad === null;
  if (nothing) return { ok: false, message: `That change to ${word.slice(0, 30)} has nothing in it. Give it a like, a note, moves or a setting.` };
  if (found.length === 1 && found[0] !== word) notes.push(`"${word.slice(0, 30)}" is the sound ${found[0]}.`);
  return {
    ok: true,
    value: found.map((name) => {
      const s = sounds[name];
      // A new preset on a sound keeps the sound's own note unless the change gives one (a melodic set of n1..n16 keeps
      // its tune). A drum, a noise sound and a recording have no note to keep.
      const keep = like && !note.value && s && !['kit', 'noise', 'clip'].includes(s.wave) ? (s.note && noteHz(s.note) !== null ? s.note : noteOf(s.pitch)) : null;
      return { sound: name, isNew: false, like, kit: drum, note: note.value ?? keep, moves: { ...mv.value }, set: { ...set.value }, pad, recipe: null };
    }),
  };
}

/**
 * Read a pasted Sounds answer into changes. Takes the first whole ```json block (or the whole reply when it is bare
 * JSON), with comments and trailing commas allowed. Every name is checked against a closed list: sounds in the
 * project, presets, moves and kit drums. A wrong name is refused with the closest right one, a number out of range is
 * pulled in and said in `notes`.
 */
export function parseSoundAnswer(reply: string, sounds: Record<string, SoundRecipe>, book: SoundBook = SOUND_BOOK, kit: Kit = KIT): SoundAnswer {
  const found = findBlock(reply, 'json');
  if (!found.code && found.cutOff) return { ok: false, message: 'That answer was cut off before the sound ended. Copy the whole answer.' };
  const text = found.code ?? reply.trim();
  let raw: unknown;
  try {
    raw = looseJson(text);
  } catch {
    // No fences: the JSON may sit inside the words. Try from the first { or [ to the last } or ].
    const start = text.search(/[[{]/);
    const end = Math.max(text.lastIndexOf('}'), text.lastIndexOf(']'));
    try {
      if (found.code || start < 0 || end <= start) throw new Error('no json');
      raw = looseJson(text.slice(start, end + 1));
    } catch {
      return { ok: false, message: "Could not read a sound from that answer. Ask your team's AI chat to reply with one JSON block." };
    }
  }
  const list = Array.isArray(raw) ? raw : [raw];
  if (!list.length) return { ok: false, message: 'That answer has no changes in it.' };
  if (list.length > MAX_CHANGES) return { ok: false, message: `That answer has ${list.length} changes. Ask for at most ${MAX_CHANGES} at a time.` };
  const notes: string[] = [];
  const taken: string[] = [];
  const edits: SoundEdit[] = [];
  for (const change of list) {
    const read = readChange(change, sounds, taken, book, kit, notes);
    if (!read.ok) return read;
    edits.push(...read.value);
  }
  const pads = edits.map((e) => e.pad).filter((p): p is number => p !== null);
  if (new Set(pads).size !== pads.length) return { ok: false, message: 'Two changes ask for the same pad. Give each sound its own pad.' };
  return { ok: true, edits, notes, words: proseOf(reply) };
}

export type EditResult = { ok: true; recipe: SoundRecipe; notes: string[] } | { ok: false; message: string };

/**
 * Work one change out into the sound's raw fields, through resolveSound (the same rules as the box's
 * project.normalize_sound). A change with a preset or a kit drum starts from it; any other change starts from the sound
 * as it is now. Then the note and the set fields go on, and the moves apply once to the result. like and moves are not
 * kept.
 */
export function resolveEdit(edit: SoundEdit, sounds: Record<string, SoundRecipe>, presets: Presets = PRESETS, kit: Kit = KIT): EditResult {
  if (edit.recipe) return { ok: true, recipe: edit.recipe, notes: [] };
  const before = edit.isNew ? null : sounds[edit.sound];
  let given: Record<string, unknown>;
  if (edit.kit) {
    const keep = before ? { volume: before.volume, ...(before.fx !== undefined ? { fx: before.fx } : {}) } : {};
    given = { ...keep, ...edit.set, wave: 'kit', kit: edit.kit };
  } else if (edit.like) {
    given = { ...edit.set, like: edit.like };
  } else if (before) {
    const now = structuredClone(before) as unknown as Record<string, unknown>;
    delete now.like;
    if ('pitch' in edit.set) delete now.note;
    given = { ...now, ...edit.set };
  } else {
    given = { ...edit.set };
  }
  if (edit.note) {
    if (given.wave === 'kit') given.pitch = noteHz(edit.note);    // a kit drum plays a note as its pitch
    else given.note = edit.note;
  }
  if (given.wave === 'kit') {
    delete given.note;
    for (const k of ['hold', 'filter', 'release_ms', 'resonance', 'attack_ms', 'drop', 'layer']) delete given[k];
  }
  given.moves = edit.moves;
  const out = resolveSound(given, presets, kit);
  if (!out.ok) return out;
  delete out.recipe.like;
  return out;
}
