import { STEPS, type Project } from '../project/types';

export function toggleStep(row: string | undefined, step: number): string {
  const chars = (row ?? '.'.repeat(STEPS)).padEnd(STEPS, '.').split('');
  chars[step] = chars[step] === 'x' ? '.' : 'x';
  return chars.join('');
}

export function countSteps(pattern: Record<string, string>): number {
  return Object.values(pattern).reduce((n, row) => n + [...row].filter((c) => c === 'x').length, 0);
}

export function Beat(props: {
  project: Project;
  step: number;
  onChange: (path: string, value: unknown) => void;
  onTransport: (action: 'play' | 'stop') => void;
}) {
  const { beat } = props.project;
  const pattern = beat.patterns[beat.current] ?? {};
  const rows = props.project.pads.filter((s, i, all): s is string => !!s && all.indexOf(s) === i).slice(0, 8);
  const count = countSteps(pattern);

  return (
    <>
      <div class="row">
        <h1>Beat</h1>
        <span class="spacer" />
        <span class="pill" style={count >= 8 ? { background: 'var(--good-soft)', color: '#8fe0b0' } : { background: 'var(--amber-soft)', color: 'var(--amber)' }}>
          {count >= 8 ? 'Mission 3 done: press PLAY on the box' : `Mission 3 · ${count} of 8 steps`}
        </span>
      </div>
      <div class="row">
        <button class="btn primary" onClick={() => props.onTransport('play')}>Play on box</button>
        <button class="btn" onClick={() => props.onTransport('stop')}>Stop</button>
        <button class="btn" aria-label="Slower" onClick={() => props.onChange('beat.tempo', Math.max(60, beat.tempo - 5))}>-</button>
        <b>{beat.tempo} BPM</b>
        <button class="btn" aria-label="Faster" onClick={() => props.onChange('beat.tempo', Math.min(180, beat.tempo + 5))}>+</button>
        <label class="row">Swing
          <input type="range" min={0} max={0.6} step={0.05} value={beat.swing} style={{ width: '120px' }}
            onInput={(e) => props.onChange('beat.swing', Number((e.target as HTMLInputElement).value))} />
          <b>{Math.round(beat.swing * 100)}%</b>
        </label>
      </div>
      <div class="steps" role="grid" aria-label={`Pattern ${beat.current + 1}`}>
        {rows.map((sound) => [
          <b key={sound}>{sound.replace(/_/g, ' ')}</b>,
          ...Array.from({ length: STEPS }, (_, i) => {
            const on = pattern[sound]?.[i] === 'x';
            const cls = ['step', Math.floor(i / 4) % 2 ? '' : 'alt', on ? 'on' : '', i === props.step ? 'head' : ''].join(' ');
            return (
              <button key={sound + i} class={cls} aria-pressed={on} aria-label={`${sound}, step ${i + 1}`}
                onClick={() => props.onChange(`beat.patterns.${beat.current}.${sound}`, toggleStep(pattern[sound], i))} />
            );
          }),
        ])}
      </div>
      <p class="hint">On the box: hold LIVE and play pads to record; STEP shows this grid on the box screen; SHIFT + PLAY saves on the box.</p>
    </>
  );
}
