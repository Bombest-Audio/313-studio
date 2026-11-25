import { useState } from 'preact/hooks';
import { DRY_SAMPLES } from '../audio/drySamples';
import { effectsAreOff, effectWords, printPair, printThrough } from '../audio/print';
import { playSamples } from '../audio/virtualBox';
import { decodeWav } from '../audio/wav';
import { clipNameOf, type Clips } from '../project/projectFile';
import { freshName } from '../project/soundRecipe';
import type { Project, SoundRecipe } from '../project/types';
import { latestClips } from '../state/useClips';

const PAIRS = Array.from({ length: 6 }, (_, i) => i * 2);      // pads 1 and 2, up to 11 and 12
const FIRST_PAIR = 8;                                          // pads 9 and 10: not rows of the beat, not an effect pad
const PACK_VOLUME = 0.8;

/** What can be printed: the dry pack, then the team's own recordings. */
export function printChoices(project: Project, clips: Clips): { value: string; label: string }[] {
  const pack = DRY_SAMPLES.map((s) => ({ value: `pack ${s.id}`, label: s.label }));
  const mine = Object.entries(project.sounds)
    .filter(([, sound]) => Object.hasOwn(clips, clipNameOf(sound) ?? ''))
    .map(([name]) => ({ value: `mine ${name}`, label: `Your recording: ${name.replace(/_/g, ' ')}` }));
  return [...pack, ...mine];
}

const made = new Map<string, Float32Array>();

/** The dry sound for a choice, at the box's rate. Null when its audio is not here. */
export function dryFor(choice: string, project: Project, clips: Clips): Float32Array | null {
  const [kind, id] = [choice.slice(0, 4), choice.slice(5)];
  if (kind === 'mine') {
    const wav = clips[clipNameOf(project.sounds[id] ?? {}) ?? ''];
    return wav ? decodeWav(wav)?.samples ?? null : null;
  }
  const sample = DRY_SAMPLES.find((s) => s.id === id);
  if (sample && !made.has(id)) made.set(id, sample.make());
  return made.get(id) ?? null;
}

const recording = (clip: string, volume: number): SoundRecipe => ({ wave: 'clip', pitch: 220, decay_ms: 1000, volume, clip: `${clip}.wav` });

/** Print a dry sound through the team's effects, and put the dry one and the printed one next to each other on two pads. */
export function PrintPanel(props: {
  project: Project;
  onChange: (path: string, value: unknown) => void;
  onAddSound: (name: string, recipe: SoundRecipe) => void;
  onClip: (name: string, wav: Uint8Array) => void;
}) {
  const { project } = props;
  const clips = latestClips();
  const choices = printChoices(project, clips);
  const [picked, setPicked] = useState(choices[0].value);
  const [pad, setPad] = useState(FIRST_PAIR);
  const [note, setNote] = useState('');
  const choice = choices.some((c) => c.value === picked) ? picked : choices[0].value;
  const off = effectsAreOff(project.fx);

  function withDry(use: (dry: Float32Array) => void) {
    const dry = dryFor(choice, project, clips);
    if (dry?.length) use(dry);
    else setNote('That sound could not be read. Pick another one.');
  }

  function putOnPads(dry: Float32Array) {
    const names = Object.keys(project.sounds);
    const mine = choice.startsWith('mine ') ? choice.slice(5) : null;
    const volume = mine ? project.sounds[mine].volume : PACK_VOLUME;
    const base = mine ?? choice.slice(5);
    const pair = printPair(dry, project.fx);
    const addOne = (kind: 'dry' | 'wet', wav: Uint8Array) => {
      const name = freshName(names, `${kind}_${base}`);
      const clip = `${kind}_${crypto.randomUUID().replaceAll('-', '')}`;
      names.push(name);
      props.onClip(clip, wav);
      props.onAddSound(name, recording(clip, volume));
      return name;
    };
    props.onChange(`pads.${pad}`, mine ?? addOne('dry', pair.dry));       // a recording is its own dry sound
    props.onChange(`pads.${pad + 1}`, addOne('wet', pair.wet));
    setNote(`Pad ${pad + 1} is dry. Pad ${pad + 2} has your effects. Press Save to box to keep them.`);
  }

  return (
    <div class="card" style={{ display: 'grid', gap: '8px' }}>
      <h2>Print a sound through your effects</h2>
      <p class="hint">
        {off
          ? 'All your effects are off, so both would sound the same. Turn some up under Controls, Effects.'
          : `Your effects now: ${effectWords(project.fx)}. Change them under Controls, Effects.`}
      </p>
      <div class="row">
        <label class="slider">
          <span>Dry sound</span>
          <select value={choice} onChange={(e) => setPicked((e.target as HTMLSelectElement).value)}>
            {choices.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
        </label>
        <label class="slider">
          <span>Pads</span>
          <select value={String(pad)} onChange={(e) => setPad(Number((e.target as HTMLSelectElement).value))}>
            {PAIRS.map((n) => <option key={n} value={String(n)}>{`${n + 1} and ${n + 2}`}</option>)}
          </select>
        </label>
      </div>
      <div class="row">
        <button class="btn" onClick={() => withDry(playSamples)}>Hear it dry</button>
        <button class="btn" disabled={off} onClick={() => withDry((dry) => playSamples(printThrough(dry, project.fx)))}>
          Hear it through your effects
        </button>
        <button class="btn primary" disabled={off} onClick={() => withDry(putOnPads)}>Put both on pads</button>
      </div>
      {note && <span class="hint" role="status">{note}</span>}
    </div>
  );
}
