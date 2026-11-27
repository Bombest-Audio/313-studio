import { useState } from 'preact/hooks';
import type { Project, SoundRecipe, Wave } from '../project/types';
import { buildPack, proseOf, type AiLogEntry } from '../ai/promptPack';
import { LIMITS, projectFacts, type AskInput } from '../ai/packText';
import { copyChatPrompt, type ChatDraft, type PatchDraft } from '../ai/chatDraft';
import { freshName, parseRecipe } from '../project/soundRecipe';
import { latestSoundNames } from '../state/useClips';
import { freshFlash, type PadFlash } from './live';
import { PrintPanel } from './PrintPanel';
import { PromptCopy } from './PromptCopy';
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
  onLog: (entry: AiLogEntry) => void;
  /** A pasted recipe became a sound: mark the entry made when its prompt was copied as used. */
  onUsed: (id: string | null, used: { kind: 'sound'; request: string; added: number; removed: number }) => void;
  draft: ChatDraft;                                    // lives in app.tsx, so it survives opening another panel
  onDraft: PatchDraft<ChatDraft>;
  code: string;
  onRecordOnBox?: (name: string) => void;              // not set on a box with no mic
  boxNote: string;
  busy: string | null;
  onBoxProject?: () => Promise<unknown>;
  flash?: PadFlash | null;                             // the last pad pressed, on the box or the picture of it
}) {
  const names = Object.keys(props.project.sounds);
  const effectsBox = props.project.personality === 'effects_box';
  const [sel, setSel] = useState(names[0]);
  const [showCode, setShowCode] = useState(true);
  const { request: idea, pasted } = props.draft;
  const setIdea = (request: string) => props.onDraft({ request });
  const { onRecordOnBox } = props;
  const s = props.project.sounds[sel];
  if (!s) return null;
  const set = (key: string, v: unknown) => props.onChange(`sounds.${sel}.${key}`, v);
  const parsed = pasted.trim() ? parseRecipe(pasted) : null;

  function addSound(name: string, recipe: SoundRecipe) {
    props.onAddSound(name, recipe);
    setSel(name);
  }

  function inputFor(): AskInput {
    return { kind: 'sound', request: idea, code: props.code, facts: projectFacts(props.project) };
  }

  const prompt = idea.trim() ? buildPack(inputFor()) : '';
  const copied = props.draft.copy && props.draft.copy.prompt === prompt ? props.draft.copy : null;

  const copyPrompt = () => copyChatPrompt(prompt, props.draft, props.onDraft, props.onLog, 'sound', idea);

  function addPasted() {
    if (!parsed?.ok) return;
    addSound(freshName(names), parsed.recipe);
    props.onUsed(copied ? props.draft.entryId : null, { kind: 'sound', request: idea, added: 0, removed: 0 });
    props.onDraft({ pasted: '', copy: null, entryId: null });
  }

  return (
    <>
      <div class="row">
        <h1>{sel.replace(/_/g, ' ')}</h1>
        {props.flash && freshFlash(props.flash) && (
          <span key={props.flash.id} class="pad-flash" role="status">Pad {props.flash.pad + 1}: {props.flash.name}</span>
        )}
        <span class="spacer" />
        <button class="btn" onClick={() => addSound(freshName(names), { ...s })}>New sound from this one</button>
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
      {effectsBox && (
        <PrintPanel
          project={props.project} busy={props.busy} onChange={props.onChange} onAddSound={props.onAddSound} onClip={props.onClip}
          onBoxProject={props.onBoxProject}
        />
      )}
      <div class="grid2">
        <Recorder boxNote={props.boxNote} playsDry={effectsBox}
          onRecordOnBox={props.connected && onRecordOnBox ? () => onRecordOnBox(freshName(names, 'box_recording')) : undefined}
          onClip={(wav) => {
          const name = freshName(latestSoundNames(), 'my_recording');       // two seconds on, `names` can be old
          const clipId = `mic_${crypto.randomUUID().replaceAll('-', '')}`;
          props.onClip(clipId, wav);
          addSound(name, { wave: 'clip', pitch: 220, decay_ms: 1000, volume: 0.8, clip: `${clipId}.wav` });
        }} />
        <div class="card" style={{ display: 'grid', gap: '8px' }}>
          <h2>Describe a sound</h2>
          <label class="slider">
            <span>What sound do you want?</span>
            <textarea rows={2} maxLength={LIMITS.request} value={idea}
              onInput={(e) => setIdea((e.target as HTMLTextAreaElement).value)}
              placeholder="A deep bass drum that sounds like a heartbeat" />
          </label>
          <button class="btn" disabled={!prompt || copied?.copied === null} onClick={copyPrompt}>Copy sound prompt for your team's AI chat</button>
          <PromptCopy copy={copied} />
          <label class="slider">
            <span>Paste the sound recipe here</span>
            <textarea rows={3} value={pasted}
              onInput={(e) => props.onDraft({ pasted: (e.target as HTMLTextAreaElement).value })} />
          </label>
          {parsed && !parsed.ok && <span class="hint" role="alert">{parsed.message}</span>}
          {parsed?.ok && proseOf(pasted) && <span class="hint" style={{ whiteSpace: 'pre-wrap' }}>{proseOf(pasted)}</span>}
          <button class="btn good" disabled={!parsed?.ok} onClick={addPasted}>Add this sound</button>
        </div>
      </div>
    </>
  );
}
