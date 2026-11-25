// Small helpers for one pattern row, a string like "x...x...x..x....".
import { STEPS } from './types';

export function toggleStep(row: string | undefined, step: number): string {
  const chars = (row ?? '.'.repeat(STEPS)).padEnd(STEPS, '.').split('');
  chars[step] = chars[step] === 'x' ? '.' : 'x';
  return chars.join('');
}

/** Two patterns with the same key sound the same: row order and empty rows do not count. */
export function patternKey(pattern: Record<string, string>): string {
  return JSON.stringify(Object.keys(pattern).sort().flatMap((name) => {
    const hits = [...pattern[name]].flatMap((step, index) => step === 'x' ? [index] : []);
    return hits.length ? [[name, hits]] : [];
  }));
}

/** How long the Beat page stays on the pattern a team just clicked in before it follows the box again. */
export const HOLD_MS = 4000;

/** The pattern the Beat page shows: the one the team is clicking in, else the one the box is on, else the project's.
 *  onBox is null until the box says. A pattern this page does not have yet is never shown. */
export function shownPattern(
  beat: { current: number; patterns: unknown[] }, onBox: number | null,
  held: { pattern: number; until: number } | null, now: number,
): number {
  const has = (n: number) => n >= 0 && n < beat.patterns.length;
  if (held && now < held.until && has(held.pattern)) return held.pattern;
  return onBox !== null && has(onBox) ? onBox : beat.current;
}

/** How many steps are switched on across every sound in one pattern. */
export function countSteps(pattern: Record<string, string>): number {
  return Object.values(pattern).reduce((n, row) => n + [...row].filter((c) => c === 'x').length, 0);
}
