import { describe, expect, it } from 'vitest';
import { handleAsk, MAX_BODY_BYTES, type AskDeps } from '../api/_ask';
import { askAi } from '../src/ai/askAi';

function deps(over: Partial<AskDeps> = {}): AskDeps {
  let n = 0;
  return {
    teams: new Set(['TEAM1']),
    limit: 2,
    count: async () => ++n,
    complete: async () => ({ text: 'hello', refused: false }),
    ...over,
  };
}
const body = (over: object = {}) => JSON.stringify({ team: 'team1', kind: 'code', pack: 'make it louder', ...over });

describe('the AI helper server side', () => {
  it('answers a good request, and a team code in lower case still counts', async () => {
    expect(await handleAsk(body(), deps())).toEqual({ status: 200, body: { reply: 'hello' } });
  });
  it('rejects an unknown team code with 401 and does not call Claude', async () => {
    let called = false;
    const r = await handleAsk(body({ team: 'nope' }), deps({ complete: async () => { called = true; return { text: 'x', refused: false }; } }));
    expect(r.status).toBe(401);
    expect(called).toBe(false);
  });
  it('rejects an unreadable or incomplete body with 400', async () => {
    expect((await handleAsk('not json', deps())).status).toBe(400);
    expect((await handleAsk(body({ kind: 'delete' }), deps())).status).toBe(400);
    expect((await handleAsk(body({ pack: '   ' }), deps())).status).toBe(400);
  });
  it('rejects a body over the size cap with 413', async () => {
    expect((await handleAsk(body({ pack: 'x'.repeat(MAX_BODY_BYTES) }), deps())).status).toBe(413);
  });
  it('stops a team after its daily limit with 429', async () => {
    const d = deps();
    expect((await handleAsk(body(), d)).status).toBe(200);
    expect((await handleAsk(body(), d)).status).toBe(200);
    const r = await handleAsk(body(), d);
    expect(r.status).toBe(429);
    expect(JSON.stringify(r.body)).toContain('mentor');
  });
  it('turns a refusal into a plain sentence, not an error', async () => {
    const r = await handleAsk(body(), deps({ complete: async () => ({ text: '', refused: true }) }));
    expect(r.status).toBe(200);
    expect(JSON.stringify(r.body)).toContain('cannot help');
  });
  it('maps Claude failures to friendly text and never echoes the raw error', async () => {
    const boom = (status: number) => deps({ complete: async () => { throw Object.assign(new Error('sk-ant-secret internal detail'), { status }); } });
    for (const status of [429, 500, 400]) {
      const r = await handleAsk(body(), boom(status));
      expect(r.status).toBeGreaterThanOrEqual(500);
      expect(JSON.stringify(r.body)).not.toContain('sk-ant');
    }
  });
});

describe('the browser side of the AI helper', () => {
  const reply = (status: number, data: unknown) => (async () => new Response(JSON.stringify(data), { status })) as typeof fetch;

  it('returns the reply', async () => {
    expect(await askAi('TEAM1', 'code', 'p', reply(200, { reply: 'hi' }))).toEqual({ ok: true, reply: 'hi' });
  });
  it('asks for a team code before calling the network', async () => {
    let called = false;
    const r = await askAi('  ', 'code', 'p', (async () => { called = true; return new Response('{}'); }) as typeof fetch);
    expect(r.ok).toBe(false);
    expect(called).toBe(false);
  });
  it('passes the server message through', async () => {
    const r = await askAi('T', 'code', 'p', reply(429, { error: 'Your team used all its asks for today. Ask a mentor.' }));
    expect(r).toEqual({ ok: false, message: 'Your team used all its asks for today. Ask a mentor.' });
  });
  it('says what to do when offline', async () => {
    const r = await askAi('T', 'code', 'p', (async () => { throw new TypeError('Failed to fetch'); }) as typeof fetch);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.message).toContain('Copy prompt');
  });
  it('survives a reply that is not JSON', async () => {
    const r = await askAi('T', 'code', 'p', (async () => new Response('<html>', { status: 502 })) as typeof fetch);
    expect(r.ok).toBe(false);
  });
});
