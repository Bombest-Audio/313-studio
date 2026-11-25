// The boot animation on the app's picture of the box. The frames come from firmware/CIRCUITPY/splash.bin, the same
// file the box plays (made by firmware/tools/make_splash.py), so the picture and the real screen cannot drift apart.
// Layout of the file: see that script. Timing: lib/box/bootanim.py.

import { pixelPath, teamCard } from './oledRender';

export const SPLASH_WIDTH = 128;
export const SPLASH_HEIGHT = 64;
export const SPLASH_TOTAL_MS = 2000;       // the animation, then a short hold on the last frame
const HEADER_BYTES = 8;
const FRAME_BYTES = (SPLASH_WIDTH / 8) * SPLASH_HEIGHT;

export interface Splash {
  count: number;
  msPerFrame: number;
  frames: Uint8Array[];
}

/** The frames in a splash.bin, or null if the bytes are not one. */
export function parseSplash(bytes: Uint8Array): Splash | null {
  if (bytes.length < HEADER_BYTES || String.fromCharCode(...bytes.subarray(0, 4)) !== '313S') return null;
  const count = bytes[4] | (bytes[5] << 8);
  const msPerFrame = bytes[6] | (bytes[7] << 8);
  if (count < 1 || msPerFrame < 1 || bytes.length < HEADER_BYTES + count * FRAME_BYTES) return null;
  const frames: Uint8Array[] = [];
  for (let i = 0; i < count; i++) {
    const start = HEADER_BYTES + i * FRAME_BYTES;
    frames.push(bytes.subarray(start, start + FRAME_BYTES));
  }
  return { count, msPerFrame, frames };
}

/** Which frame belongs to `ms` after the boot started. Past the last frame it keeps the last one. */
export function splashFrameAt(splash: Splash, ms: number): number {
  if (ms <= 0) return 0;
  return Math.min(splash.count - 1, Math.floor(ms / splash.msPerFrame));
}

export const CARD_TOTAL_MS = 3800;         // with a team card, the box shows it until here (bootanim.py)
const CARD_ROWS = 51;                      // the card's part of the screen; the rule and tagline under it stay

/** The last frame of the animation with the team's card in place of 313, or null when there is no card. */
export function cardFrame(splash: Splash, bootText: string, logo: readonly number[] | null | undefined): Uint8Array | null {
  const card = teamCard(bootText, logo);
  if (!card) return null;
  const frame = splash.frames[splash.count - 1].slice();
  for (let y = 0; y < CARD_ROWS; y++) {
    for (let b = 0; b < SPLASH_WIDTH / 8; b++) {
      let byte = 0;
      for (let i = 0; i < 8; i++) byte = (byte << 1) | card[y][b * 8 + i];
      frame[y * (SPLASH_WIDTH / 8) + b] = byte;
    }
  }
  return frame;
}

/** The lit pixels of one frame as a single path, one rectangle per run along a row. The leftmost pixel is the top bit. */
export function framePath(frame: Uint8Array): string {
  return pixelPath(SPLASH_WIDTH, SPLASH_HEIGHT, (x, y) => lit(frame, x, y));
}

function lit(frame: Uint8Array, x: number, y: number): boolean {
  return ((frame[y * (SPLASH_WIDTH / 8) + (x >> 3)] >> (7 - (x & 7))) & 1) === 1;
}
