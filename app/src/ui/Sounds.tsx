import { useState } from 'preact/hooks';
import type { Project, SoundRecipe, Wave } from '../project/types';
import { buildPack, findBlock, proseOf } from '../ai/promptPack';
import { projectFacts, type AskInput } from '../ai/packText';
import { runHelper, SENDS_NOTICE, type HelperDraft } from '../ai/helperDraft';
import { getTeamCode } from '../ai/teamCode';
import { freshName, parseRecipe } from '../project/soundRecipe';
import { Recorder } from './Recorder';

const WAVES: Wave[] = ['sine', 'triangle', 'square', 'saw', 'noise'];

interface SliderDef {
  key: keyof SoundRecipe;
  label: string;
  min: number;
  max: number;
  step: number;
  fmt: (v: number) => string;
}

const SLIDERS: SliderDef[] = [
  { key: 'pitch', label: 'Pitch', min: 30, max: 9000, step: 1, fmt: (v) => `${v} Hz` },
  { key: 'attack_ms', label: 'Attack', min: 1, max: 200, step: 1, fmt: (v) => `${v} ms` },
  { key: 'decay_ms', label: 'Decay', min: 20, max: 1500, step: 10, fmt: (v) => `${v} ms` },
  {
    key: 'tone_hz', label: 'Tone (brightness, 0 = off)', min: 0, max: 9000, step: 100,
    fmt: (v) => (v ? `${(v / 1000).toFixed(1)} kHz` : 'off'),
  },
  { key: 'volume', label: 'Volume', min: 0, max: 1, step: 0.01, fmt: (v) => `${Math.round(v * 100)}%` },
  { key: 'fx', label: 'Effect send', min: 0, max: 1, step: 0.01, fmt: (v) => `${Math.round(v * 100)}%` },
];

export function Sounds(props: {
  project: Project;
  connected: boolean;
  onChange: (path: string, value: unknown) => void;
  onPlay: (name: string, where?: 'box' | 'here') => void;
  onAddSound: (name: string, recipe: SoundRecipe) => void;
  onClip: (name: string, wav: Uint8Array) => void;
  onAsk: (request: string, accepted: boolean) => void;
  draft: HelperDraft;                                  // lives in app.tsx, so it survives opening another panel
  onDraft: (change: Partial<HelperDraft>) => void;
  code: string;
  onRecordOnBox: (name: string) => void;
  boxNote: string;
}) {
  const names = Object.keys(props.project.sounds);
  const [sel, setSel] = useState(names[0]);
  const [showCode, setShowCode] = useState(true);
  const { request: idea, pasted, note, asking } = props.draft;
  const helperAnswer = props.draft.source === 'helper';
  const reply = helperAnswer ? props.draft.reply : pasted;   // the answer being shown: whichever was set last
  const setIdea = (request: string) => props.onDraft({ request });
  const clearAnswer = () => props.onDraft(helperAnswer ? { reply: '' } : { pasted: '' });
  const setNote = (note: string) => props.onDraft({ note });
  const s = props.project.sounds[sel];
  if (!s) return null;
  const set = (key: string, v: unknown) => props.onChange(`sounds.${sel}.${key}`, v);
  const parsed = reply.trim() ? parseRecipe(reply) : null;

  function addSound(name: string, recipe: SoundRecipe) {
    props.onAddSound(name, recipe);
    setSel(name);
  }

  function inputFor(): AskInput {
    return { kind: 'sound', request: idea, code: props.code, facts: projectFacts(props.project) };
  }

  async function askHelper() {
    const asked = idea;
    const ok = await runHelper(props.onDraft, {
      team: getTeamCode(),
      build: inputFor,
      onReply: (answer) => ({ reply: answer, source: 'helper' }),
    });
    if (ok) props.onAsk(asked, false);
  }

  // The fallback for when the helper is out of reach: copy the pack, use any AI chat, paste the answer below.
  async function copyPack() {
    try {
      await navigator.clipboard.writeText(buildPack(inputFor()));
      setNote('Copied. Paste it into any AI chat (Ctrl+V), then paste the answer below.');
    } catch {
      setNote('Could not copy automatically.');
    }
    props.onAsk(idea, false);
  }

  return (
    <>
      <div class="row">
        <h1>{sel.replace(/_/g, ' ')}</h1>
        <span class="spacer" />
        {props.connected && <button class="btn primary" onClick={() => props.onPlay(sel, 'box')}>Play on box</button>}
        <button class="btn" onClick={() => props.onPlay(sel, 'here')}>Play here</button>
      </div>
      <div class="soundlist" role="group" aria-label="Sounds">
        {names.map((n) => (
          <button key={n} aria-pressed={n === sel} onClick={() => setSel(n)}>{n.replace(/_/g, ' ')}</button>
        ))}
      </div>
      <div class="row" role="radiogroup" aria-label="Source">
        {WAVES.map((w) => (
          <button key={w} class="btn" role="radio" aria-checked={s.wave === w}
            style={s.wave === w ? { borderColor: 'var(--amber)', color: 'var(--amber)' } : undefined}
            onClick={() => set('wave', w)}>{w}</button>
        ))}
      </div>
      <div class="grid2">
        {SLIDERS.map((d) => {
          const value = (s[d.key] as number | undefined) ?? 0;
          return (
            <label class="slider" key={d.key}>
              <span><span>{d.label}</span><b>{d.fmt(value)}</b></span>
              <input type="range" min={d.min} max={d.max} step={d.step} value={value}
                onInput={(e) => set(d.key, Number((e.target as HTMLInputElement).value))} />
            </label>
          );
        })}
        <label class="slider">
          <span><span>Pitch drop</span><b>{s.drop ? `${s.drop.octaves} oct over ${s.drop.ms} ms` : 'off'}</b></span>
          <input type="range" min={0} max={4} step={0.25} value={s.drop?.octaves ?? 0}
            onInput={(e) => {
              const oct = Number((e.target as HTMLInputElement).value);
              set('drop', oct ? { octaves: oct, ms: s.drop?.ms ?? 60 } : null);
            }} />
        </label>
      </div>
      <label class="row">
        <input type="checkbox" checked={showCode} onChange={() => setShowCode(!showCode)} /> Show the code
      </label>
      {showCode && (
        <>
          <pre class="code">{`"${sel}": ${JSON.stringify(s, null, 2)}`}</pre>
          <pre class="code">{`box.sounds["${sel}"].decay = ${((s.decay_ms ?? 0) / 1000).toFixed(2)}`}</pre>
        </>
      )}
      <div class="row">
        <button class="btn" onClick={() => addSound(freshName(names), { ...s })}>New sound from this one</button>
      </div>
      <div class="grid2">
        <Recorder boxNote={props.boxNote}
          onRecordOnBox={props.connected ? () => props.onRecordOnBox(freshName(names, 'box_recording')) : undefined}
          onClip={(wav) => {
          const name = freshName(names, 'my_recording');
          const clipId = `mic_${crypto.randomUUID().replaceAll('-', '')}`;
          props.onClip(clipId, wav);
          addSound(name, { wave: 'clip', pitch: 220, decay_ms: 1000, volume: 0.8, clip: `${clipId}.wav` });
        }} />
        <div class="card" style={{ display: 'grid', gap: '8px' }}>
          <h2>Describe a sound</h2>
          <textarea
            rows={2}
            value={idea}
            onInput={(e) => setIdea((e.target as HTMLTextAreaElement).value)}
            placeholder="A deep bass drum that sounds like a heartbeat"
          />
          <button class="btn" disabled={!idea.trim() || asking} onClick={askHelper}>
            {asking ? 'Asking...' : 'Ask the helper'}
          </button>
          <span class="hint">{SENDS_NOTICE}</span>
          {note && <span class="hint" role="status">{note}</span>}
          <details>
            <summary>No Wi-Fi or no answer? Use any AI chat</summary>
            <div style={{ display: 'grid', gap: '8px', marginTop: '8px' }}>
              <button class="btn" disabled={!idea.trim()} onClick={copyPack}>Copy prompt</button>
              <textarea
                rows={3}
                value={pasted}
                onInput={(e) => props.onDraft({ pasted: (e.target as HTMLTextAreaElement).value, source: 'paste' })}
                placeholder="Paste the AI's answer here"
                aria-label="The AI's answer"
              />
            </div>
          </details>
          {parsed && !parsed.ok && !helperAnswer && <span class="hint" role="alert">{parsed.message}</span>}
          {parsed && !parsed.ok && helperAnswer && (
            <div class="card" role="alert" style={{ whiteSpace: 'pre-wrap' }}>
              {findBlock(reply, 'json').cutOff
                ? 'That answer was cut off before the sound ended, so it cannot be used. Ask again.'
                : `${parsed.message}\n\nHere is what it said:\n\n${proseOf(reply) || reply}`}
            </div>
          )}
          {parsed?.ok && proseOf(reply) && <span class="hint" style={{ whiteSpace: 'pre-wrap' }}>{proseOf(reply)}</span>}
          {parsed?.ok && (
            <button class="btn good" onClick={() => {
              addSound(freshName(names), parsed.recipe);
              props.onAsk(idea, true);
              clearAnswer();
            }}>Add this sound</button>
          )}
        </div>
      </div>
    </>
  );
}
