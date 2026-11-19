// The prompt pack: everything an AI needs to help with the box. "Copy prompt" puts it on the clipboard for any AI
// chat. The AI helper builds the same pack on the server from the same AskInput (packText.ts), so the browser never
// sends prompt text of its own. Either way the reply comes back as text and we show it as a diff.
import cheatSheet from '../../../docs/box-api.md?raw';
import { buildPackText, type AskInput } from './packText';

export function buildPack(input: AskInput): string {
  return buildPackText(input, cheatSheet);
}

/** Pull the first fenced block of the given language out of a reply; fall back to the whole reply if it looks like code. */
export function extractBlock(reply: string, lang: 'python' | 'json' = 'python'): string | null {
  const fence = new RegExp('```' + lang + '\\s*\\n([\\s\\S]*?)```', 'i');
  const m = reply.match(fence) ?? reply.match(/```\s*\n([\s\S]*?)```/);
  if (m) return m[1].replace(/\s+$/, '') + '\n';
  if (lang === 'python' && /^\s*(import box|@box\.)/m.test(reply)) return reply.trim() + '\n';
  return null;
}

export type DiffLine = { type: 'same' | 'add' | 'del'; text: string };

/** Line diff via longest common subsequence. Fine for files of a few hundred lines. */
export function lineDiff(before: string, after: string): DiffLine[] {
  const a = before.replace(/\s+$/, '').split('\n');
  const b = after.replace(/\s+$/, '').split('\n');
  const n = a.length;
  const m = b.length;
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
  kind: 'code' | 'explain' | 'sound' | 'fix';
  request: string;
  accepted: boolean;
  added: number;
  removed: number;
}
