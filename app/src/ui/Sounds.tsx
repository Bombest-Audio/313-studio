import { useState } from 'preact/hooks';
import type { Project, SoundRecipe, Wave } from '../project/types';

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
  { key: 'tone_hz', label: 'Tone (brightness, 0 = off)', min: 0, max: 9000, step: 100, fmt: (v) => (v ? `${(v / 1000).toFixed(1)} kHz` : 'off') },
  { key: 'volume', label: 'Volume', min: 0, max: 1, step: 0.01, fmt: (v) => `${Math.round(v * 100)}%` },
  { key: 'fx', label: 'Effect send', min: 0, max: 1, step: 0.01, fmt: (v) => `${Math.round(v * 100)}%` },
];

export function Sounds(props: {
  project: Project;
  connected: boolean;
  onChange: (path: string, value: unknown) => void;
  onPlay: (name: string, where?: 'box' | 'here') => void;
}) {
  const names = Object.keys(props.project.sounds);
  const [sel, setSel] = useState(names[0]);
  const [showCode, setShowCode] = useState(true);
  const s = props.project.sounds[sel];
  if (!s) return null;
  const set = (key: string, v: unknown) => props.onChange(`sounds.${sel}.${key}`, v);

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
      <label class="row"><input type="checkbox" checked={showCode} onChange={() => setShowCode(!showCode)} /> Show the code</label>
      {showCode && (
        <>
          <pre class="code">{`"${sel}": ${JSON.stringify(s, null, 2)}`}</pre>
          <pre class="code">{`box.sounds["${sel}"].decay = ${((s.decay_ms ?? 0) / 1000).toFixed(2)}`}</pre>
        </>
      )}
      <p class="hint">TODO: record a sound (Chromebook mic, box mic), Describe a sound to Gemini, assign to pad.</p>
    </>
  );
}
