// POST /api/ask: the one network call 313 Studio makes besides loading itself. It holds the Claude key (the
// ANTHROPIC_API_KEY env var on Vercel; never in app/src or the browser bundle), checks the team code, limits asks per
// team per day and wrong codes per address per hour, builds the prompt, and returns the reply. The logic is in
// _ask.ts so it can be tested.
import Anthropic from '@anthropic-ai/sdk';
import { Redis } from '@upstash/redis';
import cheatSheet from './_cheatsheet.gen.js';
import { dailyLimit, handleAsk, MAX_TOKENS, MODEL, SYSTEM_PROMPT, teamCodes, type AskDeps } from './_ask.js';

const client = new Anthropic();
const redis = Redis.fromEnv();
const codes = teamCodes(process.env.TEAM_CODES);
if (codes.problem) console.error(`AI helper is off: ${codes.problem} Make codes with scripts/team-codes.mjs.`);

const failKey = (who: string) => `fails:${who}:${new Date().toISOString().slice(0, 13)}`;

const deps: AskDeps = {
  teams: codes.teams,
  setupProblem: codes.problem,
  cheatSheet,
  limit: dailyLimit(process.env.ASK_LIMIT, 60),
  globalLimit: dailyLimit(process.env.ASK_GLOBAL_LIMIT, 800),
  failLimit: dailyLimit(process.env.ASK_FAIL_LIMIT, 100),
  async count(team) {
    const key = `asks:${team}:${new Date().toISOString().slice(0, 10)}`;
    const total = await redis.incr(key);
    if (total === 1) await redis.expire(key, 60 * 60 * 36);
    return total;
  },
  async countGlobal() {
    const key = `asks:all:${new Date().toISOString().slice(0, 10)}`;
    const total = await redis.incr(key);
    if (total === 1) await redis.expire(key, 60 * 60 * 36);
    return total;
  },
  async addAttempt(who) {
    const key = failKey(who);   // read the clock once: undo() must hit this hour's counter, not the next one
    const total = await redis.incr(key);
    if (total === 1) await redis.expire(key, 60 * 60 * 2);
    return { total, undo: async () => { await redis.decr(key); } };
  },
  async complete(pack, kind) {
    const stream = client.beta.messages.stream({
      model: MODEL,
      max_tokens: MAX_TOKENS[kind],
      system: SYSTEM_PROMPT,
      output_config: { effort: 'medium' },
      betas: ['server-side-fallback-2026-07-01'],
      fallbacks: 'default',
      messages: [{ role: 'user', content: pack }],
    });
    const message = await stream.finalMessage();
    const text = message.content.flatMap((b) => (b.type === 'text' ? [b.text] : [])).join('');
    return { text, refused: message.stop_reason === 'refusal' };
  },
};

// Vercel sets x-forwarded-for to the caller's address. A whole venue may share one address, so ASK_FAIL_LIMIT is high.
function caller(request: Request): string {
  return request.headers.get('x-forwarded-for')?.split(',')[0]?.trim() || 'unknown';
}

export async function POST(request: Request): Promise<Response> {
  const result = await handleAsk(await request.text(), deps, caller(request));
  return Response.json(result.body, { status: result.status, headers: { 'cache-control': 'no-store' } });
}
