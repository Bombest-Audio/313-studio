// What the picture of the box shows right now, and how a press changes it. Plain data and pure functions.
import type { View } from './oledView';

export interface Live {
  lit: number[];
  knobs: [number, number, number];
  tilt: [number, number];
  prox: number;
  light: number;
  last: string;
  step: number;
  keys: string[];
  screen: View | null;       // what the OLED shows, or null: no box, no screen sent yet, or a damaged or older-shape view
  splash: Uint8Array | null;       // the boot animation frame to show on the screen, while it plays
  flash: PadFlash | null;          // the last pad pressed, named beside the pad grid for a second
}

/** The name shown beside the pad grid after a press. id grows on every press, so the same name flashes again. */
export interface PadFlash { id: number; pad: number; name: string; at: number }   // at: performance.now() of the press

/** How long the name stays, in ms: the same second as the note line on the box's screen (docs/box-ux.md B6). */
export const FLASH_MS = 1000;

/** The flash to show now, or null once its second is over (so opening a page later does not show an old press). */
export function freshFlash(flash: PadFlash | null, now = performance.now()): PadFlash | null {
  return flash && now - flash.at < FLASH_MS ? flash : null;
}

/** A sound name as people read it: snare, hat closed, conga high. */
export function soundWords(sound: string | null | undefined): string {
  return sound ? sound.replace(/_/g, ' ') : 'empty';
}

export const IDLE_LIVE: Live = {
  lit: [], knobs: [0, 0, 0], tilt: [0, 0], prox: 0, light: 0, last: '', step: -1, keys: [], screen: null, splash: null, flash: null,
};

/** A pad goes down or up. sound: the name of the sound on it, or null for an empty pad. */
export function withPad(live: Live, pad: number, on: boolean, sound: string | null | undefined, now = performance.now()): Live {
  return {
    ...live,
    lit: on ? [...live.lit, pad] : live.lit.filter((n) => n !== pad),
    last: on ? `Pad ${pad + 1} · ${sound ?? 'empty'}` : live.last,
    flash: on ? { id: (live.flash?.id ?? 0) + 1, pad, name: soundWords(sound), at: now } : live.flash,
  };
}

/** A key goes down or up. */
export function withKey(live: Live, name: string, on: boolean): Live {
  return {
    ...live,
    keys: on ? [...live.keys, name] : live.keys.filter((key) => key !== name),
    last: on ? `${name} key` : live.last,
  };
}

/** A knob is turned to v (0 to 1). */
export function withKnob(live: Live, knob: number, v: number): Live {
  return { ...live, knobs: live.knobs.map((old, i) => (i === knob ? v : old)) as Live['knobs'] };
}
