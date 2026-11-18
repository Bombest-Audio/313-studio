// Live-link framing, app side. Mirror of firmware/CIRCUITPY/lib/box/link.py; spec in docs/live-link.md.
// The box prints "@313 {json}" lines among ordinary console output. We split the two.
export const TAG = '@313 ';

export type BoxMessage =
  | { hello: { engine: string; format: number; project: string; sounds: string[]; hooks: string[]; usb_power: boolean; addons: string[] } }
  | { ev: 'pad'; n: number; on: boolean }
  | { ev: 'key'; name: string; on: boolean }
  | { ev: 'knob'; k: 'tone' | 'decay' | 'fx'; v: number }
  | { ev: 'swipe'; dir: 'up' | 'down' | 'left' | 'right' }
  | { ev: 'shake' }
  | { ev: 'tap' }
  | { s: { tilt: [number, number]; prox: number; light: number; knobs: [number, number, number] } }
  | { step: number; pattern: number }
  | { screen: { view?: unknown; top?: string; big?: string; steps?: boolean[]; splash?: number | null } }
  | { beat: string }
  | { err: { hook: string; line: number | null; text: string } }
  | { log: string }
  | { ack: string; ok: boolean; error: string | null }
  | { project: unknown }
  | { saved: boolean }
  | { recorded: string | null; ok: boolean; error: string | null };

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
