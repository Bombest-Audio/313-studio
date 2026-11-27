import { useMemo, useRef, useState } from 'preact/hooks';
import { STEPS, type Project } from '../project/types';
import { clicked, grip, HOLD_MS, shownPattern, type Click, type Hold } from '../project/pattern';
import { starterFor } from '../project/starter';
import { STEPS_GOAL, teamSteps } from '../missions/missions';

export { countSteps, toggleStep } from '../project/pattern';

export function Beat(props: {
  project: Project;
  step: number;
  boxPattern: number | null;        // the pattern the box says it is on; null until it says
  onChange: (path: string, value: unknown) => void;
  onClickStep: (click: Click) => void;
  onTransport: (action: 'play' | 'stop') => void;
}) {
  const { beat } = props.project;
  // The page follows the box, but the pattern never changes under a hand (Hold in project/pattern.ts).
  const held = useRef<Hold | null>(null);
  const [, redraw] = useState(0);                            // a hold that ends may change the pattern on show
  const shown = shownPattern(beat, props.boxPattern, held.current, performance.now());
  const pattern = beat.patterns[shown] ?? {};
  const rows = props.project.pads.filter((s, i, all): s is string => !!s && all.indexOf(s) === i).slice(0, 8);
  const { personality } = props.project;
  const shipped = useMemo(() => starterFor({ personality }), [personality]);
  const onBox = props.boxPattern === null || props.boxPattern === shown;      // the playhead is in this pattern
  const count = useMemo(() => teamSteps(props.project, shipped), [beat.patterns, shipped]);
  const done = count >= STEPS_GOAL;

  const many = beat.patterns.length > 1;

  function hand(part: 'over' | 'keys', on: boolean) {
    held.current = grip(held.current, shown, part, on, performance.now());
    if (!on) redraw((n) => n + 1);
  }

  function toggle(sound: string, step: number) {
    held.current = clicked(held.current, shown, performance.now());
    setTimeout(() => redraw((n) => n + 1), HOLD_MS + 50);
    props.onClickStep({ pattern: shown, sound, step });
  }

  return (
    <>
      <div class="row">
        <h1>Beat</h1>
        <span class="spacer" />
        <span class={done ? 'pill' : 'pill todo'}>
          {done ? 'Mission 3 done: press PLAY on the box' : `Mission 3 · ${count} of ${STEPS_GOAL} steps in a pattern you changed`}
        </span>
      </div>
      <div class="row">
        <button class="btn primary" onClick={() => props.onTransport('play')}>Play on box</button>
        <button class="btn" onClick={() => props.onTransport('stop')}>Stop</button>
        <button class="btn" aria-label="Slower" onClick={() => props.onChange('beat.tempo', Math.max(60, beat.tempo - 5))}>
          -
        </button>
        <b>{beat.tempo} BPM</b>
        <button class="btn" aria-label="Faster" onClick={() => props.onChange('beat.tempo', Math.min(180, beat.tempo + 5))}>
          +
        </button>
        <label class="row">Swing
          <input type="range" min={0} max={0.6} step={0.05} value={beat.swing} style={{ width: '120px' }}
            onInput={(e) => props.onChange('beat.swing', Number((e.target as HTMLInputElement).value))} />
          <b>{Math.round(beat.swing * 100)}%</b>
        </label>
        <b role="status">{many ? `Pattern ${shown + 1} of ${beat.patterns.length}` : ''}</b>
        {!onBox && <span class="hint">The box is on pattern {props.boxPattern! + 1}.</span>}
      </div>
      <div
        class="steps" role="grid" aria-label={`Pattern ${shown + 1}`}
        onPointerEnter={() => hand('over', true)}
        onPointerLeave={() => hand('over', false)}
        onFocusIn={(e) => { if ((e.target as Element).matches(':focus-visible')) hand('keys', true); }}
        onFocusOut={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) hand('keys', false); }}
      >
        {rows.map((sound) => [
          <b key={sound}>{sound.replace(/_/g, ' ')}</b>,
          ...Array.from({ length: STEPS }, (_, i) => {
            const on = pattern[sound]?.[i] === 'x';
            const cls = ['step', Math.floor(i / 4) % 2 ? '' : 'alt', on ? 'on' : '', i === props.step && onBox ? 'head' : ''].join(' ');
            return (
              <button key={sound + i} class={cls} aria-pressed={on} aria-label={`${many ? `Pattern ${shown + 1}, ` : ''}${sound}, step ${i + 1}`}
                onClick={() => toggle(sound, i)} />
            );
          }),
        ])}
      </div>
      <p class="hint">
        On the box: hold LIVE and play pads to record; STEP shows this grid on the box screen; SHIFT + PLAY saves on the box.
      </p>
    </>
  );
}
