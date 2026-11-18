import type { Project } from '../project/types';
import { blankLogo, isBlank, isLit, LOGO_SIZE, togglePixel } from '../project/logo';
import { ShowCode } from './ShowCode';

const VIEWS = [['grid', 'Pad grid'], ['sound', 'Sound name'], ['bpm', 'Tempo'], ['message', 'Message']] as const;
const CELLS = Array.from({ length: LOGO_SIZE }, (_, i) => i);

export function Screen(props: { project: Project; onChange: (path: string, value: unknown) => void }) {
  const { screen } = props.project;
  const logo = screen.logo ?? blankLogo();

  return (
    <>
      <h1>Screen</h1>
      <label class="slider" style={{ maxWidth: '320px' }}>
        <span><span>Boot text (10 letters)</span><b>{screen.boot_text.length}/10</b></span>
        <input type="text" maxLength={10} value={screen.boot_text}
          onInput={(e) => props.onChange('screen.boot_text', (e.target as HTMLInputElement).value.toUpperCase())} />
      </label>
      <div class="seg" role="group" aria-label="Play view">
        {VIEWS.map(([id, label]) => (
          <button key={id} aria-pressed={screen.play_view === id} onClick={() => props.onChange('screen.play_view', id)}>
            {label}
          </button>
        ))}
      </div>
      <div class="row" style={{ alignItems: 'flex-start', gap: '24px' }}>
        <div>
          <h2>Pixel logo</h2>
          <p class="hint">Click squares to draw. It shows when the box starts.</p>
          <div class="logo" role="group" aria-label="Pixel logo, 32 by 32">
            {CELLS.map((y) => CELLS.map((x) => (
              <button
                key={`${x},${y}`} class={'px' + (isLit(logo, x, y) ? ' on' : '')} aria-pressed={isLit(logo, x, y)}
                aria-label={`Column ${x + 1}, row ${y + 1}`}
                onClick={() => props.onChange('screen.logo', togglePixel(logo, x, y))}
              />
            )))}
          </div>
          <button class="btn" disabled={isBlank(screen.logo)} onClick={() => props.onChange('screen.logo', null)}>
            Clear logo
          </button>
        </div>
      </div>
      <ShowCode lines={[`box.screen.text("${screen.boot_text}")`, 'box.screen.number(120, "BPM")', 'box.screen.clear()']} />
    </>
  );
}
