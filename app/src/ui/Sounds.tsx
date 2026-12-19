import { useState } from 'preact/hooks';
import type { Project, SoundRecipe, Wave } from '../project/types';
import { buildPack, KIT_ROOTS, proseOf, type AiLogEntry } from '../ai/promptPack';
import { LIMITS, projectFacts, type AskInput } from '../ai/packText';
import { copyChatPrompt, parseSoundAnswer, resolveEdit, type ChatDraft, type PatchDraft, type SoundEdit } from '../ai/chatDraft';
import {
  freshName, KIT, KIT_PITCH, kitRecipe, noteHz, noteLabel, noteMidi, noteOf, pitchOfRecipe, PRESETS, RELEASE,
  resolveSound, TONE_TOP, type Kit, type KitVoice, type Preset, type Presets,
} from '../project/soundRecipe';
import { latestSoundNames } from '../state/useClips';
import { freshFlash, type PadFlash } from './live';
import { PrintPanel } from './PrintPanel';
import { PromptCopy } from './PromptCopy';
import { Recorder } from './Recorder';

const WAVES: Wave[] = ['sine', 'triangle', 'square', 'saw', 'pulse', 'noise', 'warm', 'dirty', 'organ', 'chip_tri', 'pulse12'];

/** How far a kit drum's pitch can move: an octave down to an octave up, in half steps (the box clamps the same). */
const SEMITONES = Math.round(12 * Math.log2(KIT_PITCH.max));

/** A kit drum's pitch in Hz as half steps from its own pitch, and back. Pure, tested in test/kit.test.ts. */
export function halfSteps(pitch: number, root: number): number {
  const st = Math.round(12 * Math.log2(pitch / root));
  return Number.isFinite(st) ? Math.min(SEMITONES, Math.max(-SEMITONES, st)) : 0;
}
export const pitchOf = (steps: number, root: number) => Math.round(root * 2 ** (steps / 12) * 100) / 100;
export const halfStepWords = (st: number) => (st === 0 ? 'as made' : `${st > 0 ? '+' : ''}${st} (${st > 0 ? 'higher' : 'lower'})`);

/** How long a kit drum plays, in ms. A drum that gives no decay_ms (the starter kit's do not) plays in full. */
export const kitLength = (s: Pick<SoundRecipe, 'decay_ms'>, voice: KitVoice) =>
  Number.isFinite(s.decay_ms) ? Math.min(s.decay_ms, voice.length_ms) : voice.length_ms;

/** What switching a sound to another wave or drum gives. A kit drum starts as it was made, at the sound's volume; a
 *  wave keeps the sound's numbers but drops what only a kit drum has. A drum that gives no pitch or decay_ms (the
 *  starter kit's do not) passes on its own. Pure, tested in test/kit.test.ts. */
export function switchedSound(s: SoundRecipe, to: Wave, drum: string | null, kit: Kit = KIT): SoundRecipe {
  if (to === 'kit') {
    const pick = drum && kit.voices[drum] ? drum : s.kit && kit.voices[s.kit] ? s.kit : kit.names[0];
    const made = kitRecipe(pick, s.volume, kit);       // a drum has no note, preset, hold or filter
    if (s.fx !== undefined) made.fx = s.fx;
    if (!kit.voices[pick].choke && s.choke) made.choke = s.choke;
    return made;
  }
  const { kit: _drum, like: _like, ...rest } = s;
  if (s.wave !== 'kit') return { ...rest, wave: to };
  const voice = s.kit ? kit.voices[s.kit] : undefined;
  const pitch = Number.isFinite(s.pitch) ? s.pitch : voice?.root_hz ?? 220;   // a drum the kit lacks: A3
  const length = voice ? kitLength(s, voice) : Number.isFinite(s.decay_ms) ? s.decay_ms : 1500;
  return { ...rest, wave: to, pitch, tone_hz: 0, decay_ms: Math.min(length, 1500) };
}

// ---------- notes and presets on the Sounds page. Pure, tested in test/soundsPage.test.ts ----------

/** A sound's pitch and note moved by some half steps. A sound with no note gets the nearest one first. Null when the
 *  result would be outside what the box plays. */
export function stepNote(s: Pick<SoundRecipe, 'pitch' | 'note'>, semis: number): { pitch: number; note: string } | null {
  const from = noteMidi(s.note) ?? noteMidi(noteOf(s.pitch));
  if (from === null) return null;
  const midi = from + semis;
  const name = `${['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'][((midi % 12) + 12) % 12]}${Math.floor(midi / 12) - 1}`;
  const hz = noteHz(name);
  return hz === null ? null : { pitch: hz, note: name };
}

/** The sound with a note typed by name ("C3"), or a problem in words. */
export function withNote<S extends SoundRecipe>(s: S, typed: string): { sound: S } | { problem: string } {
  const hz = noteHz(typed);
  if (hz === null) return { problem: noteMidi(typed) === null
    ? 'Write a note name like C3, F#2 or Bb4. C4 is middle C.'
    : 'That note is too low or too high for the box.' };
  return { sound: { ...s, pitch: hz, note: noteLabel(typed) } };
}

/** The sound at a new pitch in Hz: a note it had no longer applies. */
export function withPitch<S extends SoundRecipe>(s: S, pitch: number): S {
  const { note: _note, ...rest } = s;
  return { ...rest, pitch } as S;
}

/** Presets grouped by family, in the order the file lists them. */
export function presetGroups(presets: Presets = PRESETS): { family: string; presets: Preset[] }[] {
  const groups: { family: string; presets: Preset[] }[] = [];
  for (const p of presets.list) {
    const group = groups.find((g) => g.family === p.family);
    if (group) group.presets.push(p);
    else groups.push({ family: p.family, presets: [p] });
  }
  return groups;
}

/** A sound remade from a preset. A synth sound keeps its own note, so a tune of many sounds stays in tune. */
export function fromPreset(s: SoundRecipe, name: string, presets: Presets = PRESETS, kit: Kit = KIT): SoundRecipe | null {
  const keep = s.wave === 'kit' || s.wave === 'clip' ? {} : s.note && noteHz(s.note) !== null ? { note: s.note } : { pitch: s.pitch };
  const out = resolveSound({ like: name, ...keep }, presets, kit);
  return out.ok ? out.recipe : null;
}

/** One change from a pasted answer, worked out into the sound it makes. */
export interface AnswerChange {
  edit: SoundEdit;
  recipe: SoundRecipe;
}

/** Read an answer from the team's AI chat (chatDraft.ts) and work each change out into a sound (resolveEdit). The first
 *  change that can't be made refuses the whole answer, so nothing is half done. */
export function readAnswer(pasted: string, sounds: Record<string, SoundRecipe>):
  { ok: true; changes: AnswerChange[]; notes: string[] } | { ok: false; message: string } {
  const answer = parseSoundAnswer(pasted, sounds);
  if (!answer.ok) return answer;
  const changes: AnswerChange[] = [];
  const notes = [...answer.notes];
  for (const edit of answer.edits) {
    const out = resolveEdit(edit, sounds);
    if (!out.ok) return { ok: false, message: `${edit.sound.replace(/_/g, ' ')}: ${out.message}` };
    changes.push({ edit, recipe: out.recipe });
    notes.push(...out.notes.map((n) => `${edit.sound.replace(/_/g, ' ')}: ${n}`));
  }
  return { ok: true, changes, notes: [...new Set(notes)] };
}

/** One line for students on what a change does. */
export function changeWords(edit: SoundEdit): string {
  const name = edit.sound.replace(/_/g, ' ');
  const parts = [edit.isNew ? `New sound ${name}` : `Change ${name}`];
  if (edit.like) parts.push(`from ${edit.like.replace(/_/g, ' ')}`);
  if (edit.kit) parts.push(`as the ${edit.kit.replace(/_/g, ' ')} drum`);
  if (edit.note) parts.push(`on ${edit.note}`);
  const moves = Object.entries(edit.moves).map(([m, v]) => `${m} ${v > 0 ? '+' : ''}${v}`);
  if (moves.length) parts.push(`(${moves.join(', ')})`);
  if (edit.pad !== null) parts.push(`on pad ${edit.pad + 1}`);
  return parts.join(' ');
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
  { key: 'attack_ms', label: 'Attack', min: 1, max: 200, step: 1, fmt: (v) => `${v} ms` },
  { key: 'decay_ms', label: 'Decay', min: 20, max: 1500, step: 10, fmt: (v) => `${v} ms` },
  {
    key: 'tone_hz', label: 'Tone (filter, 0 = off)', min: 0, max: 9000, step: 100,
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
  /** Play here while held: down starts the sound, up lets a "hold" sound go over its release. */
  onHold?: (name: string, down: boolean) => void;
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
  const parsed = pasted.trim() ? readAnswer(pasted, props.project.sounds) : null;
  const synth = s.wave !== 'kit' && s.wave !== 'clip';

  function addSound(name: string, recipe: SoundRecipe) {
    props.onAddSound(name, recipe);
    setSel(name);
  }

  function inputFor(): AskInput {
    return { kind: 'sound', request: idea, code: props.code, facts: projectFacts(props.project, null, KIT_ROOTS) };
  }

  const prompt = idea.trim() ? buildPack(inputFor()) : '';
  const copied = props.draft.copy && props.draft.copy.prompt === prompt ? props.draft.copy : null;

  const copyPrompt = () => copyChatPrompt(prompt, props.draft, props.onDraft, props.onLog, 'sound', idea);

  function addPasted() {
    if (!parsed?.ok) return;
    for (const c of parsed.changes) {
      if (c.edit.isNew) addSound(c.edit.sound, c.recipe);
      else props.onChange(`sounds.${c.edit.sound}`, c.recipe);
      if (c.edit.pad !== null) props.onChange(`pads.${c.edit.pad}`, c.edit.sound);
    }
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
        <HoldButton name={sel} onPlay={() => props.onPlay(sel, 'here')} onHold={props.onHold} hold={!!s.hold} />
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
      {PRESETS.names.length > 0 && s.wave !== 'clip' && (
        <PresetPicker key={sel} current={s.like ?? null} onPick={(name) => {
          const made = fromPreset(s, name);
          if (made) props.onChange(`sounds.${sel}`, made);
        }} />
      )}
      {s.wave === 'kit' && <KitControls s={s} voice={kitVoice} set={set} pick={(drum) => replace('kit', drum)} />}
      {synth && <NoteControl key={sel} s={s} onSound={(next) => props.onChange(`sounds.${sel}`, next)} />}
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
          <span><span>Pitch drop (below 0 it rises)</span><b>{dropWords(s.drop)}</b></span>
          <input type="range" min={-4} max={4} step={0.25} value={s.drop?.octaves ?? 0}
            onInput={(e) => {
              const oct = Number((e.target as HTMLInputElement).value);
              set('drop', oct ? { octaves: oct, ms: s.drop?.ms ?? 60 } : null);
            }} />
        </label>
        {s.wave !== 'noise' && (
          <div style={{ display: 'grid', gap: '4px' }} role="radiogroup" aria-label="Tone filter keeps">
            <span class="hint">Tone filter keeps <b style={{ color: 'var(--amber)' }}>{FILTER_WORDS[s.filter ?? 'low']}</b></span>
            <div class="row">
              {(['low', 'high', 'band'] as const).map((f) => (
                <button key={f} class="btn" role="radio" aria-checked={(s.filter ?? 'low') === f}
                  style={(s.filter ?? 'low') === f ? { borderColor: 'var(--amber)', color: 'var(--amber)' } : undefined}
                  onClick={() => set('filter', f)}>{FILTER_WORDS[f]}</button>
              ))}
            </div>
          </div>
        )}
        <label class="row">
          <input type="checkbox" checked={!!s.hold}
            onChange={() => props.onChange(`sounds.${sel}`, { ...s, hold: !s.hold, release_ms: s.release_ms ?? RELEASE.fallback })} />
          Hold while the pad is down
        </label>
        {s.hold && (
          <label class="slider">
            <span><span>Release (fade after you let go)</span><b>{`${Math.round(s.release_ms ?? RELEASE.fallback)} ms`}</b></span>
            <input type="range" min={RELEASE.min} max={RELEASE.max} step={5} value={s.release_ms ?? RELEASE.fallback}
              onInput={(e) => set('release_ms', Number((e.target as HTMLInputElement).value))} />
          </label>
        )}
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
          onClip={(wav, fromFile) => {
          const name = freshName(latestSoundNames(), fromFile ?? 'my_recording');       // two seconds on, `names` can be old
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
          {parsed?.ok && (
            <ul class="hint" aria-label="What this answer changes">
              {parsed.changes.map((c) => <li key={c.edit.sound}>{changeWords(c.edit)}</li>)}
              {parsed.notes.map((n) => <li key={n}>{n}</li>)}
            </ul>
          )}
          <button class="btn good" disabled={!parsed?.ok} onClick={addPasted}>
            {!parsed?.ok ? 'Add this sound' : parsed.changes.length > 1 ? `Make these ${parsed.changes.length} changes`
              : parsed.changes[0].edit.isNew ? 'Add this sound' : `Change ${parsed.changes[0].edit.sound.replace(/_/g, ' ')}`}
          </button>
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
        const length = kitLength(s, voice);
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

const FILTER_WORDS = { low: 'the lows', high: 'the highs', band: 'a band' } as const;

function dropWords(drop: SoundRecipe['drop']): string {
  if (!drop || !drop.octaves) return 'off';
  return drop.octaves > 0 ? `falls ${drop.octaves} oct in ${drop.ms} ms` : `rises ${-drop.octaves} oct in ${drop.ms} ms`;
}

/** Play here. A sound that holds plays while the button is held down, with the mouse, a finger or Space or Enter. */
function HoldButton(props: { name: string; hold: boolean; onPlay: () => void; onHold?: (name: string, down: boolean) => void }) {
  const { onHold, name } = props;
  if (!onHold) return <button class="btn" onClick={props.onPlay}>Play here</button>;
  const up = () => onHold(name, false);
  return (
    <button class="btn" aria-label={props.hold ? 'Play here: holds while you press' : 'Play here'}
      onPointerDown={(e) => { (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId); onHold(name, true); }}
      onPointerUp={up} onPointerCancel={up} onLostPointerCapture={up}
      onKeyDown={(e) => { if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) { e.preventDefault(); onHold(name, true); } }}
      onKeyUp={(e) => { if (e.key === ' ' || e.key === 'Enter') up(); }}
      onBlur={up}>
      Play here
    </button>
  );
}

/** Pick a preset, read what it is, then use it. The sound keeps its own note. */
function PresetPicker(props: { current: string | null; onPick: (name: string) => void }) {
  const [pick, setPick] = useState(props.current && PRESETS.byName[props.current] ? props.current : PRESETS.names[0]);
  const chosen = PRESETS.byName[pick];
  return (
    <div class="grid2">
      <label class="slider">
        <span><span>Start from a preset</span></span>
        <select value={pick} onChange={(e) => setPick((e.target as HTMLSelectElement).value)}>
          {presetGroups().map((g) => (
            <optgroup key={g.family} label={g.family}>
              {g.presets.map((p) => <option key={p.name} value={p.name}>{p.name.replace(/_/g, ' ')}</option>)}
            </optgroup>
          ))}
        </select>
      </label>
      <div style={{ display: 'grid', gap: '4px', alignContent: 'end' }}>
        {chosen && <span class="hint">{chosen.about}{chosen.tags.length ? `. Good for ${chosen.tags.map((t) => t.replace(/_/g, ' ')).join(', ')}.` : ''}</span>}
        <button class="btn" disabled={!chosen} onClick={() => props.onPick(pick)}>Use {pick.replace(/_/g, ' ')}</button>
      </div>
    </div>
  );
}

/** The note a synth sound plays, by name: type it, or step it with the buttons. Pitch in Hz is there too. */
function NoteControl(props: { s: SoundRecipe; onSound: (s: SoundRecipe) => void }) {
  const { s, onSound } = props;
  const shown = s.note ?? noteOf(s.pitch) ?? '';
  const [typed, setTyped] = useState<string | null>(null);
  const result = typed !== null && typed.trim() ? withNote(s, typed.trim()) : null;
  const problem = result && 'problem' in result ? result.problem : null;
  const step = (semis: number) => {
    const next = stepNote(s, semis);
    if (next) onSound({ ...s, ...next });
    setTyped(null);
  };
  const hz = pitchOfRecipe(s);
  return (
    <div class="grid2">
      <div style={{ display: 'grid', gap: '4px' }}>
        <label class="slider" for="note-name"><span><span>Note (C4 is middle C)</span><b>{shown || 'none'}</b></span></label>
        <div class="row">
          <button class="btn" aria-label="-12: down an octave" onClick={() => step(-12)}>-12</button>
          <button class="btn" aria-label="-1: down a half step" onClick={() => step(-1)}>-1</button>
          <input id="note-name" type="text" size={4} value={typed ?? shown} aria-invalid={!!problem}
            aria-describedby={problem ? 'note-problem' : undefined}
            onInput={(e) => {
              const text = (e.target as HTMLInputElement).value;
              setTyped(text);
              const r = withNote(s, text.trim());
              if ('sound' in r) onSound(r.sound);
            }}
            onBlur={() => setTyped(null)} />
          <button class="btn" aria-label="+1: up a half step" onClick={() => step(1)}>+1</button>
          <button class="btn" aria-label="+12: up an octave" onClick={() => step(12)}>+12</button>
        </div>
        {problem && <span id="note-problem" class="hint" role="alert">{problem}</span>}
      </div>
      <label class="slider">
        <span><span>Pitch</span><b>{`${Math.round(hz)} Hz`}</b></span>
        <input type="range" min={30} max={9000} step={1} value={hz}
          onInput={(e) => onSound(withPitch(s, Number((e.target as HTMLInputElement).value)))} />
      </label>
    </div>
  );
}
