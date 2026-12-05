// Live-link framing, app side. Mirror of firmware/CIRCUITPY/lib/box/link.py; spec in docs/live-link.md.
// The box prints "@313 {json}" lines among ordinary console output. We split the two.
import type { Sensor } from '../project/sensors';
import type { SoundRecipe } from '../project/types';

export const TAG = '@313 ';

export type BoxMessage =
  | { hello: { engine: string; format: number; project: string; sounds: string[]; hooks: string[]; usb_power: boolean; addons: string[]; sensors?: unknown; serial?: unknown } }
  | { ev: 'pad'; n: number; on: boolean }
  | { ev: 'key'; name: string; on: boolean }
  | { ev: 'knob'; k: 'tone' | 'decay' | 'fx'; v: number; t?: string; mapped?: boolean }   // t: the job it did (knob 3 alone: volume)
  | { ev: 'swipe'; dir: 'up' | 'down' | 'left' | 'right' }
  | { ev: 'shake' }
  | { ev: 'tap' }
  | { s: { tilt: [number, number]; prox: number; light: number; knobs: [number, number, number] } }
  | { step: number; pattern: number }
  | { screen: { view?: unknown; splash?: number | null } }
  | { beat: string }
  | { err: { hook: string; line: number | null; text: string } }
  | { log: string }
  | { ack: string; ok: boolean; error: string | null }
  | { project: unknown }
  | { saved: boolean }
  | { recorded: string | null; ok: boolean; error: string | null }
  | { heard: Heard }
  | { let_go: { sound?: string; pad?: number; at?: number } };

/** Only from the pretend box in the page (firmware/sim/web.py): a sound it just played, for the page to play. `at` is the
 *  page's clock in ms. */
export interface Heard {
  sound: string;
  recipe: SoundRecipe;
  beat: boolean;
  at: number;
  volume: number | null;
  echo: { mix?: number | null; time_ms?: number | null; feedback?: number | null };
  /** Drive and lo-fi, 0..1. Missing from an engine before 0.2.0: both off. */
  dirt?: { drive?: number | null; crush?: number | null };
  /** The pad that holds a "hold" sound down: it rings until a let_go names this pad. Missing: it holds for decay_ms at
   *  most (code can never leave a drone). */
  pad?: number;
  /** The beat's step (a 16th) in ms, for a wobble in time. Missing from an older engine: 120 BPM. */
  step_ms?: number;
  /** A note code gave (play("E3")): notes like it ring together, up to 4. */
  pitched?: boolean;
}

/** The serial number burned into the box, like 313-007, or null when it has none or is an older box. */
export function helloSerial(hello: { serial?: unknown }): string | null {
  return typeof hello.serial === 'string' && /^313-\d{3}$/.test(hello.serial) ? hello.serial : null;
}

/** The built-in sensors a hello names, or null when it does not say (a box from before the field): null is "not known".
 *  Spec: docs/live-link.md, "Built-in sensors". */
export function helloSensors(hello: { sensors?: unknown }): Sensor[] | null {
  if (!Array.isArray(hello.sensors)) return null;
  const known = hello.sensors.filter((s): s is Sensor => s === 'motion' || s === 'hand');
  return known.length || !hello.sensors.length ? known : null;
}

/** What a hand does to the pretend box: press or release a pad or key, or turn a knob. Only the pretend box takes these. */
export type Hand =
  | { pad: number; on: boolean }
  | { key: string; on: boolean }
  | { knob: number; v: number };

export type AppCommand =
  | { cmd: 'hello' }
  | { cmd: 'watch'; on: boolean }
  | { cmd: 'play'; sound: string }
  | { cmd: 'beat'; action: 'play' | 'stop' }
  | { cmd: 'pad'; n: number; sound: string | null }
  | { cmd: 'dump' }
  | { cmd: 'save' }
  | { cmd: 'record'; name: string }
  | { set: string; v: unknown }
  | { hand: Hand };

export function encode(msg: AppCommand): string {
  return TAG + JSON.stringify(msg) + '\n';
}

export interface Parsed {
  messages: BoxMessage[];
  console: string;      // everything that wasn't a tagged line, ready to append to the console view
}

export class LinkParser {
  private buf = '';
  bad = 0;

  feed(text: string): Parsed {
    this.buf += text;
    const messages: BoxMessage[] = [];
    let console = '';
    let nl: number;
    while ((nl = this.buf.indexOf('\n')) >= 0) {
      const raw = this.buf.slice(0, nl + 1);
      this.buf = this.buf.slice(nl + 1);
      const line = raw.trim();
      if (line.startsWith(TAG)) {
        try {
          const msg = JSON.parse(line.slice(TAG.length));
          if (msg && typeof msg === 'object') messages.push(msg as BoxMessage);
        } catch {
          this.bad++;
        }
      } else {
        console += raw.replace(/\r\n/g, '\n');
      }
    }
    // Show a partial console line (like the REPL prompt) straight away, unless it might be the start of a tag.
    if (this.buf && !TAG.startsWith(this.buf.slice(0, TAG.length)) && !this.buf.startsWith(TAG)) {
      console += this.buf;
      this.buf = '';
    }
    return { messages, console };
  }
}
