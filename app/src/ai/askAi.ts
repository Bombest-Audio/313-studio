// The browser side of the AI helper: send an ask to /api/ask and hand back the reply, or a sentence a student can act
// on. Nothing here knows about Claude or any key. The ask is plain fields (packText.ts AskInput), never prompt text:
// the server builds the prompt. Every failure comes back as { ok: false, message }.
import { LIMITS, type AskInput } from './packText';

export type AskResult = { ok: true; reply: string } | { ok: false; message: string };

// Longer than the server's own limits (SERVER_DEADLINE_MS in api/_ask.ts, then the 120 s function limit in
// vercel.json), so the server always gets to answer first with its own sentence. The browser only gives up on its own
// when the server is truly out of reach. test/ask.test.ts checks the order.
export const ASK_TIMEOUT_MS = 125_000;
const FALLBACK_HINT = 'Try again, or use Copy prompt and paste it into any AI chat.';

/** A sentence when the ask is too big to send, so the student hears about it before waiting on the network. */
function tooBig(input: AskInput): string | null {
  if (input.code.length > LIMITS.code) {
    return `Your my_box.py is longer than the helper can read (${LIMITS.code} characters). Cut some code out, or use Copy prompt.`;
  }
  if (input.request.length > LIMITS.request) return `Your request is too long. Keep it under ${LIMITS.request} characters.`;
  if ((input.selection?.length ?? 0) > LIMITS.selection) return 'You selected too many lines. Select fewer lines and try again.';
  if ((input.error?.message.length ?? 0) > LIMITS.errorMessage) {
    return 'That error message is too long for the helper. Use Copy prompt instead.';
  }
  if ((input.error?.traceback.length ?? 0) > LIMITS.traceback) {
    return 'The error report from the box is too long for the helper. Use Copy prompt instead.';
  }
  return null;
}

export async function askAi(team: string, input: AskInput, doFetch: typeof fetch = fetch): Promise<AskResult> {
  if (!team.trim()) return { ok: false, message: 'Type your team code in the Box panel first. A mentor has your card.' };
  const big = tooBig(input);
  if (big) return { ok: false, message: big };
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
  } catch (e) {
    // Too slow is not the same as offline: say which, so a team on good Wi-Fi is not told to check it.
    if ((e as { name?: unknown } | null)?.name === 'TimeoutError') {
      return { ok: false, message: `The helper took too long. ${FALLBACK_HINT}` };
    }
    // Offline or blocked: the app itself still works, only the helper is out of reach.
    return { ok: false, message: `Could not reach the helper. Check the Wi-Fi. ${FALLBACK_HINT}` };
  }
}

/**
 * Build the ask and send it. The build step reads the project and the editor, and an imported project can be missing
 * a section, so a failure there becomes a sentence like any other and never leaves the panel waiting.
 */
export async function askWith(team: string, build: () => AskInput, doFetch?: typeof fetch): Promise<AskResult> {
  let input: AskInput;
  try {
    input = build();
  } catch {
    return { ok: false, message: `Something in your project stopped the helper from reading it. ${FALLBACK_HINT}` };
  }
  return askAi(team, input, doFetch);
}
