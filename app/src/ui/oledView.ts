// What the box's screen shows, as plain data. The box builds a View in lib/box/view.py; oledRender.ts draws one.
import type { Project } from '../project/types';
import { STRIP_ON } from './pixfont.generated';

export type ChipKind = 'plain' | 'fill' | 'outline';
export type Transport = 'play' | 'playinv' | 'stop' | 'rec';

/**
 * What the 128 x 64 screen shows, as plain data. The box builds it in lib/box/view.py and the pretend box sends it as
 * {"screen": {"view": ...}}. Layout: docs/box-ux.md section B. renderFrame() in oledRender.ts turns it into pixels.
 */
export interface View {
  chip: [string, ChipKind];
  status: string;
  shift: boolean;
  hook: boolean;
  transport: Transport;
  big: string;
  bigStyle: 'plain' | 'inv' | 'bar';
  bar: number;                     // 0 to 1, only used when bigStyle is "bar"
  glitch: boolean;
  lines: string[];                 // 4 info lines
  map: string;                     // 16 tile codes, pad 1 first (bottom left)
  strip: number[];                 // 16 flag numbers, one per step
  sheet: boolean;                  // the SHIFT help sheet covers the middle of the screen
}

const TRANSPORTS = ['play', 'playinv', 'stop', 'rec'];
const CHIP_KINDS = ['plain', 'fill', 'outline'];
const BIG_STYLES = ['plain', 'inv', 'bar'];

/** The pad's sound name as the box writes it on the screen: capitals, spaces for underscores, a dash for no sound. */
export function displayName(name: string | null | undefined, room = 14): string {
  if (!name) return '-';
  return name.toUpperCase().replace(/_/g, ' ').slice(0, room);
}

/** The screen before the box has drawn anything, such as with no box connected: HOME, stopped, at the project's speed. */
export function idleScreen(project: Project): View {
  const pads = project.pads;
  const first = pads[0] ?? null;
  const pattern = project.beat.patterns[0] ?? {};
  const row = first ? pattern[first] ?? '' : '';
  const bootText = project.screen.boot_text.trim();
  const tempo = String(Math.round(project.beat.tempo)).padStart(3, ' ');
  return {
    chip: ['HOME', 'plain'],
    status: `P1  ${tempo}BPM`,
    shift: false,
    hook: false,
    transport: 'stop',
    big: (bootText || displayName(first, 10)).slice(0, 10),
    bigStyle: 'plain',
    bar: 0,
    glitch: false,
    lines: ['PADS PLAY', '', '', ''],
    map: Array.from({ length: 16 }, (_, n) => (!pads[n] ? 'D' : n === 0 ? 'M' : 'O')).join(''),
    strip: Array.from({ length: 16 }, (_, s) => (row[s] === 'x' ? STRIP_ON : 0)),
    sheet: false,
  };
}

/** A View from the live link, or null when it is missing or damaged. Older boxes send no view, and that is fine. */
export function asView(x: unknown): View | null {
  if (!x || typeof x !== 'object') return null;
  const v = x as Partial<View>;
  const ok =
    Array.isArray(v.chip) && typeof v.chip[0] === 'string' && CHIP_KINDS.includes(v.chip[1]) &&
    typeof v.status === 'string' && typeof v.big === 'string' &&
    typeof v.transport === 'string' && TRANSPORTS.includes(v.transport) &&
    typeof v.bigStyle === 'string' && BIG_STYLES.includes(v.bigStyle) &&
    typeof v.bar === 'number' &&
    Array.isArray(v.lines) && v.lines.length >= 4 && v.lines.every((l) => typeof l === 'string') &&
    typeof v.map === 'string' && v.map.length === 16 &&
    Array.isArray(v.strip) && v.strip.length === 16 && v.strip.every((f) => typeof f === 'number');
  return ok ? (x as View) : null;
}
