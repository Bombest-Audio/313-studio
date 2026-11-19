// The AI helper's server side, as plain functions so it can be tested with no network. api/ask.ts wires in the real
// Claude client and the real counters. The browser never imports this file. It builds the prompt itself from the
// ask's fields (src/ai/packText.ts), so a team code only buys help with the box, not a free prompt.
import { buildPackText, readAskInput, type AskInput, type AskKind } from '../src/ai/packText.js';

export const MAX_BODY_BYTES = 40_000;
export const MODEL = 'claude-opus-5-5';
export function dailyLimit(value: string | undefined, fallback: number): number {
  const parsed = Number(value);
  return value && Number.isSafeInteger(parsed) && parsed > 0 ? parsed : fallback;
}
export const MIN_CODE_LENGTH = 8;
export const MAX_TOKENS: Record<AskKind, number> = {
  code: 4096,
  fix: 4096,
  explain: 1024,
  sound: 1024,
};

export const SYSTEM_PROMPT =
  'You are the AI helper inside 313 Studio, used by high school students (ages 14 to 18) at the D-Hack event. ' +
  'You help them program the 313 Box, a handheld beat machine that runs CircuitPython. ' +
  'Stay on that task. If a request is about something else, say so kindly in one sentence and offer to help with the box. ' +
  'Keep a friendly, plain tone. Never write harmful, hateful or sexual content. ' +
  'Follow the reply rules in the request exactly: when it asks for one code block or one JSON block, give exactly one.';

export interface AskBody {
  team: string;
  input: AskInput;
}

export interface AskDeps {
  teams: Set<string>;               // the allowed team codes, from teamCodes()
  setupProblem: string | null;      // from teamCodes(): set when TEAM_CODES is missing or too easy to guess
  cheatSheet: string;               // docs/box-api.md
  limit: number;                    // asks per team per day
  globalLimit: number;              // asks across all teams per day
  failLimit: number;                // wrong team codes per network address per hour, then that address waits
  count: (team: string) => Promise<number>;  // adds one ask for this team today and returns the new total
  countGlobal: () => Promise<number>;
  // Wrong codes per address this hour. Every ask adds one first (one atomic INCR) and a right code takes it back, so
  // a burst of guesses cannot all slip past the limit before any of them is counted.
  // Adds one and returns the new total, plus undo() to take back that same one (same hour's counter, even if the
  // hour has changed since).
  addAttempt: (who: string) => Promise<{ total: number; undo: () => Promise<void> }>;
  complete: (pack: string, kind: AskKind) => Promise<{ text: string; refused: boolean }>;
}

export interface AskResult {
  status: number;
  body: { reply: string } | { error: string };
}

/**
 * Read TEAM_CODES (comma separated). A code shorter than MIN_CODE_LENGTH can be guessed, so the helper refuses to run
 * until the cards use long random codes (scripts/team-codes.mjs makes them). The problem text never names a code.
 */
export function teamCodes(value: string | undefined): { teams: Set<string>; problem: string | null } {
  const codes = (value ?? '').split(',').map((c) => c.trim().toUpperCase()).filter(Boolean);
  if (!codes.length) return { teams: new Set(), problem: 'TEAM_CODES is not set.' };
  const short = codes.filter((c) => c.length < MIN_CODE_LENGTH).length;
  if (short) return { teams: new Set(), problem: `${short} team code(s) are shorter than ${MIN_CODE_LENGTH} characters.` };
  return { teams: new Set(codes), problem: null };
}

export function parseBody(raw: string): AskBody | null {
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (typeof data !== 'object' || data === null) return null;
  const team = (data as Record<string, unknown>).team;
  if (typeof team !== 'string') return null;
  const input = readAskInput(data);
  return input ? { team: team.trim().toUpperCase(), input } : null;
}

/** Anything that goes wrong becomes a sentence a student can act on. Nothing here echoes an error from Claude. */
export function friendlyFailure(error: unknown): AskResult {
  const status = typeof error === 'object' && error !== null && 'status' in error ? Number((error as { status: unknown }).status) : 0;
  if (status === 429 || status === 529) return { status: 503, body: { error: 'The helper is busy. Wait ten seconds and try again.' } };
  if (status >= 500) return { status: 503, body: { error: 'The helper is having a problem. Try again in a minute, or use Copy prompt.' } };
  return { status: 500, body: { error: 'The helper could not answer. Try again, or use Copy prompt.' } };
}

/** `who` is the caller's network address, used only to slow down guessing team codes. */
export async function handleAsk(raw: string, deps: AskDeps, who: string): Promise<AskResult> {
  if (deps.setupProblem) return { status: 503, body: { error: 'The helper is not set up yet. Ask a mentor, or use Copy prompt.' } };
  if (new TextEncoder().encode(raw).length > MAX_BODY_BYTES) {
    return { status: 413, body: { error: 'That request is too big. Ask about a smaller part of your code.' } };
  }
  const body = parseBody(raw);
  if (!body) {
    return { status: 400, body: { error: 'Part of that ask is missing or too long. Ask about a smaller part of your code.' } };
  }
  try {
    const attempt = await deps.addAttempt(who);
    const known = deps.teams.has(body.team);
    if (known) await attempt.undo();
    if (attempt.total > deps.failLimit) {
      return { status: 429, body: { error: 'Too many wrong team codes from this Wi-Fi. Ask a mentor, or use Copy prompt.' } };
    }
    if (!known) return { status: 401, body: { error: 'That team code is not right. Check the card a mentor gave you.' } };
    const used = await deps.count(body.team);
    if (used > deps.limit) {
      return { status: 429, body: { error: 'Your team used all its asks for today. Ask a mentor.' } };
    }
    const globalUsed = await deps.countGlobal();
    if (globalUsed > deps.globalLimit) {
      return { status: 429, body: { error: 'The helper used all its asks for today. Ask a mentor, or use Copy prompt.' } };
    }
    const pack = buildPackText(body.input, deps.cheatSheet);
    const { text, refused } = await deps.complete(pack, body.input.kind);
    if (refused) {
      return { status: 200, body: { reply: 'The helper cannot help with that one. Try asking about your box in a different way.' } };
    }
    if (!text.trim()) return { status: 502, body: { error: 'The helper sent back nothing. Try again.' } };
    return { status: 200, body: { reply: text } };
  } catch (error) {
    return friendlyFailure(error);
  }
}
