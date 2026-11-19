// What the box's screen shows, as plain data. The box builds a View in lib/box/view.py; oledRender.ts draws one.
import type { Project } from '../project/types';
import { GRID_CODES, ROW_ON } from './pixfont.generated';

export type Style = 'plain' | 'inv';

/** A takeover: one message over the whole screen above the step row (a knob turn, an error, SAVED, team text). */
export interface Take {
  label: string;
  value: string;
  arrow: '' | '<' | '>';
  style: Style;
  bar: number | null;              // 0 to 1 while SHIFT + PLAY is held to save
  glitch: boolean;
}

/**
 * What the 128 x 64 screen shows, as plain data. The box builds it in lib/box/view.py and the pretend box sends it as
 * {"screen": {"view": ...}}. Layout: docs/box-ux.md section B. renderFrame() in oledRender.ts turns it into pixels.
 */
export interface View {
  label: [string, Style];          // the left strip: the mode, "" on the home screen
  note: string;                    // a reply under the label, up to 6 characters
  marks: { shift: boolean; hook: boolean };
  grid: string;                    // 16 pad tile codes, pad 1 first (bottom left)
  row: number[];                   // 16 step flags: ROW_ON, ROW_HEAD
  take: Take | null;
}

const STYLES = ['plain', 'inv'];
const ARROWS = ['', '<', '>'];

/** The pad's sound name as the box writes it on the screen: capitals, spaces for underscores, a dash for no sound. */
export function displayName(name: string | null | undefined, room = 14): string {
  if (!name) return '-';
  return name.toUpperCase().replace(/_/g, ' ').slice(0, room);
}

/** The screen before the box has drawn anything, such as with no box connected: the home grid, stopped. */
export function idleScreen(project: Project): View {
  const pads = project.pads;
  const pattern = project.beat.patterns[0] ?? {};
  const rows = Object.values(pattern);
  return {
    label: ['', 'plain'],
    note: '',
    marks: { shift: false, hook: false },
    grid: Array.from({ length: 16 }, (_, n) => (!pads[n] ? 'B' : n === 0 ? 'M' : 'D')).join(''),
    row: Array.from({ length: 16 }, (_, s) => (rows.some((r) => r[s] === 'x') ? ROW_ON : 0)),
    take: null,
  };
}

function asTake(x: unknown): Take | null | undefined {
  if (x === null) return null;
  if (!x || typeof x !== 'object') return undefined;
  const t = x as Partial<Take>;
  const ok =
    typeof t.label === 'string' && typeof t.value === 'string' && ARROWS.includes(t.arrow as string) &&
    STYLES.includes(t.style as string) && (t.bar === null || typeof t.bar === 'number') && typeof t.glitch === 'boolean';
  return ok ? (x as Take) : undefined;
}

/** A View from the live link, or null when it is missing or damaged. An older box sends another shape: null too. */
export function asView(x: unknown): View | null {
  if (!x || typeof x !== 'object') return null;
  const v = x as Partial<View>;
  const ok =
    Array.isArray(v.label) && typeof v.label[0] === 'string' && STYLES.includes(v.label[1]) &&
    typeof v.note === 'string' &&
    !!v.marks && typeof v.marks.shift === 'boolean' && typeof v.marks.hook === 'boolean' &&
    typeof v.grid === 'string' && v.grid.length === 16 && Array.from(v.grid).every((c) => GRID_CODES.includes(c)) &&
    Array.isArray(v.row) && v.row.length === 16 && v.row.every((f) => typeof f === 'number') &&
    asTake(v.take) !== undefined;
  return ok ? (x as View) : null;
}
