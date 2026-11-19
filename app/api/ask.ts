// POST /api/ask: the one network call 313 Studio makes besides loading itself. It holds the Claude key (the
// ANTHROPIC_API_KEY env var on Vercel; never in app/src or the browser bundle), checks the team code, limits asks per
// team per day, and returns the reply. The logic is in _ask.ts so it can be tested.
import Anthropic from '@anthropic-ai/sdk';
import { Redis } from '@upstash/redis';
import { dailyLimit, handleAsk, MAX_TOKENS, MODEL, SYSTEM_PROMPT, type AskDeps } from './_ask';

const client = new Anthropic();
const redis = Redis.fromEnv();

const deps: AskDeps = {
  teams: new Set((process.env.TEAM_CODES ?? '').split(',').map((c) => c.trim().toUpperCase()).filter(Boolean)),
  limit: dailyLimit(process.env.ASK_LIMIT, 60),
  globalLimit: dailyLimit(process.env.ASK_GLOBAL_LIMIT, 800),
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

export async function POST(request: Request): Promise<Response> {
  const result = await handleAsk(await request.text(), deps);
  return Response.json(result.body, { status: result.status, headers: { 'cache-control': 'no-store' } });
}
