// Suggestions while typing in my_box.py. Names come from the same list the friendly errors use (friendly.ts).
import { KNOWN } from './friendly';

/** The box object each name on `box.` leads to. */
const OBJECT_OF: Record<string, string> = {
  beat: 'Beat', sounds: 'Sounds', screen: 'Screen', motion: 'Motion', hand: 'Hand', knobs: 'Knobs', effects: 'Effects', pads: 'Pads', midi: 'Midi',
  addons: 'Addons',
};

/** The driver each box.addons["name"] leads to (firmware/CIRCUITPY/lib/box/addonread.py). */
const ADDON_OF: Record<string, string> = {
  touch: 'Touch', distance: 'Distance', weather: 'Weather', gamepad: 'Gamepad', heart: 'Heart', nfc: 'Nfc',
};

export interface Suggestion {
  typed: string;       // the part of the word already written, so the editor knows what to replace
  names: string[];
}

/** Given the text before the cursor on one line, say what could come next. Null when nothing applies. */
export function suggest(before: string): Suggestion | null {
  const sound = before.match(/box\.sounds\[[^\]]*\]\.(\w*)$/);
  if (sound) return pick(KNOWN.Sound, sound[1]);
  const addon = before.match(/box\.addons\[["'](\w+)["']\]\.(\w*)$/);
  if (addon) {
    return fromObject(ADDON_OF, addon[1], addon[2]);
  }
  const member = before.match(/box\.(\w+)\.(\w*)$/);
  if (member) {
    return fromObject(OBJECT_OF, member[1], member[2]);
  }
  const top = before.match(/box\.(\w*)$/);
  return top ? pick(KNOWN.module, top[1]) : null;
}

function fromObject(objects: Record<string, string>, name: string, typed: string): Suggestion | null {
  return Object.hasOwn(objects, name) ? pick(KNOWN[objects[name]], typed) : null;
}

function pick(names: string[], typed: string): Suggestion {
  return { typed, names: names.filter((n) => n.startsWith(typed)) };
}
