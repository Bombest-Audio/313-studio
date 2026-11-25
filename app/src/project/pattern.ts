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

/** What keeps the Beat page on one pattern: a mouse or finger over the squares, the keyboard in them, or a click a
 *  moment ago. So the pattern never changes under a hand, and a click lands in the pattern the team sees. */
export interface Hold {
  pattern: number;
  over: boolean;
  keys: boolean;
  until: number;       // ms
}

const isHeld = (hold: Hold | null, now: number): hold is Hold => !!hold && (hold.over || hold.keys || now < hold.until);

/** The hold after a hand came to the squares of pattern `shown` (on) or left them. */
export function grip(hold: Hold | null, shown: number, part: 'over' | 'keys', on: boolean, now: number): Hold {
  const base = isHeld(hold, now) ? hold : { pattern: shown, over: false, keys: false, until: 0 };
  return { ...base, [part]: on };
}

/** The hold after a click in pattern `shown`. */
export function clicked(hold: Hold | null, shown: number, now: number): Hold {
  return { over: false, keys: false, ...hold, pattern: shown, until: now + HOLD_MS };
}

/** The pattern the Beat page shows: the one the team has its hands on, else the one the box is on, else the project's.
 *  onBox is null until the box says. A pattern this page does not have yet is never shown. */
export function shownPattern(beat: { current: number; patterns: unknown[] }, onBox: number | null, hold: Hold | null, now: number): number {
  const has = (n: number) => n >= 0 && n < beat.patterns.length;
  if (isHeld(hold, now) && has(hold.pattern)) return hold.pattern;
  return onBox !== null && has(onBox) ? onBox : beat.current;
}

/** One square clicked on the Beat page. */
export interface Click {
  pattern: number;
  sound: string;
  step: number;
}

/** The rows these clicks change, as [path, row], starting from the patterns as they are now. Each row comes once, so
 *  two clicks in one row both count. */
export function rowsAfter(patterns: Record<string, string>[], clicks: Click[]): [string, string][] {
  const rows = new Map<string, string>();
  for (const { pattern, sound, step } of clicks) {
    const path = `beat.patterns.${pattern}.${sound}`;
    rows.set(path, toggleStep(rows.get(path) ?? patterns[pattern]?.[sound], step));
  }
  return [...rows];
}

/** How many steps are switched on across every sound in one pattern. */
export function countSteps(pattern: Record<string, string>): number {
  return Object.values(pattern).reduce((n, row) => n + [...row].filter((c) => c === 'x').length, 0);
}
