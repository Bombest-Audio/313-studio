// "Add an entry" on the Box page: the AI log only sees prompts copied from the Code and Sounds pages, so a team writes
// in anything else it asked its own AI chat. Judges give 15% for use of AI, so this keeps that work in the exported log.
import { textOf } from './fromEvent';

export const KEPT_FIELD_ID = 'ai-log-kept';

export function LogEntryForm(props: {
  request: string;
  kept: string;
  onRequest: (text: string) => void;
  onKept: (text: string) => void;
  onAdd: () => void;
}) {
  return (
    <div class="card">
      <b>Add an entry</b>
      <p class="hint">Used your team's AI chat? Write it here so it counts in your AI log.</p>
      <label class="slider" style={{ maxWidth: '480px' }}>
        <span>What did you ask?</span>
        <textarea rows={2} maxLength={1000} value={props.request} onInput={(e) => props.onRequest(textOf(e))} />
      </label>
      <label class="slider" style={{ maxWidth: '480px' }}>
        <span>What did you keep or change?</span>
        <textarea id={KEPT_FIELD_ID} rows={2} maxLength={1000} value={props.kept} onInput={(e) => props.onKept(textOf(e))} />
      </label>
      <button class="btn" disabled={props.request.trim() === ''} onClick={props.onAdd}>Add to the AI log</button>
    </div>
  );
}
