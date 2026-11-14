import type { Project } from '../project/types';

export const OLED_WIDTH = 128;
export const OLED_HEIGHT = 64;
const STEP_CELL = OLED_WIDTH / 16;
const STEP_BAR_TOP = OLED_HEIGHT - 7;
const STEP_BAR_HEIGHT = 6;

/** What the 128 x 64 screen shows, as the engine draws it (lib/box/display.py): two lines of text, 16 steps, maybe a logo. */
export interface OledScreen {
  top: string;
  big: string;
  steps: boolean[];
  logo: number[] | null;
}

/** The screen before the box has drawn anything, such as with no box connected. */
export function idleScreen(project: Project): OledScreen {
  return {
    top: `PAT 1  ${project.beat.tempo} BPM`,
    big: project.screen.boot_text.slice(0, 10),
    steps: Array(16).fill(false),
    logo: null,
  };
}

/** A lit step is a tall block. An unlit step is a thin line along the bottom, so the bar always shows 16 places. */
export function stepCells(steps: boolean[]) {
  return steps.map((on, s) => ({
    x: s * STEP_CELL + 1,
    y: on ? STEP_BAR_TOP : STEP_BAR_TOP + STEP_BAR_HEIGHT - 1,
    width: STEP_CELL - 2,
    height: on ? STEP_BAR_HEIGHT : 1,
  }));
}

/** The logo's lit pixels as one path. Each row of 32 bits has the left pixel in the top bit, like the box expects. */
export function logoPath(rows: number[]): string {
  let path = '';
  rows.forEach((row, y) => {
    let x = 0;
    while (x < 32) {
      if (!((row >>> (31 - x)) & 1)) { x++; continue; }
      const start = x;
      while (x < 32 && (row >>> (31 - x)) & 1) x++;
      path += `M${start} ${y}h${x - start}v1h${-(x - start)}z`;
    }
  });
  return path;
}

/** The OLED picture. Draw it inside a box of any size: it scales to fit. */
export function Oled(props: { screen: OledScreen; x: number; y: number; width: number; height: number }) {
  const { screen } = props;
  return (
    <svg x={props.x} y={props.y} width={props.width} height={props.height} viewBox={`0 0 ${OLED_WIDTH} ${OLED_HEIGHT}`} aria-hidden="true">
      <rect width={OLED_WIDTH} height={OLED_HEIGHT} class="oled-glass" />
      <g class="oled-ink">
        <text x="0" y="5" class="oled-small">{screen.top}</text>
        <text x="0" y="28" class="oled-big">{screen.big}</text>
        {stepCells(screen.steps).map((c, s) => <rect key={s} {...c} />)}
        {screen.logo && <path transform={`translate(${(OLED_WIDTH - 32) / 2} ${(OLED_HEIGHT - 32) / 2})`} d={logoPath(screen.logo)} />}
      </g>
    </svg>
  );
}
