// The AI helper's server side, as plain functions so it can be tested with no network. api/ask.ts wires in the real
// Claude client and the real counter. This file never touches app/src, so the browser bundle cannot pull it in.

export const MAX_BODY_BYTES = 40_000;
export const MODEL = 'claude-opus-5-5';
export function dailyLimit(value: string | undefined, fallback: number): number {
  const parsed = Number(value);
  return value && Number.isSafeInteger(parsed) && parsed > 0 ? parsed : fallback;
}
export const MAX_TOKENS: Record<AskBody['kind'], number> = {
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
  kind: 'code' | 'explain' | 'sound' | 'fix';
  pack: string;
}

export interface AskDeps {
  teams: Set<string>;               // the allowed team codes
  limit: number;                    // asks per team per day
  globalLimit: number;              // asks across all teams per day
  count: (team: string) => Promise<number>;  // adds one ask for this team today and returns the new total
  countGlobal: () => Promise<number>;
  complete: (pack: string, kind: AskBody['kind']) => Promise<{ text: string; refused: boolean }>;
}

export interface AskResult {
  status: number;
  body: { reply: string } | { error: string };
}

const KINDS = new Set(['code', 'explain', 'sound', 'fix']);

export function parseBody(raw: string): AskBody | null {
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (typeof data !== 'object' || data === null) return null;
  const { team, kind, pack } = data as Record<string, unknown>;
  if (typeof team !== 'string' || typeof kind !== 'string' || typeof pack !== 'string') return null;
  if (!KINDS.has(kind) || !pack.trim()) return null;
  return { team: team.trim().toUpperCase(), kind: kind as AskBody['kind'], pack };
}

/** Anything that goes wrong becomes a sentence a student can act on. Nothing here echoes an error from Claude. */
export function friendlyFailure(error: unknown): AskResult {
  const status = typeof error === 'object' && error !== null && 'status' in error ? Number((error as { status: unknown }).status) : 0;
  if (status === 429 || status === 529) return { status: 503, body: { error: 'The helper is busy. Wait ten seconds and try again.' } };
  if (status >= 500) return { status: 503, body: { error: 'The helper is having a problem. Try again in a minute, or use Copy prompt.' } };
  return { status: 500, body: { error: 'The helper could not answer. Try again, or use Copy prompt.' } };
}

export async function handleAsk(raw: string, deps: AskDeps): Promise<AskResult> {
  if (new TextEncoder().encode(raw).length > MAX_BODY_BYTES) {
    return { status: 413, body: { error: 'That request is too big. Ask about a smaller part of your code.' } };
  }
  const body = parseBody(raw);
  if (!body) return { status: 400, body: { error: 'That request was not readable. Reload the page and try again.' } };
  if (!deps.teams.has(body.team)) {
    return { status: 401, body: { error: 'That team code is not right. Check the card a mentor gave you.' } };
  }
  try {
    const used = await deps.count(body.team);
    if (used > deps.limit) {
      return { status: 429, body: { error: 'Your team used all its asks for today. Ask a mentor.' } };
    }
    const globalUsed = await deps.countGlobal();
    if (globalUsed > deps.globalLimit) {
      return { status: 429, body: { error: 'The helper used all its asks for today. Ask a mentor, or use Copy prompt.' } };
    }
    const { text, refused } = await deps.complete(body.pack, body.kind);
    if (refused) {
      return { status: 200, body: { reply: 'The helper cannot help with that one. Try asking about your box in a different way.' } };
    }
    if (!text.trim()) return { status: 502, body: { error: 'The helper sent back nothing. Try again.' } };
    return { status: 200, body: { reply: text } };
  } catch (error) {
    return friendlyFailure(error);
  }
}
