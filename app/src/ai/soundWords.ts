// The sound vocabulary the Sounds prompt and the answer reader share: the presets (docs/presets.json), the moves, the
// word table (docs/sound-words.md) and note names. Pure: no Vite or DOM imports, so the tests and the prompt read the
// same data the same way (promptPack.ts passes the files in).

/** One preset as the app knows it. `sound` is a project.json recipe with a note name instead of a pitch. */
export interface PresetInfo {
  name: string;
  family: string;
  tags: string[];
  about: string;
  sound: Record<string, unknown>;
}

export interface MoveInfo {
  name: string;
  about: string;
}

export interface SoundBook {
  presets: PresetInfo[];
  moves: MoveInfo[];
  words: WordRow[];
}

/** One row of the word table: the students' words, what to write (closed tokens), and an optional thing to say. */
export interface WordRow {
  words: string;
  write: string[];
  say: string;
}

/** Moves are whole numbers from -3 to 3: steps from how the sound is now. */
export const MOVE_MIN = -3;
export const MOVE_MAX = 3;

const TOKEN = /^[a-z][a-z0-9_]{1,15}$/;
/** Text the prompt may carry from the trusted docs: one line of plain words, no backticks or markup. */
const PLAIN = /^[A-Za-z0-9 ,.'()&:+/-]*$/;

function plain(x: unknown, max: number): string | null {
  return typeof x === 'string' && x.length <= max && PLAIN.test(x) ? x : null;
}

/** Read presets.json into what the app uses. A preset whose name, family or text is not a plain token is left out. */
export function readPresets(raw: unknown): { presets: PresetInfo[]; moves: MoveInfo[] } {
  const r = raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : {};
  const presets: PresetInfo[] = [];
  for (const p of Array.isArray(r.presets) ? r.presets : []) {
    if (!p || typeof p !== 'object') continue;
    const q = p as Record<string, unknown>;
    const about = plain(q.about, 80);
    if (typeof q.name !== 'string' || !TOKEN.test(q.name) || typeof q.family !== 'string' || !TOKEN.test(q.family)) continue;
    if (about === null || !q.sound || typeof q.sound !== 'object' || presets.some((x) => x.name === q.name)) continue;
    const tags = Array.isArray(q.tags) ? q.tags.filter((t): t is string => typeof t === 'string' && TOKEN.test(t)) : [];
    presets.push({ name: q.name, family: q.family, tags, about, sound: q.sound as Record<string, unknown> });
  }
  const moves: MoveInfo[] = [];
  for (const m of Array.isArray(r.moves) ? r.moves : []) {
    const q = m && typeof m === 'object' ? (m as Record<string, unknown>) : {};
    const about = plain(q.about, 80);
    if (typeof q.name === 'string' && TOKEN.test(q.name) && about !== null) moves.push({ name: q.name, about });
  }
  return { presets, moves };
}

const WAVE_WORDS = ['sine', 'triangle', 'square', 'saw', 'pulse', 'warm', 'dirty', 'organ', 'chip_tri', 'pulse12'];

/** Is one Write token from the word table a real instruction: a preset, a move, a note, a setting? */
export function writeTokenOk(token: string, presets: readonly string[], moves: readonly string[]): boolean {
  const like = token.match(/^like ([a-z0-9_]+)$/);
  if (like) return presets.includes(like[1]);
  const move = token.match(/^([a-z]+) ([+-][1-3])$/);
  if (move) return moves.includes(move[1]);
  return ['note lower', 'note higher', 'volume up', 'volume down', 'hold true', 'hold false', 'filter low', 'filter high',
    'filter band', 'not on the box yet'].includes(token) || WAVE_WORDS.some((w) => token === `wave ${w}`);
}

/**
 * Read the word table out of docs/sound-words.md: every row "| words | write | say |" under the table header. A row
 * whose Write tokens name a preset or move that does not exist, or whose text is not plain, is left out (the test
 * fails on it), so the prompt never tells the AI to write a name the app would refuse.
 */
export function readWords(md: string, presets: readonly string[], moves: readonly string[]): WordRow[] {
  const rows: WordRow[] = [];
  let inTable = false;
  for (const line of md.split('\n')) {
    const cells = line.trim().match(/^\|(.*)\|$/)?.[1].split('|').map((c) => c.trim());
    if (!cells) {
      inTable = false;
      continue;
    }
    if (cells[0] === 'Student says') {
      inTable = true;
      continue;
    }
    if (!inTable || /^-+$/.test(cells[0]) || cells.length < 2) continue;
    const words = plain(cells[0], 120);
    const say = plain(cells[2] ?? '', 160);
    const write = cells[1].split(',').map((t) => t.trim()).filter(Boolean);
    if (!words || say === null || !write.length || !write.every((t) => writeTokenOk(t, presets, moves))) continue;
    rows.push({ words, write, say });
  }
  return rows;
}

export function bookFrom(presetsJson: unknown, wordsMd: string): SoundBook {
  const { presets, moves } = readPresets(presetsJson);
  return { presets, moves, words: readWords(wordsMd, presets.map((p) => p.name), moves.map((m) => m.name)) };
}

// ---------- note names ----------

const NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];

/** The note name nearest a pitch in Hz ("A1" for 55), with sharps, held to C0..B8: the rule of noteOf() in
 *  project/soundRecipe.ts, here so the prompt text stays free of Vite imports. Null for a pitch that is not a positive
 *  number. */
export function noteName(hz: unknown): string | null {
  if (typeof hz !== 'number' || !Number.isFinite(hz) || hz <= 0) return null;
  const n = Math.min(119, Math.max(12, Math.round(69 + 12 * Math.log2(hz / 440))));
  return `${NAMES[n % 12]}${Math.floor(n / 12) - 1}`;
}
