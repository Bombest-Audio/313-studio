// The AI log: what a team asked the AI, and what they kept. Judges give 15% for use of AI, so it exports as plain text.
import type { AiLogEntry } from './promptPack';

const KIND_WORDS: Record<AiLogEntry['kind'], string> = {
  code: 'Asked for code',
  explain: 'Asked for an explanation',
  sound: 'Asked for a sound',
  fix: 'Asked for a fix',
  outside: "Asked their team's AI chat",
};

/** Longest text an outside entry keeps. */
const ENTRY_MAX = 1000;

/** An entry for AI the app did not see: what the team asked their own AI chat, and what they kept. */
export function outsideEntry(request: string, kept: string, at: Date = new Date()): AiLogEntry {
  const keptText = kept.trim().slice(0, ENTRY_MAX);
  return { at: at.toISOString(), kind: 'outside', request: request.trim().slice(0, ENTRY_MAX), accepted: keptText !== '', added: 0, removed: 0, kept: keptText };
}

const logText = (v: unknown): string =>
  typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean' ? String(v) : '';

const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : 0);

/** A safe AI log from any value (an imported file, an old stored log): entries without a time, kind and request are
 *  dropped, and every other value is read as the type it should be. */
export function readAiLog(raw: unknown): AiLogEntry[] {
  if (!Array.isArray(raw)) return [];
  const out: AiLogEntry[] = [];
  for (const e of raw) {
    if (!e || typeof e !== 'object') continue;
    const r = e as Record<string, unknown>;
    if (typeof r.at !== 'string' || typeof r.kind !== 'string' || typeof r.request !== 'string') continue;
    const entry: AiLogEntry = {
      at: r.at, kind: r.kind as AiLogEntry['kind'], request: r.request.slice(0, ENTRY_MAX),
      accepted: r.accepted === true, added: num(r.added), removed: num(r.removed),
    };
    if (r.kept !== undefined && r.kept !== null) entry.kept = logText(r.kept).slice(0, ENTRY_MAX);
    if (typeof r.id === 'string' && r.id) entry.id = r.id.slice(0, 64);
    if (entry.kind === 'outside') entry.accepted = !!entry.kept?.trim();
    out.push(entry);
  }
  return out;
}

export function addEntry(log: AiLogEntry[], entry: AiLogEntry): AiLogEntry[] {
  return [...log, entry];
}

/** An entry for a prompt the team just copied: asked, not used yet. `id` lets accepting its answer find it again. */
export function askedEntry(kind: Exclude<AiLogEntry['kind'], 'outside'>, request: string, id: string, at: Date = new Date()): AiLogEntry {
  return { at: at.toISOString(), kind, request: request.trim().slice(0, ENTRY_MAX), accepted: false, added: 0, removed: 0, id };
}

/**
 * The team accepted an answer. Mark the entry made when its prompt was copied as used. With no such entry (the log was
 * imported since, or the answer came from a prompt copied elsewhere), add a used entry so the answer still counts.
 */
export type UsedAnswer = { kind: Exclude<AiLogEntry['kind'], 'outside'>; request: string; added: number; removed: number };
export type MarkUsed = (id: string | null, used: UsedAnswer) => void;

export function markUsed(log: AiLogEntry[], id: string | null, used: UsedAnswer, at: Date = new Date()): AiLogEntry[] {
  const i = id ? log.findIndex((e) => e.id === id) : -1;
  if (i >= 0) {
    const next = log.slice();
    next[i] = { ...next[i], accepted: true, added: used.added, removed: used.removed };
    return next;
  }
  return [...log, { at: at.toISOString(), kind: used.kind, request: used.request.trim().slice(0, ENTRY_MAX), accepted: true, added: used.added, removed: used.removed }];
}

/** An answer counts as "used" only when the team accepted it. */
export function acceptedCount(log: AiLogEntry[]): number {
  return log.filter((e) => e.accepted).length;
}

function describeOutcome(e: AiLogEntry): string {
  if (e.kind === 'outside') {
    const kept = logText(e.kept).trim();
    return kept ? `Kept: ${kept}` : 'Kept nothing.';
  }
  if (e.kind === 'explain') return 'Read the explanation.';
  if (!e.accepted) return 'Did not use the answer.';
  if (e.kind === 'sound') return 'Used the answer: added the sound.';
  return `Used the answer: ${e.added} lines added, ${e.removed} removed.`;
}

export function exportAiLog(teamName: string, log: AiLogEntry[]): string {
  const lines = [`AI log for ${teamName}`, `${log.length} questions, ${acceptedCount(log)} answers used`, ''];
  log.forEach((e, i) => {
    // an imported log can come from another app version, so read each value defensively
    lines.push(`${i + 1}. ${new Date(e.at).toLocaleString()} · ${Object.hasOwn(KIND_WORDS, e.kind) ? KIND_WORDS[e.kind] : 'Asked an AI'}`);
    lines.push(`   Asked: ${logText(e.request).trim() || '(nothing written)'}`);
    lines.push(`   ${describeOutcome(e)}`);
  });
  return lines.join('\n') + '\n';
}
