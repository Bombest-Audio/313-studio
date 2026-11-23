// Working with the team's AI chat: the app makes the prompt, the team pastes it into its AI chat, pastes the answer
// back, and the app shows the changes to accept. Nothing here goes over the network.
// The drafts live in app.tsx, not in the Code and Sounds panels, so opening another panel loses nothing.
import { askedEntry } from './aiLog';
import { findBlock, lineDiff, proseOf, type AiLogEntry, type DiffLine } from './promptPack';

export type CodeMode = 'code' | 'explain' | 'fix';

/** The last prompt copied, and whether the clipboard took it. When it did not, the page shows it to copy by hand. */
export interface Copied {
  prompt: string;
  copied: boolean | null;
}

export interface ChatDraft {
  request: string;          // "What do you want?" (Code page) or the sound idea (Sounds page)
  pasted: string;           // the answer pasted back from the team's AI chat
  copy: Copied | null;
  entryId: string | null;   // the AI log entry made when that prompt was copied
}

export interface CodeChatDraft extends ChatDraft {
  mode: CodeMode;
  shownAgainst: string | null;    // the exact source the team reviewed against
}

export const EMPTY_CHAT: ChatDraft = { request: '', pasted: '', copy: null, entryId: null };
export const EMPTY_CODE_CHAT: CodeChatDraft = { ...EMPTY_CHAT, mode: 'code', shownAgainst: null };

export const COPIED_NOTE = "Copied. Paste it into your team's AI chat with Ctrl+V. Then paste its answer in the box below.";
export const SELECT_LABEL = 'Select the text and press Ctrl+C';

/** Put text on the clipboard. False when the browser blocks it, so the page can show the text to copy by hand. */
export async function copyText(text: string, clipboard: Pick<Clipboard, 'writeText'> | undefined = navigator.clipboard): Promise<boolean> {
  try {
    if (!clipboard) return false;
    await clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export type PatchDraft<T> = (patch: Partial<T> | ((current: T) => Partial<T>)) => void;

export async function copyChatPrompt<T extends ChatDraft>(
  prompt: string, draft: T, patch: PatchDraft<T>, onLog: (entry: AiLogEntry) => void,
  kind: Exclude<AiLogEntry['kind'], 'outside'>, request: string,
): Promise<void> {
  if (!prompt || (draft.copy?.prompt === prompt && draft.copy.copied === null)) return;
  const previous = draft.copy?.prompt === prompt ? draft.entryId : null;
  const entryId = previous ?? newEntryId();
  patch((current) => ({ ...current, copy: { prompt, copied: null }, entryId }));
  if (!previous) onLog(askedEntry(kind, request, entryId));
  const copied = await copyText(prompt);
  patch((current) => current.entryId === entryId && current.copy?.prompt === prompt
    ? { ...current, copy: { prompt, copied } } : current);
}

export type AnswerView =
  | { kind: 'empty' }
  | { kind: 'text'; words: string }                                                       // an explanation: read it
  | { kind: 'diff'; code: string; diff: DiffLine[]; added: number; removed: number; words: string }
  | { kind: 'none'; message: string; words: string };                                     // nothing to accept

/**
 * What to show for a pasted answer. An explanation is shown as text. For code, the first whole python block becomes a
 * diff against the current my_box.py. A block that was cut off is never offered: accepting it would delete the rest of
 * the file.
 */
export function answerView(mode: CodeMode, pasted: string, current: string): AnswerView {
  if (!pasted.trim()) return { kind: 'empty' };
  const words = proseOf(pasted);
  if (mode === 'explain') return { kind: 'text', words: words || pasted.trim() };
  const found = findBlock(pasted);
  if (!found.code) {
    return {
      kind: 'none', words,
      message: found.cutOff
        ? 'That answer was cut off before the code ended, so there is nothing to accept. Copy the whole answer, or ask for a smaller change.'
        : "There is no Python code block in that answer, so there is nothing to accept. Ask your team's AI chat for the whole my_box.py.",
    };
  }
  const diff = lineDiff(current, found.code);
  const added = diff.filter((d) => d.type === 'add').length;
  const removed = diff.filter((d) => d.type === 'del').length;
  if (!added && !removed) return { kind: 'none', words, message: 'That code is the same as yours, so there is nothing to change.' };
  return { kind: 'diff', code: found.code, diff, added, removed, words };
}

/** A new id for an AI log entry. */
function newEntryId(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`;
}
