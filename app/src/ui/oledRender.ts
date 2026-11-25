// Draws a View into pixels: a port of firmware/CIRCUITPY/lib/box/softscreen.py render(), checked against it pixel for
// pixel (app/test/oled.test.ts). The font and the row flags come from the firmware (pixfont.generated.ts).
import type { Take, View } from './oledView';
import { BIG_COLS, F57, F57_ADVANCE, F57_H, F57_W, LABEL_COLS, ROW_HEAD, ROW_ON, TAKE_COLS } from './pixfont.generated';

export const OLED_WIDTH = 128;
export const OLED_HEIGHT = 64;

type Frame = Uint8Array[];

const BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]];
const GRID_X = 37, GRID_PITCH = 14, TILE = 12, ROW_Y = 58;

function px(fb: Frame, x: number, y: number, v = 1) {
  if (x >= 0 && x < OLED_WIDTH && y >= 0 && y < OLED_HEIGHT) fb[y][x] = v;
}

function xorRow(fb: Frame, x0: number, x1: number, y: number) {
  for (let x = x0; x < x1; x++) {
    if (x >= 0 && x < OLED_WIDTH && y >= 0 && y < OLED_HEIGHT) fb[y][x] ^= 1;
  }
}

function rect(fb: Frame, x: number, y: number, w: number, h: number, v = 1) {
  for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) px(fb, x + i, y + j, v);
}

function rectOutline(fb: Frame, x: number, y: number, w: number, h: number) {
  for (let i = 0; i < w; i++) { px(fb, x + i, y); px(fb, x + i, y + h - 1); }
  for (let j = 0; j < h; j++) { px(fb, x, y + j); px(fb, x + w - 1, y + j); }
}

/** The glyph for a character. Lower case maps to upper case. A character the font lacks is a blank. */
function glyph57(ch: string): readonly number[] {
  return F57[ch] ?? F57[ch.toUpperCase()] ?? F57[' '];
}

function glyph(fb: Frame, ch: string, x: number, y: number, scale = 1, v = 1) {
  const rows = glyph57(ch);
  for (let r = 0; r < F57_H; r++) {
    for (let c = 0; c < F57_W; c++) {
      if ((rows[r] >> (F57_W - 1 - c)) & 1) rect(fb, x + c * scale, y + r * scale, scale, scale, v);
    }
  }
}

/** The same glyphs at scale 2 or 3 in 6 x 7 tiles, top-left at (x, y). */
function text57b(fb: Frame, text: string, x: number, y: number, scale: number, v = 1) {
  Array.from(text).forEach((ch, i) => glyph(fb, ch, x + i * F57_ADVANCE * scale, y, scale, v));
}

function dither(fb: Frame, x: number, y: number, w: number, h: number, level: number) {
  for (let j = 0; j < h; j++) {
    for (let i = 0; i < w; i++) if (BAYER[(y + j) & 3][(x + i) & 3] < level) px(fb, x + i, y + j, 0);
  }
}

/** Top-left of pad n's tile: pad 1 (n = 0) is bottom left. */
export function padXY(n: number): [number, number] {
  return [GRID_X + GRID_PITCH * (n % 4), GRID_PITCH * (3 - Math.floor(n / 4))];
}

function padTile(fb: Frame, x: number, y: number, code: string, fade: number) {
  switch (code) {
    case 'D': rect(fb, x + 5, y + 5, 2, 2); break;
    case 'O': rectOutline(fb, x, y, TILE, TILE); break;
    case 'S': rect(fb, x, y, TILE, TILE); if (fade) dither(fb, x, y, TILE, TILE, fade * 4); break;
    case 'M': rectOutline(fb, x, y, TILE, TILE); rect(fb, x + 5, y + 5, 2, 2); break;
    case 'H': rect(fb, x, y, TILE, TILE); rect(fb, x + 4, y + 4, 4, 4, 0); break;
    case 'C': rectOutline(fb, x, y, TILE, TILE); rect(fb, x + 4, y + 4, 4, 4); break;
    case 'X': for (let i = 0; i < 5; i++) { px(fb, x + 3 + i, y + 3 + i); px(fb, x + 7 - i, y + 3 + i); } break;
    case 'P': rect(fb, x + 3, y + 6, 7, 1); rect(fb, x + 6, y + 3, 1, 7); break;
    default: break;
  }
}

function rowCell(fb: Frame, k: number, flags: number) {
  const x = 1 + 8 * k;
  if (flags & ROW_HEAD) rect(fb, x, ROW_Y, 6, 6);
  else if (flags & ROW_ON) rectOutline(fb, x, ROW_Y, 6, 6);
  else rect(fb, x, ROW_Y + 5, 6, 1);
}

function drawTake(fb: Frame, take: Take) {
  const inv = take.style === 'inv';
  const v = inv ? 0 : 1;
  const dx = take.glitch ? 2 : 0;
  const label = Array.from(take.label).slice(0, TAKE_COLS);
  const value = Array.from(take.value).slice(0, TAKE_COLS).join('');
  const n = Array.from(value).length;
  if (inv) rect(fb, 0, 4, OLED_WIDTH, 40);
  const lx = Math.floor((OLED_WIDTH - label.length * 6 + 1) / 2);
  label.forEach((ch, i) => glyph(fb, ch, lx + i * 6 + dx, 9, 1, v));
  if (take.bar !== null) {
    rectOutline(fb, 14, 24, 100, 12);
    rect(fb, 16, 26, Math.floor(96 * Math.min(1, Math.max(0, take.bar)) + 0.5), 8);
  }
  if (value) {
    const scale = n <= (take.arrow ? BIG_COLS - 1 : BIG_COLS) ? 3 : 2;
    const vx = Math.floor((OLED_WIDTH - n * 6 * scale + 1) / 2);
    text57b(fb, value, vx + dx, scale === 3 ? 20 : 24, scale, v);
  }
  if (take.arrow) text57b(fb, take.arrow, take.arrow === '<' ? 3 : 113, 24, 2, v);
  if (take.glitch) xorRow(fb, 0, OLED_WIDTH, 15);
}

/** The View as 64 rows of 128 pixels (1 = lit). Matches softscreen.render(view, fade) pixel for pixel.
 *  fade 0 to 3 ages the hits on a home grid within their step; the View never says how old a hit is. */
/** The team card the box shows after its boot animation, in rows 0 to 50: lib/box/display.py boot_card and
 *  bootanim.card_layout. Null when the team set no name and no logo. */
export function teamCard(bootText: string, logo: readonly number[] | null | undefined): Frame | null {
  const hasLogo = !!logo?.some((row) => row !== 0);
  if (!hasLogo && (bootText === '' || bootText === '313 READY')) return null;
  const fb = Array.from({ length: OLED_HEIGHT }, () => new Uint8Array(OLED_WIDTH));
  if (hasLogo) logo!.slice(0, 32).forEach((row, y) => { for (let x = 0; x < 32; x++) if ((row >>> (31 - x)) & 1) px(fb, 48 + x, y); });
  const text = Array.from(bootText).slice(0, 10);
  const [scale, y] = hasLogo ? [2, 34] : text.length <= 7 ? [3, 15] : [2, 18];
  text57b(fb, text.join(''), Math.floor((OLED_WIDTH - text.length * 6 * scale) / 2), y, scale);
  return fb;
}

export function renderFrame(view: View, fade = 0): Uint8Array[] {
  const fb: Frame = Array.from({ length: OLED_HEIGHT }, () => new Uint8Array(OLED_WIDTH));
  for (let k = 0; k < 16; k++) rowCell(fb, k, view.row[k] ?? 0);
  if (view.take) {
    drawTake(fb, view.take);
    return fb;
  }
  for (let n = 0; n < 16; n++) {
    const [x, y] = padXY(n);
    padTile(fb, x, y, view.grid[n], fade);
  }
  const text = Array.from(view.label[0]).slice(0, LABEL_COLS);
  if (text.length) {
    const inv = view.label[1] === 'inv';
    if (inv) rect(fb, 0, 0, 36, 9);
    text.forEach((ch, i) => glyph(fb, ch, i * 6, 1, 1, inv ? 0 : 1));
  }
  Array.from(view.note).slice(0, LABEL_COLS).forEach((ch, i) => glyph(fb, ch, i * 6, 11));
  if (view.marks.shift) { rect(fb, 122, 0, 6, 9); glyph(fb, 'S', 122, 1, 1, 0); }
  if (view.marks.hook) glyph(fb, '!', 122, 11);
  return fb;
}

/** Lit pixels as one SVG path: each run of lit pixels along a row is one rectangle. lit(x, y) says which are lit. */
export function pixelPath(width: number, height: number, lit: (x: number, y: number) => boolean): string {
  let path = '';
  for (let y = 0; y < height; y++) {
    let x = 0;
    while (x < width) {
      if (!lit(x, y)) { x++; continue; }
      const start = x;
      while (x < width && lit(x, y)) x++;
      path += `M${start} ${y}h${x - start}v1h${-(x - start)}z`;
    }
  }
  return path;
}

/** The lit pixels of a frame from renderFrame() as one SVG path. */
export function frameToPath(fb: Uint8Array[]): string {
  return pixelPath(fb[0]?.length ?? 0, fb.length, (x, y) => fb[y][x] !== 0);
}
