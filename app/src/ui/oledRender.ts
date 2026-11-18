// Draws a View into pixels: a port of firmware/CIRCUITPY/lib/box/softscreen.py render(), checked against it pixel for
// pixel (app/test/oled.test.ts). The font and the screen's fixed parts come from the firmware (pixfont.generated.ts).
import type { ChipKind, View } from './oledView';
import {
  BAND_Y, F57, F57_ADVANCE, F57_H, F57_W, PLAY, REC, SHEET, SHEET_Y, STOP, STRIP_DIM, STRIP_FLASH, STRIP_HEAD, STRIP_ON,
} from './pixfont.generated';

export const OLED_WIDTH = 128;
export const OLED_HEIGHT = 64;

type Frame = Uint8Array[];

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

/** F57 text in 6 x 8 tiles with the tile's top-left at (x, y). Inverted: a white tile with dark letters. */
function text57(fb: Frame, text: string, x: number, y: number, inverted = false) {
  const chars = Array.from(text);
  if (inverted) rect(fb, x, y, chars.length * F57_ADVANCE, 8, 1);
  chars.forEach((ch, i) => glyph(fb, ch, x + i * F57_ADVANCE, y + 1, 1, inverted ? 0 : 1));
}

/** The same glyphs at scale 2 or 3 in 6 x 7 tiles (the big line), top-left at (x, y). */
function text57b(fb: Frame, text: string, x: number, y: number, scale = 2, v = 1) {
  Array.from(text).forEach((ch, i) => glyph(fb, ch, x + i * F57_ADVANCE * scale, y, scale, v));
}

/** One map tile: art is 7 x 7 inside the 8 x 8 cell. */
function mapTile(fb: Frame, x: number, y: number, code: string) {
  if (code === 'D') {
    rect(fb, x + 2, y + 2, 3, 3);
  } else if (code === 'O') {
    rectOutline(fb, x, y, 7, 7);
  } else if (code === 'S') {
    rect(fb, x, y, 7, 7);
  } else if (code === 'M') {
    rectOutline(fb, x, y, 7, 7);
    rect(fb, x + 2, y + 2, 3, 3);
  } else if (code === 'H') {
    rect(fb, x, y, 7, 7);
    rect(fb, x + 2, y + 2, 3, 3, 0);
  } else if (code === 'X') {
    rectOutline(fb, x, y, 7, 7);
    for (let i = 1; i < 6; i++) { px(fb, x + i, y + i); px(fb, x + i, y + 6 - i); }
  } else if (code === 'P') {
    rectOutline(fb, x, y, 7, 7);
    for (let k = 1; k < 6; k++) { px(fb, x + 3, y + k); px(fb, x + k, y + 3); }
  }
}

function stripTile(fb: Frame, x: number, y: number, flags: number, beat: boolean) {
  if (flags & STRIP_FLASH) {
    rect(fb, x + 1, y, 6, 8);
    return;
  }
  if (flags & STRIP_ON) {
    for (let j = 3; j < 8; j++) {
      for (let i = 0; i < 6; i++) {
        if (!(flags & STRIP_DIM) || (i + j) % 2 === 0) px(fb, x + 1 + i, y + j);
      }
    }
  } else {
    rect(fb, x + 1, y + 7, 6, 1);
    if (beat) rect(fb, x + 1, y + 6, 6, 1);
  }
  if (flags & STRIP_HEAD) rect(fb, x + 1, y, 6, 2);
}

function drawChip(fb: Frame, text: string, kind: ChipKind) {
  const t = Array.from(text).slice(0, 7);
  if (kind === 'fill') {
    rect(fb, 0, 0, 46, 9);
    t.forEach((ch, i) => glyph(fb, ch, 2 + i * 6, 1, 1, 0));
  } else if (kind === 'outline') {
    rectOutline(fb, 0, 0, 46, 9);
    text57(fb, t.join(''), 2, 0);
  } else {
    text57(fb, t.join(''), 2, 0);
  }
}

/** Python's round(): halves go to the even number, which is what the box's reference picture does. */
function roundHalfEven(n: number): number {
  const f = Math.floor(n);
  const d = n - f;
  if (d < 0.5) return f;
  if (d > 0.5) return f + 1;
  return f % 2 === 0 ? f : f + 1;
}

/** The View as 64 rows of 128 pixels (1 = lit). Matches softscreen.render(view) pixel for pixel. */
export function renderFrame(view: View): Uint8Array[] {
  const fb: Frame = Array.from({ length: OLED_HEIGHT }, () => new Uint8Array(OLED_WIDTH));
  drawChip(fb, view.chip[0], view.chip[1]);
  text57(fb, view.status, 48, 0);
  if (view.shift) text57(fb, 'S', 108, 0, true);
  if (view.hook) text57(fb, '!', 114, 0);
  const icon = view.transport === 'rec' ? REC : view.transport === 'stop' ? STOP : PLAY;
  text57(fb, icon, 122, 0, view.transport === 'playinv');

  const big = Array.from(view.big).slice(0, 10).join('');
  if (view.bigStyle === 'bar') {
    rectOutline(fb, 4, 9, 120, 14);
    text57b(fb, big, Math.floor((OLED_WIDTH - Array.from(big).length * 12) / 2), 9);
    const to = 5 + roundHalfEven(118 * view.bar);
    for (let y = 10; y < 22; y++) xorRow(fb, 5, to, y);
  } else if (view.bigStyle === 'inv') {
    rect(fb, 4, 9, 120, 14);
    text57b(fb, big, 4, 9, 2, 0);
  } else {
    text57b(fb, big, 4 + (view.glitch ? 2 : 0), 9);
  }
  if (view.glitch) xorRow(fb, 4, 124, 15);

  rect(fb, 0, 23, OLED_WIDTH, 1);
  for (let n = 0; n < 16; n++) mapTile(fb, 2 + 8 * (n % 4), 24 + 8 * (3 - Math.floor(n / 4)), view.map[n]);
  for (let i = 0; i < 4; i++) text57(fb, view.lines[i] ?? '', 40, 24 + 8 * i);
  for (let s = 0; s < 16; s++) stripTile(fb, 8 * s, 56, view.strip[s] ?? 0, s % 4 === 0);

  if (view.sheet) {
    for (let b = 0; b < 3; b++) rect(fb, 0, BAND_Y[b][0], OLED_WIDTH, BAND_Y[b][1] - BAND_Y[b][0], 0);
    for (let i = 0; i < 5; i++) text57(fb, SHEET[i], 1, SHEET_Y[i]);
  }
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
