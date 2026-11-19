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
  screen: View | null;       // what the OLED shows, or null: no box, a real box (it never sends one) or a damaged or older-shape view
  splash: Uint8Array | null;       // the boot animation frame to show on the screen, while it plays
}

export const IDLE_LIVE: Live = {
  lit: [], knobs: [0, 0, 0], tilt: [0, 0], prox: 0, light: 0, last: '', step: -1, keys: [], screen: null, splash: null,
};

/** A pad goes down or up. sound: the name of the sound on it, or null for an empty pad. */
export function withPad(live: Live, pad: number, on: boolean, sound: string | null | undefined): Live {
  return {
    ...live,
    lit: on ? [...live.lit, pad] : live.lit.filter((n) => n !== pad),
    last: on ? `Pad ${pad + 1} · ${sound ?? 'empty'}` : live.last,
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
