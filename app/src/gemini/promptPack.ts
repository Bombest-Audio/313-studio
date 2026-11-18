// The Gemini hand-off. The app never calls Gemini itself: it copies a prompt pack to the clipboard and opens
// gemini.google.com in a new tab; the student pastes the reply back and we show it as a diff.
import cheatSheet from '../../../docs/box-api.md?raw';
import type { Project } from '../project/types';

export const GEMINI_URL = 'https://gemini.google.com/app';

export interface PackInput {
  request: string;
  code: string;                 // current my_box.py
  project: Project;
  error?: { message: string; traceback: string; line: number | null };
  kind?: 'code' | 'explain' | 'sound';
  selection?: string;           // for "explain"
}

function projectSummary(p: Project): string {
  const pads = p.pads.map((s, i) => `${i}:${s ?? '-'}`).join(' ');
  return [
    `Starting point: ${p.personality}`,
    `Sounds: ${Object.keys(p.sounds).join(', ')}`,
    `Pads (0-15, 0 = bottom left): ${pads}`,
    `Tempo ${p.beat.tempo} BPM, ${p.beat.patterns.length} pattern(s)`,
    `Knobs: TONE -> ${p.knobs.tone.target}, DECAY -> ${p.knobs.decay.target}, FX -> ${p.knobs.fx.target}`,
    `Tilt left/right -> ${p.moves.tilt_x.target}; shake -> ${p.moves.shake}; swipes -> up ${p.hand.swipe_up}, down ${p.hand.swipe_down}, left ${p.hand.swipe_left}, right ${p.hand.swipe_right}`,
  ].join('\n');
}

export function buildPack(input: PackInput): string {
  const kind = input.kind ?? 'code';
  const parts: string[] = [];
  parts.push('You are helping a high school team at D-Hack program their 313 Box, a handheld beat machine that runs CircuitPython.');
  parts.push('The box already runs an engine that plays pads, the beat and the knobs. The team adds behaviour in one file, my_box.py, using only the `box` API below.');
  if (kind === 'code') {
    parts.push(
      'Rules for your answer:\n' +
        '1. Reply with ONE complete my_box.py in a single ```python code block (keep everything that already works).\n' +
        '2. Use only the box API described below and plain Python. No other imports, no while True loops, no time.sleep.\n' +
        '3. After the code, give at most three short bullets saying what you changed, in words a 15-year-old would use.',
    );
  } else if (kind === 'explain') {
    parts.push('Explain the selected lines to a high schooler in 3-5 short sentences. Do not rewrite the code.');
  } else {
    parts.push(
      'Design a sound. Reply with ONE JSON object in a ```json block using these fields: ' +
        'wave (sine|triangle|square|saw|noise), pitch (Hz), drop ({"octaves":n,"ms":n} or null), attack_ms, decay_ms, ' +
        'tone_hz (0 = off), volume (0-1), layer (null or {"wave","pitch","decay_ms","volume"}). Then one sentence on why it sounds that way.',
    );
  }
  parts.push(`## What the team wants\n${input.request.trim() || '(not written yet)'}`);
  if (input.error) {
    parts.push(`## The error they got\n${input.error.message}\n\nTraceback:\n${input.error.traceback.trim()}`);
  }
  if (input.selection) parts.push(`## Selected lines\n\`\`\`python\n${input.selection}\n\`\`\``);
  parts.push(`## Their project\n${projectSummary(input.project)}`);
  parts.push(`## Their my_box.py now\n\`\`\`python\n${input.code.trimEnd()}\n\`\`\``);
  parts.push(`## The box API\n${cheatSheet.trim()}`);
  return parts.join('\n\n');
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
