// Where every part sits on the 313 Box P5 board, in millimetres. The origin is the top-left corner of the board and
// Y grows downward. Numbers come from the board's placement file (313box_p5_jlc_cpl_v5.csv) and its top render.
// Pad numbers count from the bottom-left (see docs/box-ux.md): pad 1 is the bottom-left pad, pad 4 the bottom-right,
// pad 16 the top-right. In code pad 1 is n = 0. lib/box/padmap.py turns the matrix's own order into this one.

export const BOARD = { width: 130, height: 108 };

// The gamepad shape: a flat top with rounded corners, a notch at the bottom for the palms, and two rounded legs.
export const OUTLINE =
  'M9,0 H121 Q130,0 130,9 V91 C130,101 123,107.7 113,107.7 C100,107.7 90.6,98 90.6,85.8 ' +
  'H39.4 C39.4,98 30,107.7 17,107.7 C7,107.7 0,101 0,91 V9 Q0,0 9,0 Z';

// The 3D-printed face plate reaches this far past the PCB edge. The pictures of the box cover board + margin.
export const FACE_MARGIN = 1.8;
export const PICTURE = {
  x: -5, y: -5, width: BOARD.width + 10, height: 115,
};

export interface Spot { x: number; y: number }
export interface KeySpot extends Spot { name: string }

const PAD_ROWS = 4;
const PAD_COLUMNS = 4;
const PAD_ORIGIN: Spot = { x: 50, y: 55 };
const PAD_STEP = { x: 10, y: 8 };

export const PADS: Spot[] = Array.from({ length: PAD_ROWS * PAD_COLUMNS }, (_, n) => ({
  x: PAD_ORIGIN.x + (n % PAD_COLUMNS) * PAD_STEP.x,
  y: PAD_ORIGIN.y + (PAD_ROWS - 1 - Math.floor(n / PAD_COLUMNS)) * PAD_STEP.y,
}));

/** Pad numbers in the order a grid draws them, left to right and top to bottom: 12..15 on top, 0..3 at the bottom. */
export function padGridOrder(): number[] {
  const order: number[] = [];
  for (let row = PAD_ROWS - 1; row >= 0; row--) {
    for (let col = 0; col < PAD_COLUMNS; col++) order.push(row * PAD_COLUMNS + col);
  }
  return order;
}

/** The six round keys on the face. The names match the key names the box sends over the live link. */
export const FACE_KEYS: KeySpot[] = [
  { name: 'SOUND', x: 34, y: 40 },
  { name: 'PATTERN', x: 34, y: 52 },
  { name: 'TEMPO', x: 34, y: 64 },
  { name: 'STEP', x: 96, y: 40 },
  { name: 'MUTE', x: 96, y: 52 },
  { name: 'PLAY', x: 96, y: 64 },
];

/** The two small keys on the top edge, pressed with the index fingers. */
export const SHOULDER_KEYS: KeySpot[] = [
  { name: 'SHIFT', x: 21, y: 3.4 },
  { name: 'LIVE', x: 109.2, y: 3.4 },
];

/** The three knobs, in the order the box reports them. */
export const KNOBS: KeySpot[] = [
  { name: 'TONE', x: 16, y: 15.7 },
  { name: 'DECAY', x: 33, y: 15.7 },
  { name: 'FX', x: 97, y: 15.7 },
];

// The OLED module plugs into the socket at the top middle and lies flat over the Pico. Its glass shows 128 x 64 pixels.
export const OLED_MODULE = { x: 45.4, y: 1.8, width: 39, height: 37.2 };
export const OLED_SCREEN = { x: 50.4, y: 11, width: 29.2, height: 14.6 };

/** Where a pressed pad's sound name shows: just right of the pad grid, under the PLAY key, in the board's empty space. */
export const FLASH_SPOT: Spot = { x: 87, y: 76 };

export const SENSE_WINDOW = { x: 109, y: 10, width: 12, height: 7 };
export const POWER_LED: Spot = { x: 115, y: 26 };
export const MIC: Spot = { x: 119, y: 39 };

// How big each picture of a part is, in board millimetres, so it can sit centred on the part.
export const PAD_SIZE = { width: 12, height: 12 };
export const FACE_KEY_SIZE = { width: 10, height: 10 };
export const SHOULDER_SIZE = { width: 12, height: 8 };
export const KNOB_SIZE = { width: 18, height: 18 };

const DRAG_PIXELS_FULL_TURN = 160;
const KNOB_KEY_STEP = 0.05;
const clamp01 = (v: number) => Math.min(1, Math.max(0, v));

/** A knob dragged up (negative pixels) turns up. A drag of 160 pixels is the whole turn. */
export function dragKnob(start: number, pixelsDown: number): number {
  return clamp01(start - pixelsDown / DRAG_PIXELS_FULL_TURN);
}

/** Arrow keys turn a focused knob a little: direction is 1 for up, -1 for down. */
export function stepKnob(value: number, direction: 1 | -1): number {
  return clamp01(Math.round((value + direction * KNOB_KEY_STEP) * 100) / 100);
}
