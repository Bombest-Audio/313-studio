// The 16 pads on the Chromebook's letter keys, laid out like the pads: Z X C V is the bottom row (pads 1 to 4), 1 2 3 4
// is the top row (pads 13 to 16). A trackpad can press one pad at a time; keys can play chords.
const ROWS = ['ZXCV', 'ASDF', 'QWER', '1234'];

/** The key for each pad, pad 1 first. The picture shows pad numbers, not these: the top row's keys are digits too. */
export const PAD_LETTERS: string[] = ROWS.flatMap((row) => [...row]);

/** The pad (0 to 15) for a key's place on the keyboard (KeyboardEvent.code), or null. Caps Lock and Shift do not matter. */
export function padForCode(code: string): number | null {
  const letter = /^(?:Key([A-Z])|Digit([0-9]))$/.exec(code);
  const pad = letter ? PAD_LETTERS.indexOf(letter[1] ?? letter[2]) : -1;
  return pad < 0 ? null : pad;
}

const FIELDS = 'input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"]';

/** True when a key press is typing. */
export function isTyping(target: unknown): boolean {
  const element = target as { closest?: (selector: string) => unknown; isContentEditable?: boolean } | null;
  return !!element && (element.isContentEditable === true || !!element.closest?.(FIELDS));
}

type Press = Pick<KeyboardEvent, 'code' | 'repeat' | 'ctrlKey' | 'altKey' | 'metaKey' | 'target'>;

/** Keys in, pad presses out. Every press gets its release, even if the page loses the keyboard in between. */
export class PadKeys {
  private down = new Map<string, number>();

  constructor(private press: (pad: number, on: boolean) => void) {}

  keyDown(key: Press) {
    const pad = padForCode(key.code);
    if (pad === null || key.repeat || key.ctrlKey || key.altKey || key.metaKey || isTyping(key.target) || this.down.has(key.code)) return;
    this.down.set(key.code, pad);
    this.press(pad, true);
  }

  /** A release counts whatever else is held or focused by then. */
  keyUp(key: Pick<Press, 'code'>) {
    const pad = this.down.get(key.code);
    if (pad === undefined) return;
    this.down.delete(key.code);
    this.press(pad, false);
  }

  releaseAll() {
    const pads = [...this.down.values()];
    this.down.clear();
    for (const pad of pads) this.press(pad, false);
  }
}
