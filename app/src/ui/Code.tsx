import { useState } from 'preact/hooks';
import type { Project } from '../project/types';
import type { Sensor } from '../project/sensors';
import type { FriendlyError } from '../errors/friendly';
import { buildApiPack, buildPack, type AiLogEntry } from '../ai/promptPack';
import { LIMITS, projectFacts, type AskInput } from '../ai/packText';
import { answerView, copyChatPrompt, type CodeChatDraft, type PatchDraft, type CodeMode } from '../ai/chatDraft';
import { Editor } from './Editor';
import { PromptCopy } from './PromptCopy';

const DIFF_MARK = { add: '+ ', del: '- ', same: '  ' };
const COPY_ID = 'ai-chat-copy';

export function Code(props: {
  project: Project;
  sensors?: Sensor[] | null;                           // built-in sensors the box reported; null when not known
  code: string;
  onCode: (c: string) => void;
  onRun: () => void;
  busy: string | null;
  connected: boolean;
  consoleText: string;
  error: (FriendlyError & { traceback: string }) | null;
  onClearError: () => void;
  log: AiLogEntry[];
  onLog: (entry: AiLogEntry) => void;
  /** The team accepted an answer: mark the entry made when its prompt was copied as used. */
  onUsed: (id: string | null, used: { kind: CodeMode; request: string; added: number; removed: number }) => void;
  canGoBack: boolean;
  onGoBack: () => void;
  draft: CodeChatDraft;                                // lives in app.tsx, so it survives opening another panel
  onDraft: PatchDraft<CodeChatDraft>;
}) {
  const [selection, setSelection] = useState('');
  const { log, onDraft, draft } = props;
  const { request, pasted } = draft;
  // "Fix my error" is a choice only while there is an error to fix.
  const mode: CodeMode = draft.mode === 'fix' && !props.error ? 'code' : draft.mode;

  function inputFor(kind: CodeMode): AskInput {
    return {
      kind,
      request,
      code: props.code,
      facts: projectFacts(props.project, props.sensors),
      selection: kind === 'explain' ? selection : undefined,
      error: kind === 'fix' && props.error
        ? { message: props.error.message, traceback: props.error.traceback, line: props.error.line }
        : undefined,
    };
  }

  const ready = mode === 'code' ? !!request.trim() : mode === 'explain' ? !!selection.trim() : !!props.error;
  const why = mode === 'code' ? 'Type what you want first.' : mode === 'explain' ? 'Select some lines in the editor first.' : '';
  const prompt = ready ? buildPack(inputFor(mode)) : '';
  const copied = draft.copy && draft.copy.prompt === prompt ? draft.copy : null;
  const view = mode === 'explain' || draft.shownAgainst === props.code ? answerView(mode, pasted, props.code) : null;

  /** What the AI log says was asked. */
  function asked(): string {
    if (mode === 'fix') return [props.error?.message ?? '', request.trim()].filter(Boolean).join(' ');
    if (mode === 'explain') return request.trim() || `Explain: ${selection.trim().split('\n')[0]}`;
    return request;
  }

  const copyPrompt = () => copyChatPrompt(prompt, draft, onDraft, props.onLog, mode, asked());

  // The whole API plus this team's project, for an AI chat they then talk to in their own words.
  const [apiCopy, setApiCopy] = useState<{ text: string; copied: boolean } | null>(null);
  async function copyApi() {
    const text = buildApiPack({ code: props.code, facts: projectFacts(props.project, props.sensors) });
    try {
      await navigator.clipboard.writeText(text);
      setApiCopy({ text, copied: true });
    } catch {
      setApiCopy({ text, copied: false });
    }
  }

  function pickMode(next: CodeMode) {
    onDraft({ mode: next, shownAgainst: null });
  }

  function accept() {
    if (view?.kind !== 'diff') return;
    props.onCode(view.code);
    props.onUsed(copied ? draft.entryId : null, { kind: mode, request: asked(), added: view.added, removed: view.removed });
    onDraft({ pasted: '', shownAgainst: null, copy: null, entryId: null });
  }

  function fixWithChat() {
    pickMode('fix');
    requestAnimationFrame(() => document.getElementById(COPY_ID)?.focus());
  }

  function quickFix() {
    const fix = props.error?.fix;
    if (!fix || !props.error?.line) return;
    const lines = props.code.split('\n');
    const i = props.error.line - 1;
    lines[i] = lines[i].replace(new RegExp(`\\b${fix.from}\\b`), fix.to);
    props.onCode(lines.join('\n'));
    props.onClearError();
  }

  return (
    <>
      <div class="row">
        <h1>my_box.py</h1>
        <span class="spacer" />
        <button class="btn" disabled={!props.canGoBack} onClick={props.onGoBack}>Back to last working</button>
        <button class="btn primary" disabled={!props.connected || !!props.busy} onClick={props.onRun}>
          {props.busy ?? 'Run on box'}
        </button>
      </div>
      <div class="codeview">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', minWidth: 0 }}>
          {props.error && (
            <div class="errcard" role="alert">
              <strong>{props.error.line ? `LINE ${props.error.line} · ` : ''}IN PLAIN ENGLISH</strong>
              <div>{props.error.message}</div>
              <div class="hint">Your beat kept playing. This hook is paused until you press Run again.</div>
              <div class="row">
                {props.error.fix && <button class="btn primary" onClick={quickFix}>Fix: use {props.error.fix.to}</button>}
                <button class="btn" onClick={fixWithChat}>Fix my error</button>
              </div>
            </div>
          )}
          <Editor value={props.code} errorLine={props.error?.line} onChange={props.onCode} onSelection={setSelection} />
          <pre class="code console" aria-label="What the box says">{props.consoleText || 'The box prints here.'}</pre>
        </div>
        <aside class="card" aria-label="Get help from your team's AI chat" style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          <div class="row" style={{ justifyContent: 'space-between' }}>
            <h2>Get help from your team's AI chat</h2>
            <span class="hint">AI log: {log.length}</span>
          </div>
          <div role="radiogroup" aria-label="What kind of help" style={{ display: 'grid', gap: '4px' }}>
            {([['code', 'Write code'], ['explain', 'Explain the selected lines'], ['fix', 'Fix my error']] as const)
              .filter(([id]) => id !== 'fix' || !!props.error)
              .map(([id, label]) => (
                <label key={id} class="row">
                  <input type="radio" name="ai-chat-mode" checked={mode === id} onChange={() => pickMode(id)} /> {label}
                </label>
              ))}
          </div>
          <label class="slider">
            <span>What do you want?</span>
            <textarea rows={3} maxLength={LIMITS.request} value={request}
              onInput={(e) => onDraft({ request: (e.target as HTMLTextAreaElement).value })}
              placeholder={mode === 'code' ? 'When I hit pad 8, stop the beat and show STOP on the screen.' : 'Optional: say more about what you need.'} />
          </label>
          <button id={COPY_ID} class="btn primary" disabled={!ready || copied?.copied === null} onClick={copyPrompt}>Copy prompt for your team's AI chat</button>
          {!ready && why && <span class="hint">{why}</span>}
          <PromptCopy copy={copied} />
          <div class="row">
            <button class="btn" onClick={copyApi}>Copy the box API for any AI chat</button>
          </div>
          <span class="hint">Paste it once at the start of a chat. Then ask in your own words. Paste its code back below.</span>
          {apiCopy?.copied && <span class="hint" role="status">Copied the box API and your code. Paste it into your AI chat (Ctrl+V).</span>}
          {apiCopy && !apiCopy.copied && (
            <label class="slider">
              <span>Select the text and press Ctrl+C</span>
              <textarea rows={6} readOnly value={apiCopy.text} onFocus={(e) => (e.target as HTMLTextAreaElement).select()} />
            </label>
          )}
          <label class="slider">
            <span>Paste the answer here</span>
            <textarea rows={4} value={pasted}
              onInput={(e) => onDraft({ pasted: (e.target as HTMLTextAreaElement).value, shownAgainst: null })} />
          </label>
          {view?.kind === 'text' && (
            <div class="card" role="status" style={{ whiteSpace: 'pre-wrap' }}>{view.words}</div>
          )}
          {mode !== 'explain' && (
            <div class="row">
              <button class="btn" disabled={!pasted.trim()} onClick={() => onDraft({ shownAgainst: props.code })}>Show the changes</button>
              <button class="btn good" disabled={view?.kind !== 'diff'} onClick={accept}>Accept changes</button>
            </div>
          )}
          {view?.kind === 'none' && (
            <div class="card" role="status" style={{ whiteSpace: 'pre-wrap' }}>
              {view.message}
              {view.words && `\n\nHere is what it said:\n\n${view.words}`}
            </div>
          )}
          {view?.kind === 'diff' && (
            <>
              <span class="hint">{view.added} lines added, {view.removed} removed. Read them before you accept.</span>
              <div class="diff">
                {view.diff.map((d, i) => <div key={i} class={d.type}>{DIFF_MARK[d.type]}{d.text}</div>)}
              </div>
              {view.words && <span class="hint" style={{ whiteSpace: 'pre-wrap' }}>{view.words}</span>}
            </>
          )}
        </aside>
      </div>
    </>
  );
}
