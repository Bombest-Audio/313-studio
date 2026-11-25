import { useEffect, useRef, useState } from 'preact/hooks';
import { DRY_SAMPLES } from '../audio/drySamples';
import { effectsAreOff, effectWords, fxFromBox, printPair, printThrough } from '../audio/print';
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

/** True when `name` is a print that only this pad uses, so a new print may take its place. */
function isOwnPrint(project: Project, name: string, pad: number): boolean {
  if (!Object.hasOwn(project.sounds, name) || clipNameOf(project.sounds[name]) !== name) return false;
  const onAnotherPad = project.pads.some((sound, n) => sound === name && n !== pad);
  const shared = Object.entries(project.sounds).some(([other, sound]) => other !== name && sound.clip === `${name}.wav`);
  const inTheBeat = project.pads[pad] !== name && project.beat.patterns.some((pattern) => pattern[name]?.includes('x'));
  return !onAnotherPad && !shared && !inTheBeat;
}

/** The sound a print goes into. Printing to the same pad again uses the same sound and the same file, so Save to box does
 *  not get slower with every print. The sound being printed (source) is never reused. A sound and its recording have the
 *  same name. */
export function printName(project: Project, kind: 'dry' | 'wet', pad: number, source: string | null = null): string {
  const base = `${kind}_${pad + 1}`;
  const there = project.pads[pad] ?? '';
  const reuse = [there, base].find((name) => name !== source && (name === base || name.startsWith(`${base}_`)) && isOwnPrint(project, name, pad));
  const clips = Object.values(project.sounds).map((sound) => clipNameOf(sound) ?? '');
  return reuse ?? freshName([...Object.keys(project.sounds), ...clips], base);
}

/** The recipe for a print. A volume the team set on the last print stays. */
function printRecipe(project: Project, name: string, volume: number): SoundRecipe {
  const last = Object.hasOwn(project.sounds, name) ? project.sounds[name] : null;
  return { ...(last ?? { pitch: 220, decay_ms: 1000, volume }), wave: 'clip', clip: `${name}.wav` };
}

const OFF_NOTE = 'All your effects are off, so both would sound the same. Turn some up, then try again.';

export interface PrintProps {
  project: Project;
  /** What the box is doing now ("Save to box"), or null. Nothing on the pads can change while it saves. */
  busy: string | null;
  onChange: (path: string, value: unknown) => void;
  onAddSound: (name: string, recipe: SoundRecipe) => void;
  onClip: (name: string, wav: Uint8Array) => void;
  /** Ask the connected box for its project: its knobs and its code change the effects there. Not set: no box to ask. */
  onBoxProject?: () => Promise<unknown>;
}

/** Put a dry sound and its print on a pad and the pad after it. Gives back the note for the team. */
export function putOnPads(props: PrintProps, choice: string, dry: Float32Array, pad: number, fx: Project['fx']): string {
  const { project } = props;
  const mine = choice.startsWith('mine ') ? choice.slice(5) : null;
  const volume = mine ? project.sounds[mine].volume : PACK_VOLUME;
  const pair = printPair(dry, fx);
  const addOne = (kind: 'dry' | 'wet', onPad: number) => {
    const name = printName(project, kind, onPad, mine);
    props.onClip(name, pair[kind]);
    props.onAddSound(name, printRecipe(project, name, volume));
    return name;
  };
  props.onChange(`pads.${pad}`, mine ?? addOne('dry', pad));             // a recording is its own dry sound
  props.onChange(`pads.${pad + 1}`, addOne('wet', pad + 1));
  return `Pad ${pad + 1} is dry. Pad ${pad + 2} has your effects: ${effectWords(fx)}. Press Save to box to put them on your box.`;
}

/** Print a dry sound through the team's effects, and put the dry one and the printed one next to each other on two pads. */
export function PrintPanel(props: PrintProps) {
  const { project } = props;
  const clips = latestClips();
  const choices = printChoices(project, clips);
  const [picked, setPicked] = useState(choices[0].value);
  const [pad, setPad] = useState(FIRST_PAIR);
  const [note, setNote] = useState('');
  const [asking, setAsking] = useState(false);
  const now = useRef<PrintProps | null>(props);           // null once this panel is closed
  now.current = props;
  useEffect(() => () => { now.current = null; }, []);
  const choice = choices.some((c) => c.value === picked) ? picked : choices[0].value;

  function withDry(use: (dry: Float32Array) => void) {
    const dry = dryFor(choice, project, clips);
    if (dry?.length) use(dry);
    else setNote('That sound could not be read. Pick another one.');
  }

  /** The effects as the box has them now, or as this page has them when there is no box to ask. */
  async function withFx(use: (latest: PrintProps, fx: Project['fx']) => void) {
    setNote('');
    let fx: Project['fx'] | null = project.fx;
    if (props.onBoxProject) {
      setAsking(true);
      fx = await props.onBoxProject().then(fxFromBox, () => null);
      setAsking(false);
    }
    const latest = now.current;
    if (!latest) return;
    if (!fx) setNote('The box did not answer. Check the cable, then try again.');
    else if (effectsAreOff(fx)) setNote(OFF_NOTE);
    else use(latest, fx);
  }

  const hearWet = () => withFx((_, fx) => withDry((dry) => playSamples(printThrough(dry, fx))));
  const put = () => withFx((latest, fx) => {
    if (latest.busy) setNote('Wait for the box to finish saving, then try again.');
    else withDry((dry) => setNote(putOnPads(latest, choice, dry, pad, fx)));
  });

  return (
    <div class="card" style={{ display: 'grid', gap: '8px' }}>
      <h2>Print a sound through your effects</h2>
      <p class="hint">
        {props.onBoxProject
          ? 'Print uses the effects your box has right now, from its knobs, its pads and this page.'
          : `Print uses the settings on Controls, Effects: ${effectWords(project.fx)}. It does not use your knobs.`}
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
            {PAIRS.map((n) => <option key={n} value={String(n)}>{`${n + 1} and ${n + 2} (now ${[n, n + 1].map((i) => (project.pads[i] ?? 'empty').replace(/_/g, ' ')).join(', ')})`}</option>)}
          </select>
        </label>
      </div>
      <div class="row">
        <button class="btn" onClick={() => withDry(playSamples)}>Hear it dry</button>
        <button class="btn" disabled={asking || !!props.busy} onClick={() => void hearWet()}>Hear it through your effects</button>
        <button class="btn primary" disabled={asking || !!props.busy} onClick={() => void put()}>Put both on pads</button>
      </div>
      {note && <span class="hint" role="status">{note}</span>}
    </div>
  );
}
