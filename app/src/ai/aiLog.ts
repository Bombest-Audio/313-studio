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

export function addEntry(log: AiLogEntry[], entry: AiLogEntry): AiLogEntry[] {
  return [...log, entry];
}

/** An answer counts as "used" only when the team accepted it. */
export function acceptedCount(log: AiLogEntry[]): number {
  return log.filter((e) => e.accepted).length;
}

function describeOutcome(e: AiLogEntry): string {
  if (e.kind === 'outside') return e.kept?.trim() ? `Kept: ${e.kept.trim()}` : 'Kept nothing.';
  if (e.kind === 'explain') return 'Read the explanation.';
  if (!e.accepted) return 'Did not use the answer.';
  return `Used the answer: ${e.added} lines added, ${e.removed} removed.`;
}

export function exportAiLog(teamName: string, log: AiLogEntry[]): string {
  const lines = [`AI log for ${teamName}`, `${log.length} questions, ${acceptedCount(log)} answers used`, ''];
  log.forEach((e, i) => {
    // an imported log can come from another app version, so read each value defensively
    lines.push(`${i + 1}. ${new Date(e.at).toLocaleString()} · ${KIND_WORDS[e.kind] ?? 'Asked an AI'}`);
    lines.push(`   Asked: ${String(e.request ?? '').trim() || '(nothing written)'}`);
    lines.push(`   ${describeOutcome(e)}`);
  });
  return lines.join('\n') + '\n';
}
