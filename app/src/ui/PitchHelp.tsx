// "Get help with our name and pitch": builds a prompt for the team's own AI chat and copies it. The built-in helper
// is for code; this goes to the AI chat account each team has on the day. Nothing is sent from here.
import { useState } from 'preact/hooks';
import type { Project } from '../project/types';
import { briefOf } from '../project/brief';
import { buildPitchPrompt, PITCH_REQUEST_MAX } from '../ai/pitchPrompt';
import { textOf } from './fromEvent';

export function PitchHelp(props: { project: Project; onAddToLog: (request: string) => void }) {
  const [request, setRequest] = useState('');
  const [clipboard, setClipboard] = useState<{ prompt: string; copied: boolean } | null>(null);
  const prompt = buildPitchPrompt({
    request, brief: briefOf(props.project), personality: props.project.personality, bootName: props.project.screen.boot_text,
  });
  const currentResult = clipboard?.prompt === prompt ? clipboard : null;

  async function copy() {
    try {
      await navigator.clipboard.writeText(prompt);
      setClipboard({ prompt, copied: true });
    } catch {
      setClipboard({ prompt, copied: false });
    }
  }

  return (
    <>
      <h2>Get help with our name and pitch</h2>
      <p class="hint">This makes a prompt for your team's AI chat. It holds your card and pitch lines, but not the one person.</p>
      <label class="slider" style={{ maxWidth: '480px' }}>
        <span>What do you want help with?</span>
        <textarea
          rows={2} maxLength={PITCH_REQUEST_MAX} value={request}
          placeholder="Five names for our box, or make our problem line shorter."
          onInput={(e) => { setRequest(textOf(e)); setClipboard(null); }}
        />
      </label>
      <div class="row">
        <button class="btn" onClick={copy}>Copy prompt for your team's AI chat</button>
        <button class="btn" disabled={!currentResult || !request.trim()} onClick={() => props.onAddToLog(request)}>Write it in the AI log</button>
      </div>
      {currentResult?.copied && <p class="hint" role="status">Copied. Paste it into your team's AI chat (Ctrl+V). Then add what you kept to the AI log.</p>}
      {currentResult && !currentResult.copied && (
        <label class="slider" style={{ maxWidth: '480px' }}>
          <span>Select the text and press Ctrl+C</span>
          <textarea rows={8} readOnly value={currentResult.prompt} onFocus={(e) => (e.target as HTMLTextAreaElement).select()} />
        </label>
      )}
    </>
  );
}
