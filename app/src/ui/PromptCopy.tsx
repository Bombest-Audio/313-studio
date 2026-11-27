// What happened after a "Copy ... prompt for your team's AI chat" button: a line saying it was copied, or, when the
// browser blocked the clipboard, the prompt in a read-only box to copy by hand.
import { COPIED_NOTE, SELECT_LABEL, type Copied } from '../ai/chatDraft';

export function PromptCopy(props: { copy: Copied | null }) {
  const { copy } = props;
  if (!copy || copy.copied === null) return null;
  if (copy.copied) return <span class="hint" role="status">{COPIED_NOTE}</span>;
  return (
    <label class="slider">
      <span>{SELECT_LABEL}</span>
      <textarea rows={6} readOnly value={copy.prompt} onFocus={(e) => (e.target as HTMLTextAreaElement).select()} />
    </label>
  );
}
