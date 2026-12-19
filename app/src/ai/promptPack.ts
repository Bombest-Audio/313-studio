// The prompt pack: everything an AI needs to help with the box. "Copy prompt for your team's AI chat" puts it on the
// clipboard. The team pastes the answer back, and the Code page shows the code block in it as a diff to accept.
import cheatSheet from '../../../docs/box-api.md?raw';
import presetsJson from '../../../docs/presets.json';
import soundWords from '../../../docs/sound-words.md?raw';
import { KIT } from '../project/soundRecipe';
import { apiSection, buildStudentData, INTRO, kindRules, buildPackText, type AskInput } from './packText';
import { bookFrom, type SoundBook } from './soundWords';

/** The presets, moves and word table every Sounds prompt and answer use (docs/presets.json, docs/sound-words.md). */
export const SOUND_BOOK: SoundBook = bookFrom(presetsJson, soundWords);

/** Each kit drum's own pitch, for the "Each sound" line of a prompt (projectFacts). */
export const KIT_ROOTS: Record<string, number> = Object.fromEntries(KIT.names.map((n) => [n, KIT.voices[n].root_hz]));

export function buildPack(input: AskInput): string {
  return buildPackText(input, cheatSheet, KIT.names, SOUND_BOOK);
}

/** "Copy the box API": the code rules, the team's project and my_box.py, and the whole API, with no request. The
 *  team pastes it into any AI chat once, then asks in their own words. The answer still pastes back as a diff. */
export const API_PACK_ASK =
  'The team will type what they want in their next message. Reply now with one word: Ready. ' +
  'Then answer every message after it by the rules above.';

export function buildApiPack(input: Omit<AskInput, 'kind' | 'request'>): string {
  const data = buildStudentData({ ...input, kind: 'code', request: '(they will ask in their next message)' });
  return [INTRO, kindRules('code', KIT.names, SOUND_BOOK), data, apiSection(cheatSheet), API_PACK_ASK].join('\n\n');
}

export { extractBlock, findBlock, proseOf, type FoundBlock } from './replyBlocks';

export type DiffLine = { type: 'same' | 'add' | 'del'; text: string };

/** Line diff via longest common subsequence. Bound the work for pasted files and preserve equal edges. */
export function lineDiff(before: string, after: string): DiffLine[] {
  const a = before.replace(/\s+$/, '').split('\n');
  const b = after.replace(/\s+$/, '').split('\n');
  const n = a.length;
  const m = b.length;
  if ((n + 1) * (m + 1) > 1_000_000) {
    let first = 0;
    while (first < n && first < m && a[first] === b[first]) first++;
    let tail = 0;
    while (tail < n - first && tail < m - first && a[n - tail - 1] === b[m - tail - 1]) tail++;
    return [
      ...a.slice(0, first).map((text): DiffLine => ({ type: 'same', text })),
      ...a.slice(first, n - tail).map((text): DiffLine => ({ type: 'del', text })),
      ...b.slice(first, m - tail).map((text): DiffLine => ({ type: 'add', text })),
      ...b.slice(m - tail).map((text): DiffLine => ({ type: 'same', text })),
    ];
  }
  const lcs = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--)
    for (let j = m - 1; j >= 0; j--) lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
  const out: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      out.push({ type: 'same', text: a[i] });
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) out.push({ type: 'del', text: a[i++] });
    else out.push({ type: 'add', text: b[j++] });
  }
  while (i < n) out.push({ type: 'del', text: a[i++] });
  while (j < m) out.push({ type: 'add', text: b[j++] });
  return out;
}

export interface AiLogEntry {
  at: string;              // ISO time
  kind: 'code' | 'explain' | 'sound' | 'fix' | 'outside';   // outside: asked their team's AI chat, written in by hand
  request: string;
  accepted: boolean;
  added: number;
  removed: number;
  kept?: string;           // outside only: what the team kept or changed
  id?: string;             // set when a prompt is copied, so accepting its answer marks that same entry used
}
