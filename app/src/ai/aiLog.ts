// The AI log: what a team asked Gemini, and what they kept. Judges give 15% for use of AI, so it exports as plain text.
import type { AiLogEntry } from '../gemini/promptPack';

const KIND_WORDS: Record<AiLogEntry['kind'], string> = {
  code: 'Asked for code',
  explain: 'Asked for an explanation',
  sound: 'Asked for a sound',
  fix: 'Asked for a fix',
};

export function addEntry(log: AiLogEntry[], entry: AiLogEntry): AiLogEntry[] {
  return [...log, entry];
}

/** An answer counts as "used" only when the team accepted it. */
export function acceptedCount(log: AiLogEntry[]): number {
  return log.filter((e) => e.accepted).length;
}

function describeOutcome(e: AiLogEntry): string {
  if (e.kind === 'explain') return 'Read the explanation.';
  if (!e.accepted) return 'Did not use the answer.';
  return `Used the answer: ${e.added} lines added, ${e.removed} removed.`;
}

export function exportAiLog(teamName: string, log: AiLogEntry[]): string {
  const lines = [`AI log for ${teamName}`, `${log.length} questions, ${acceptedCount(log)} answers used`, ''];
  log.forEach((e, i) => {
    lines.push(`${i + 1}. ${new Date(e.at).toLocaleString()} · ${KIND_WORDS[e.kind]}`);
    lines.push(`   Asked: ${e.request.trim() || '(nothing written)'}`);
    lines.push(`   ${describeOutcome(e)}`);
  });
  return lines.join('\n') + '\n';
}
