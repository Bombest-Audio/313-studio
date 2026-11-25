import type { Project } from '../project/types';
import { ShowCode } from './ShowCode';

const LOFI_MAX = 0.6;        // past this only a few levels are left and quiet sounds go silent

export function Effects(props: { project: Project; onChange: (path: string, value: unknown) => void }) {
  const { echo } = props.project.fx;
  const slider = (
    label: string, path: string, value: number, min: number, max: number, step: number,
    fmt: (v: number) => string,
  ) => (
    <label class="slider">
      <span><span>{label}</span><b>{fmt(value)}</b></span>
      <input type="range" min={min} max={max} step={step} value={value}
        onInput={(e) => props.onChange(path, Number((e.target as HTMLInputElement).value))} />
    </label>
  );
  return (
    <>
      <h1>Effects</h1>
      <p class="hint">Effects change every sound the box makes itself. Recordings play dry.</p>
      <div class="card" style={{ display: 'grid', gap: '10px' }}>
        <h2>Echo</h2>
        <div class="grid2">
          {slider('Amount', 'fx.echo.mix', echo.mix, 0, 1, 0.01, (v) => `${Math.round(v * 100)}%`)}
          {slider('Time between echoes', 'fx.echo.time_ms', echo.time_ms, 20, 500, 10, (v) => `${v} ms`)}
          {slider('Repeats', 'fx.echo.feedback', echo.feedback, 0, 0.9, 0.05, (v) => `${Math.round(v * 100)}%`)}
        </div>
      </div>
      <div class="card" style={{ display: 'grid', gap: '10px' }}>
        <h2>Crunch and lo-fi</h2>
        <div class="grid2">
          {slider('Drive', 'fx.drive', props.project.fx.drive, 0, 1, 0.01, (v) => `${Math.round(v * 100)}%`)}
          {slider('Lo-fi', 'fx.crush', props.project.fx.crush, 0, LOFI_MAX, 0.01, (v) => `${Math.round(v * 100)}%`)}
        </div>
      </div>
      <ShowCode
        lines={[`"echo": ${JSON.stringify(echo)}`, `"drive": ${props.project.fx.drive}, "crush": ${props.project.fx.crush}`]}
      />
    </>
  );
}
