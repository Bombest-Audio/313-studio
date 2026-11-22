// POST /api/ask: the one network call 313 Studio makes besides loading itself. It holds the Claude key (the
// ANTHROPIC_API_KEY env var on Vercel; never in app/src or the browser bundle), checks the team code, limits asks per
// team and across all teams per event day, builds the prompt, and returns the reply. The logic is in _ask.ts so it
// can be tested.
import Anthropic from '@anthropic-ai/sdk';
import { Redis } from '@upstash/redis';
import cheatSheet from './_cheatsheet.gen.js';
import {
  configKey, counterKey, dailyLimit, eventDay, handleAsk, ModelDidNotRun, modelNeverRan, modelRequest, SERVER_DEADLINE_MS,
  takeCount, teamCodes, type AskDeps, type Counted,
} from './_ask.js';

// One attempt, with a deadline that ends before the function does, so a slow model gives a friendly answer instead of
// a dead function. No SDK retries: a retry would run past the deadline, and a failed ask is refunded for the student to retry.
const client = new Anthropic({ timeout: SERVER_DEADLINE_MS, maxRetries: 0 });
const redis = Redis.fromEnv();
const codes = teamCodes(process.env.TEAM_CODES);
if (codes.problem) console.error(`AI helper is off: ${codes.problem} Make codes with scripts/team-codes.mjs.`);

// Production, Preview and Development can share one Redis database; the deployment name in every key keeps them apart.
const deployment = process.env.VERCEL_ENV;
const ENV_LIMIT = dailyLimit(process.env.ASK_LIMIT, 60);
const ENV_GLOBAL_LIMIT = dailyLimit(process.env.ASK_GLOBAL_LIMIT, 400);

function counter(scope: string): Promise<Counted> {
  const key = counterKey(deployment, scope, eventDay(new Date()));   // read the clock once: undo() must hit the same day's counter
  const store = { incr: (k: string) => redis.incr(k), decr: (k: string) => redis.decr(k), expire: (k: string, seconds: number) => redis.expire(k, seconds) };
  return takeCount(store, key, 60 * 60 * 36, (error) => console.error(JSON.stringify({ at: 'ask', stage: 'expire', scope, message: String((error as Error)?.message ?? error).slice(0, 200) })));
}

const deps: AskDeps = {
  teams: codes.teams,
  setupProblem: codes.problem,
  cheatSheet,
  // The env vars are the defaults. To change a limit during the event with no redeploy, set the Redis key
  // 313studio:<production|preview>:config:team_limit (or global_limit) to a whole number.
  async limits() {
    const [team, global] = await redis.mget<[number | string | null, number | string | null]>(
      configKey(deployment, 'team_limit'), configKey(deployment, 'global_limit'),
    );
    return {
      limit: dailyLimit(team === null ? undefined : String(team), ENV_LIMIT),
      globalLimit: dailyLimit(global === null ? undefined : String(global), ENV_GLOBAL_LIMIT),
    };
  },
  count: (label) => counter(label),
  countGlobal: () => counter('all'),
  async complete(prompt, kind) {
    let began = false;   // true once the API has sent a response, so from here on the model may have run
    try {
      const stream = client.beta.messages.stream(
        {
          ...modelRequest(prompt, kind),
          output_config: { effort: 'medium' },
          betas: ['server-side-fallback-2026-07-01'],
          fallbacks: 'default',
        },
        { signal: AbortSignal.timeout(SERVER_DEADLINE_MS) },
      );
      stream.on('connect', () => { began = true; });
      const message = await stream.finalMessage();
      const text = message.content.flatMap((b) => (b.type === 'text' ? [b.text] : [])).join('');
      return { text, stopReason: message.stop_reason };
    } catch (error) {
      // Only a failure that certainly happened before the model ran may be refunded (see modelNeverRan).
      throw modelNeverRan(error, began) ? new ModelDidNotRun(error) : error;
    }
  },
  // Students only see a friendly sentence, so this is where the real cause shows up (Vercel function logs). It names the
  // kind of error, the HTTP status and a short message: never the team code, the prompt or a key.
  logError(stage, error, label) {
    const e = error as { name?: unknown; status?: unknown; message?: unknown } | null;
    console.error(JSON.stringify({
      at: 'ask', stage, team: label,
      error: typeof e?.name === 'string' ? e.name : typeof error,
      status: typeof e?.status === 'number' ? e.status : undefined,
      message: String(e?.message ?? error).slice(0, 200),
    }));
  },
};

export async function POST(request: Request): Promise<Response> {
  const result = await handleAsk(await request.text(), deps);
  return Response.json(result.body, { status: result.status, headers: { 'cache-control': 'no-store' } });
}
