// Reading the fenced blocks of a reply. Pure text code with no Vite imports, so the browser (src/ai/promptPack.ts) and
// the AI helper server (api/_ask.ts, which checks a reply before sending it on) read replies the same way.

interface FencedBlock {
  lang: string;
  body: string;
  closed: boolean;
}

/**
 * Walk a reply line by line and collect its fenced blocks. A fence closes only on a line of at least as many backticks
 * as it opened with, so a block whose code mentions ``` stays whole. A fence that never closes comes back with
 * closed = false: the reply was cut off (or pasted in part), and its code is not all there.
 */
function fencedBlocks(reply: string): { blocks: FencedBlock[]; prose: string } {
  const blocks: FencedBlock[] = [];
  const prose: string[] = [];
  let open: { mark: number; lang: string; lines: string[] } | null = null;
  for (const line of reply.split('\n')) {
    if (open) {
      const close = line.match(/^\s*(`{3,})\s*$/);
      if (close && close[1].length >= open.mark) {
        blocks.push({ lang: open.lang, body: open.lines.join('\n'), closed: true });
        open = null;
      } else open.lines.push(line);
      continue;
    }
    const start = line.match(/^\s*(`{3,})\s*([A-Za-z0-9_+-]*)\s*$/);
    if (start) open = { mark: start[1].length, lang: start[2].toLowerCase(), lines: [] };
    else prose.push(line);
  }
  if (open) blocks.push({ lang: open.lang, body: open.lines.join('\n'), closed: false });
  return { blocks, prose: prose.join('\n').trim() };
}

export interface FoundBlock {
  code: string | null;      // the block, ending in one newline, or null when there is none to use
  cutOff: boolean;          // a block was opened but never closed, so what is there is only part of the answer
}

/**
 * Pull the first complete fenced block of the given language (or an untagged one) out of a reply. An unclosed fence is
 * never returned: it is the cut-off tail of an answer, and accepting it would delete the rest of a team's file.
 * With no fences at all, a python reply that is plainly code is taken whole.
 */
export function findBlock(reply: string, lang: 'python' | 'json' = 'python'): FoundBlock {
  const { blocks } = fencedBlocks(reply);
  const done = blocks.filter((b) => b.closed);
  const hit = done.find((b) => b.lang === lang) ?? done.find((b) => b.lang === '');
  if (hit) return { code: hit.body.replace(/\s+$/, '') + '\n', cutOff: false };
  if (blocks.length) return { code: null, cutOff: blocks.some((b) => !b.closed) };
  if (lang === 'python' && /^\s*(import box|@box\.)/m.test(reply)) return { code: reply.trim() + '\n', cutOff: false };
  return { code: null, cutOff: false };
}

export function extractBlock(reply: string, lang: 'python' | 'json' = 'python'): string | null {
  return findBlock(reply, lang).code;
}

/** The words of a reply with its code blocks taken out: the bullets after the code, or an answer that had no code. */
export function proseOf(reply: string): string {
  return fencedBlocks(reply).prose;
}

/** True when the reply has a closed block of exactly this language tag with something in it. The server's gate: no bare
 *  fences, no whole-reply fallback, no block that was cut off. */
export function hasClosedFence(reply: string, lang: 'python' | 'json'): boolean {
  return fencedBlocks(reply).blocks.some((b) => b.closed && b.lang === lang && b.body.trim() !== '');
}
