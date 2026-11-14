import { useState } from 'preact/hooks';
import type { Project } from '../project/types';
import type { FriendlyError } from '../errors/friendly';
import { buildPack, extractBlock, GEMINI_URL, lineDiff, type AiLogEntry } from '../gemini/promptPack';
import { Editor } from './Editor';

const DIFF_MARK = { add: '+ ', del: '- ', same: '  ' };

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
}) {
  const [request, setRequest] = useState('');
  const [reply, setReply] = useState('');
  const [selection, setSelection] = useState('');
  const [copied, setCopied] = useState('');
  const { log, onLog: addLog } = props;
  const proposed = reply ? extractBlock(reply) : null;
  const diff = proposed ? lineDiff(props.code, proposed) : [];

  async function sendPack(kind: 'code' | 'explain' | 'fix') {
    const pack = buildPack({
      request: kind === 'fix' ? `Fix this error: ${props.error?.message}` : request,
      code: props.code,
      project: props.project,
      kind: kind === 'explain' ? 'explain' : 'code',
      selection: kind === 'explain' ? selection : undefined,
      error: kind === 'fix' && props.error
        ? { message: props.error.message, traceback: props.error.traceback, line: props.error.line }
        : undefined,
    });
    try {
      await navigator.clipboard.writeText(pack);
      setCopied('Copied. Paste it into Gemini (Ctrl+V).');
    } catch {
      setCopied('Could not copy automatically: select the pack text and copy it.');
    }
    window.open(GEMINI_URL, '_blank', 'noopener');
    const asked = kind === 'fix' ? props.error?.message ?? '' : request;
    addLog({ at: new Date().toISOString(), kind, request: asked, accepted: false, added: 0, removed: 0 });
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
                <button class="btn" onClick={() => sendPack('fix')}>Ask Gemini to fix</button>
              </div>
            </div>
          )}
          <pre class="code console" aria-label="What the box says">{props.consoleText || 'The box prints here.'}</pre>
        </div>
        <aside class="card" aria-label="Build with Gemini" style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          <div class="row" style={{ justifyContent: 'space-between' }}>
            <h2>Build with Gemini</h2>
            <span class="hint">AI log: {log.length}</span>
          </div>
          <label class="slider">
            <span>1 · What do you want the box to do?</span>
            <textarea rows={3} value={request} onInput={(e) => setRequest((e.target as HTMLTextAreaElement).value)}
              placeholder="When I shake the box, stop the beat and show STOP on the screen." />
          </label>
          <button class="btn primary" disabled={!request.trim()} onClick={() => sendPack('code')}>
            Copy prompt pack and open Gemini
          </button>
          {copied && <span class="hint">{copied}</span>}
          <label class="slider">
            <span>2 · Paste Gemini's whole answer</span>
            <textarea rows={4} value={reply} onInput={(e) => setReply((e.target as HTMLTextAreaElement).value)} />
          </label>
          {reply && !proposed && (
            <span class="hint">No Python block found in that answer. Ask Gemini to reply with one code block.</span>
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
          <button
            class="btn"
            disabled={!selection.trim()}
            onClick={() => sendPack('explain')}
            style={{ marginTop: 'auto' }}
          >
            Explain the selected lines
          </button>
        </aside>
      </div>
    </>
  );
}
