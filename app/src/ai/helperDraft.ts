// What a team has typed into the AI helper and what came back, kept in app.tsx so it outlives the panel it is shown
// in. A panel unmounts when the team opens another one (for example the Box panel to type the team code); anything
// held in the panel, including an ask that is still running, would be lost. The state setters here belong to the app,
// so an ask that finishes while its panel is closed still lands.
import { askWith } from './askAi';
import type { AskInput } from './packText';
import { findBlock } from './promptPack';

export interface HelperDraft {
  request: string;       // what the team wants (Code panel) or the sound idea (Sounds panel)
  reply: string;         // the helper's answer, or an answer pasted from another AI chat
  explanation: string;   // Code panel only: the answer to "Explain the selected lines"
  note: string;          // the status line under the Ask button
  asking: boolean;       // an ask is running
}

export const EMPTY_DRAFT: HelperDraft = { request: '', reply: '', explanation: '', note: '', asking: false };

export const THINKING = 'Thinking about it. This can take a minute.';
const STUCK = 'Something went wrong on this Chromebook. Try again, or use Copy prompt.';

/**
 * Run one ask and report each step through `update`. Whatever happens, the note stops saying "Thinking" and `asking`
 * goes back to false. `onReply` turns a good answer into the draft change to show it.
 */
export async function runHelper(
  update: (change: Partial<HelperDraft>) => void,
  ask: { team: string; build: () => AskInput; onReply: (reply: string) => Partial<HelperDraft>; fetch?: typeof fetch },
): Promise<boolean> {
  update({ asking: true, note: THINKING });
  try {
    const result = await askWith(ask.team, ask.build, ask.fetch);
    if (!result.ok) {
      update({ note: result.message });
      return false;
    }
    update({ note: '', ...ask.onReply(result.reply) });
    return true;
  } catch {
    update({ note: STUCK });
    return false;
  } finally {
    update({ asking: false });
  }
}

/** What asking sends, shown next to every Ask button. It has to match what packText.ts AskInput holds, no more, no less. */
export const SENDS_NOTICE =
  'Asking sends what you typed, your my_box.py, your starting point, sound names, pads and knob settings, any error or selected lines, and your team code. ' +
  'Your recordings and your team name stay on this Chromebook.';

/** The status line for an answer to a request for code: say plainly whether there is code to accept. */
export function codeReplyNote(reply: string): string {
  const found = findBlock(reply);
  if (found.code) return 'Here is what the helper suggests. Check the changes, then accept or discard.';
  if (found.cutOff) return 'That answer was cut off before the code ended, so it cannot be used. Ask again, or ask for a smaller change.';
  return 'The helper answered in words, with no code to accept. Read it below, or ask again.';
}
