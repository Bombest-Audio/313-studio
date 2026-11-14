// Small helpers for one pattern row, a string like "x...x...x..x....".
import { STEPS } from './types';

export function toggleStep(row: string | undefined, step: number): string {
  const chars = (row ?? '.'.repeat(STEPS)).padEnd(STEPS, '.').split('');
  chars[step] = chars[step] === 'x' ? '.' : 'x';
  return chars.join('');
}

/** How many steps are switched on across every sound in one pattern. */
export function countSteps(pattern: Record<string, string>): number {
  return Object.values(pattern).reduce((n, row) => n + [...row].filter((c) => c === 'x').length, 0);
}
