import { useState } from 'preact/hooks';
import type { Project } from '../project/types';
import type { FriendlyError } from '../errors/friendly';
import { buildPack, extractBlock, lineDiff, type AiLogEntry } from '../ai/promptPack';
import { projectFacts, type AskInput } from '../ai/packText';
import { askAi } from '../ai/askAi';
import { getTeamCode } from '../ai/teamCode';
import { Editor } from './Editor';

const DIFF_MARK = { add: '+ ', del: '- ', same: '  ' };

/**
 * What a team has typed or got back from the helper. It lives in app.tsx, not here, because this panel unmounts
 * when the team opens another one (for example the Box panel to type the team code) and would lose it.
 */
export interface AiDraft {
  request: string;
  reply: string;
  explanation: string;
}

export const EMPTY_DRAFT: AiDraft = { request: '', reply: '', explanation: '' };

export function Code(props: {
  project: Project;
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
  canGoBack: boolean;
  onGoBack: () => void;
  draft: AiDraft;
  onDraft: (change: Partial<AiDraft>) => void;
}) {
  const [selection, setSelection] = useState('');
  const [note, setNote] = useState('');
  const [asking, setAsking] = useState(false);
  const { log, onLog: addLog, onDraft } = props;
  const { request, reply, explanation } = props.draft;
  const setRequest = (request: string) => onDraft({ request });
  const setReply = (reply: string) => onDraft({ reply });
  const setExplanation = (explanation: string) => onDraft({ explanation });
  const proposed = reply ? extractBlock(reply) : null;
  const diff = proposed ? lineDiff(props.code, proposed) : [];

  function inputFor(kind: 'code' | 'explain' | 'fix'): AskInput {
    return {
      kind,
      request: kind === 'code' ? request : '',
      code: props.code,
      facts: projectFacts(props.project),
      selection: kind === 'explain' ? selection : undefined,
      error: kind === 'fix' && props.error
        ? { message: props.error.message, traceback: props.error.traceback, line: props.error.line }
        : undefined,
    };
  }

  function logAsk(kind: 'code' | 'explain' | 'fix') {
    const asked = kind === 'fix' ? props.error?.message ?? '' : request;
    addLog({ at: new Date().toISOString(), kind, request: asked, accepted: false, added: 0, removed: 0 });
  }

  async function ask(kind: 'code' | 'explain' | 'fix') {
    setAsking(true);
    setNote('Thinking about it. This can take a minute.');
    try {
      const result = await askAi(getTeamCode(), inputFor(kind));
      if (!result.ok) {
        setNote(result.message);
        return;
      }
      if (kind === 'explain') {
        setExplanation(result.reply);
        setNote('');
      } else {
        setReply(result.reply);
        setNote('Here is what the helper suggests. Check the changes, then accept or discard.');
      }
      logAsk(kind);
    } finally {
      setAsking(false);
    }
  }

  // The fallback for when the helper is out of reach: copy the pack, use any AI chat, paste the answer below.
  async function copyPack(kind: 'code' | 'explain' | 'fix') {
    try {
      await navigator.clipboard.writeText(buildPack(inputFor(kind)));
      setNote('Copied. Paste it into any AI chat (Ctrl+V), then paste the answer in the box below.');
    } catch {
      setNote('Could not copy automatically: select the pack text and copy it.');
    }
    logAsk(kind);
  }

  function accept() {
    if (!proposed) return;
    const added = diff.filter((d) => d.type === 'add').length;
    const removed = diff.filter((d) => d.type === 'del').length;
    props.onCode(proposed);
    addLog({ at: new Date().toISOString(), kind: 'code', request, accepted: true, added, removed });
    setReply('');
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
          <Editor value={props.code} errorLine={props.error?.line} onChange={props.onCode} onSelection={setSelection} />
          {props.error && (
            <div class="errcard" role="alert">
              <strong>{props.error.line ? `LINE ${props.error.line} · ` : ''}IN PLAIN ENGLISH</strong>
              <div>{props.error.message}</div>
              <div class="hint">Your beat kept playing. This hook is paused until you press Run again.</div>
              <div class="row">
                {props.error.fix && <button class="btn primary" onClick={quickFix}>Fix: use {props.error.fix.to}</button>}
                <button class="btn" disabled={asking} onClick={() => ask('fix')}>Ask the helper to fix</button>
              </div>
            </div>
          )}
          <pre class="code console" aria-label="What the box says">{props.consoleText || 'The box prints here.'}</pre>
        </div>
        <aside class="card" aria-label="Build with the AI helper" style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          <div class="row" style={{ justifyContent: 'space-between' }}>
            <h2>Build with AI</h2>
            <span class="hint">AI log: {log.length}</span>
          </div>
          <label class="slider">
            <span>1 · What do you want the box to do?</span>
            <textarea rows={3} value={request} onInput={(e) => setRequest((e.target as HTMLTextAreaElement).value)}
              placeholder="When I shake the box, stop the beat and show STOP on the screen." />
          </label>
          <button class="btn primary" disabled={!request.trim() || asking} onClick={() => ask('code')}>
            {asking ? 'Asking...' : 'Ask the helper'}
          </button>
          <span class="hint">Sends your request and my_box.py to the helper. Nothing else leaves this Chromebook.</span>
          {note && <span class="hint" role="status">{note}</span>}
          <details>
            <summary>No Wi-Fi or no answer? Use any AI chat</summary>
            <div style={{ display: 'grid', gap: '8px', marginTop: '8px' }}>
              <button class="btn" disabled={!request.trim()} onClick={() => copyPack('code')}>Copy prompt</button>
              <label class="slider">
                <span>Paste the AI's whole answer</span>
                <textarea rows={4} value={reply} onInput={(e) => setReply((e.target as HTMLTextAreaElement).value)} />
              </label>
            </div>
          </details>
          {reply && !proposed && (
            <span class="hint">No Python block found in that answer. Ask the AI to reply with one code block.</span>
          )}
          {proposed && (
            <>
              <div class="diff">
                {diff.map((d, i) => <div key={i} class={d.type}>{DIFF_MARK[d.type]}{d.text}</div>)}
              </div>
              <div class="row">
                <button class="btn good" onClick={accept}>Accept changes</button>
                <button class="btn" onClick={() => setReply('')}>Discard</button>
              </div>
            </>
          )}
          {explanation && (
            <div class="card" role="status" style={{ whiteSpace: 'pre-wrap' }}>
              {explanation}
              <div><button class="btn" onClick={() => setExplanation('')}>Close</button></div>
            </div>
          )}
          <button
            class="btn"
            disabled={!selection.trim() || asking}
            onClick={() => ask('explain')}
            style={{ marginTop: 'auto' }}
          >
            Explain the selected lines
          </button>
        </aside>
      </div>
    </>
  );
}
