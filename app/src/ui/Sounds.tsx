import { useState } from 'preact/hooks';
import type { Project, SoundRecipe, Wave } from '../project/types';
import { buildPack, proseOf, type AiLogEntry } from '../ai/promptPack';
import { LIMITS, projectFacts, type AskInput } from '../ai/packText';
import { copyChatPrompt, type ChatDraft, type PatchDraft } from '../ai/chatDraft';
import { freshName, KIT, KIT_PITCH, kitRecipe, parseRecipe, TONE_TOP, type Kit, type KitVoice } from '../project/soundRecipe';
import { latestSoundNames } from '../state/useClips';
import { freshFlash, type PadFlash } from './live';
import { PrintPanel } from './PrintPanel';
import { PromptCopy } from './PromptCopy';
import { Recorder } from './Recorder';

const WAVES: Wave[] = ['sine', 'triangle', 'square', 'saw', 'noise'];

/** How far a kit drum's pitch can move: an octave down to an octave up, in half steps (the box clamps the same). */
const SEMITONES = Math.round(12 * Math.log2(KIT_PITCH.max));

/** A kit drum's pitch in Hz as half steps from its own pitch, and back. Pure, tested in test/kit.test.ts. */
export function halfSteps(pitch: number, root: number): number {
  const st = Math.round(12 * Math.log2(pitch / root));
  return Number.isFinite(st) ? Math.min(SEMITONES, Math.max(-SEMITONES, st)) : 0;
}
export const pitchOf = (steps: number, root: number) => Math.round(root * 2 ** (steps / 12) * 100) / 100;
export const halfStepWords = (st: number) => (st === 0 ? 'as made' : `${st > 0 ? '+' : ''}${st} (${st > 0 ? 'higher' : 'lower'})`);

/** What switching a sound to another wave or drum gives. A kit drum starts as it was made, at the sound's volume; a
 *  wave keeps the sound's numbers but drops what only a kit drum has. Pure, tested in test/kit.test.ts. */
export function switchedSound(s: SoundRecipe, to: Wave, drum: string | null, kit: Kit = KIT): SoundRecipe {
  if (to === 'kit') {
    const pick = drum && kit.voices[drum] ? drum : s.kit && kit.voices[s.kit] ? s.kit : kit.names[0];
    const made = kitRecipe(pick, s.volume, kit);
    if (s.fx !== undefined) made.fx = s.fx;
    if (!kit.voices[pick].choke && s.choke) made.choke = s.choke;
    return made;
  }
  const { kit: _drum, ...rest } = s;
  const fromKit = s.wave === 'kit';
  return { ...rest, wave: to, ...(fromKit ? { tone_hz: 0, decay_ms: Math.min(s.decay_ms, 1500) } : {}) };
}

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
  // A wave change replaces the whole sound: a kit drum has a field (kit) a wave does not, and the reverse
  const replace = (to: Wave, drum: string | null = null) => props.onChange(`sounds.${sel}`, switchedSound(s, to, drum));
  const kitVoice: KitVoice | undefined = s.wave === 'kit' && s.kit ? KIT.voices[s.kit] : undefined;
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
        {(KIT.names.length ? [...WAVES, 'kit' as Wave] : WAVES).map((w) => (
          <button key={w} class="btn" role="radio" aria-checked={s.wave === w}
            style={s.wave === w ? { borderColor: 'var(--amber)', color: 'var(--amber)' } : undefined}
            onClick={() => (s.wave === w ? undefined : s.wave === 'kit' || w === 'kit' ? replace(w) : set('wave', w))}>
            {w === 'kit' ? 'drum kit' : w}
          </button>
        ))}
      </div>
      {s.wave === 'kit' && <KitControls s={s} voice={kitVoice} set={set} pick={(drum) => replace('kit', drum)} />}
      {s.wave !== 'kit' && <div class="grid2">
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
      </div>}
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

/** A kit drum's controls: which drum, then pitch in half steps, LENGTH up to the drum's own length, TONE and volume. */
function KitControls(props: { s: SoundRecipe; voice: KitVoice | undefined; set: (key: string, v: unknown) => void; pick: (drum: string) => void }) {
  const { s, voice, set } = props;
  const range = (label: string, shown: string, min: number, max: number, step: number, value: number, to: (v: number) => void) => (
    <label class="slider">
      <span><span>{label}</span><b>{shown}</b></span>
      <input type="range" min={min} max={max} step={step} value={value} onInput={(e) => to(Number((e.target as HTMLInputElement).value))} />
    </label>
  );
  return (
    <div class="grid2">
      <label class="slider">
        <span><span>Drum</span></span>
        <select value={voice ? s.kit : ''} onChange={(e) => props.pick((e.target as HTMLSelectElement).value)}>
          {!voice && <option value="" disabled>Pick a drum</option>}
          {KIT.names.map((n) => <option key={n} value={n}>{n.replace(/_/g, ' ')}</option>)}
        </select>
      </label>
      {voice && (() => {
        const steps = halfSteps(s.pitch, voice.root_hz);
        const length = Math.min(s.decay_ms, voice.length_ms);
        const tone = s.tone_hz ?? 0;
        return (
          <>
            {range('Pitch (half steps)', halfStepWords(steps), -SEMITONES, SEMITONES, 1, steps, (v) => set('pitch', pitchOf(v, voice.root_hz)))}
            {range('Length (shorter cuts the drum off)', length >= voice.length_ms ? 'full' : `${Math.round(length)} ms`,
              20, Math.round(voice.length_ms), 1, Math.round(length), (v) => set('decay_ms', v >= Math.round(voice.length_ms) ? voice.length_ms : v))}
            {range('Tone (darker, 0 = off)', tone ? `${(tone / 1000).toFixed(1)} kHz` : 'off', 0, TONE_TOP, 100, tone, (v) => set('tone_hz', v))}
            {range('Volume', `${Math.round(s.volume * 100)}%`, 0, 1, 0.01, s.volume, (v) => set('volume', v))}
            {range('Effect send', `${Math.round((s.fx ?? 0) * 100)}%`, 0, 1, 0.01, s.fx ?? 0, (v) => set('fx', v))}
          </>
        );
      })()}
      {!voice && <p class="hint" role="alert">This sound names a drum the kit does not have. Pick one from the list.</p>}
    </div>
  );
}
