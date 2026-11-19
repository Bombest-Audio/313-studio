// The browser side of the AI helper: send an ask to /api/ask and hand back the reply, or a sentence a student can act
// on. Nothing here knows about Claude or any key. The ask is plain fields (packText.ts AskInput), never prompt text:
// the server builds the prompt. Every failure comes back as { ok: false, message }.
import type { AskInput } from './packText';

export type AskResult = { ok: true; reply: string } | { ok: false; message: string };

export const ASK_TIMEOUT_MS = 120_000;
const FALLBACK_HINT = 'Try again, or use Copy prompt and paste it into any AI chat.';

export async function askAi(team: string, input: AskInput, doFetch: typeof fetch = fetch): Promise<AskResult> {
  if (!team.trim()) return { ok: false, message: 'Type your team code in the Box panel first. A mentor has your card.' };
  try {
    const res = await doFetch('/api/ask', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ team, ...input }),
      signal: AbortSignal.timeout(ASK_TIMEOUT_MS),
    });
    const data: unknown = await res.json().catch(() => null);
    const reply = typeof data === 'object' && data !== null ? (data as { reply?: unknown }).reply : undefined;
    const error = typeof data === 'object' && data !== null ? (data as { error?: unknown }).error : undefined;
    if (res.ok && typeof reply === 'string') return { ok: true, reply };
    if (typeof error === 'string') return { ok: false, message: error };
    return { ok: false, message: `The helper did not answer. ${FALLBACK_HINT}` };
  } catch {
    // Offline, blocked, or too slow: the app itself still works, only the helper is out of reach.
    return { ok: false, message: `Could not reach the helper. Check the Wi-Fi. ${FALLBACK_HINT}` };
  }
}
