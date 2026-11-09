// One USB serial connection to a box, via Chrome's Web Serial API (ChromeOS, Chrome 89+).
// Carries three things over the same port: console text, live-link messages, and raw-REPL file writes.
import { encode, LinkParser, type AppCommand, type BoxMessage } from './link';

export interface Transport {
  write(text: string): Promise<void>;
  /** Resolve with everything received since the last mark() once `pattern` appears, or reject after timeoutMs. */
  waitFor(pattern: string | RegExp, timeoutMs?: number): Promise<string>;
  mark(): void;
}

type Listener<T> = (value: T) => void;

export function serialSupported(): boolean {
  return typeof navigator !== 'undefined' && !!navigator.serial;
}

export class BoxConnection implements Transport {
  private port: SerialPort;
  private writer: WritableStreamDefaultWriter<Uint8Array> | null = null;
  private reader: ReadableStreamDefaultReader<Uint8Array> | null = null;
  private parser = new LinkParser();
  private rx = '';                       // raw text since mark(), for waitFor
  private waiters: { pattern: string | RegExp; resolve: (s: string) => void }[] = [];
  private encoder = new TextEncoder();
  /** While true (raw REPL in progress) live-link parsing pauses so REPL output isn't mistaken for console noise. */
  quiet = false;

  onMessage: Listener<BoxMessage> = () => {};
  onConsole: Listener<string> = () => {};
  onClose: Listener<void> = () => {};

  private constructor(port: SerialPort) {
    this.port = port;
  }

  /** Must be called from a click: Chrome shows its device picker. The box appears as "313 Box". */
  static async request(): Promise<BoxConnection> {
    if (!navigator.serial) throw new Error('This browser has no Web Serial. Use Chrome on the Chromebook.');
    const port = await navigator.serial.requestPort();
    const conn = new BoxConnection(port);
    await conn.open();
    return conn;
  }

  /** Reconnect without the picker to a box this site was already allowed to use. */
  static async reconnect(): Promise<BoxConnection | null> {
    const ports = (await navigator.serial?.getPorts()) ?? [];
    if (!ports.length) return null;
    const conn = new BoxConnection(ports[0]);
    await conn.open();
    return conn;
  }

  private async open() {
    await this.port.open({ baudRate: 115200 });   // ignored by USB CDC, required by the API
    this.writer = this.port.writable!.getWriter();
    this.readLoop();
  }

  private async readLoop() {
    const decoder = new TextDecoder();
    this.reader = this.port.readable!.getReader();
    try {
      for (;;) {
        const { value, done } = await this.reader.read();
        if (done) break;
        const text = decoder.decode(value, { stream: true });
        this.rx += text;
        this.checkWaiters();
        if (this.quiet) continue;
        const parsed = this.parser.feed(text);
        if (parsed.console) this.onConsole(parsed.console);
        parsed.messages.forEach((m) => this.onMessage(m));
      }
    } catch {
      // unplugged or closed
    } finally {
      this.reader.releaseLock();
      this.onClose();
    }
  }

  private checkWaiters() {
    this.waiters = this.waiters.filter((w) => {
      const hit = typeof w.pattern === 'string' ? this.rx.includes(w.pattern) : w.pattern.test(this.rx);
      if (hit) w.resolve(this.rx);
      return !hit;
    });
  }

  mark() {
    this.rx = '';
  }

  waitFor(pattern: string | RegExp, timeoutMs = 3000): Promise<string> {
    return new Promise((resolve, reject) => {
      const waiter = { pattern, resolve };
      this.waiters.push(waiter);
      this.checkWaiters();
      setTimeout(() => {
        if (this.waiters.includes(waiter)) {
          this.waiters = this.waiters.filter((w) => w !== waiter);
          reject(new Error(`The box didn't answer (waiting for ${String(pattern)})`));
        }
      }, timeoutMs);
    });
  }

  async write(text: string) {
    await this.writer!.write(this.encoder.encode(text));
  }

  send(cmd: AppCommand) {
    return this.write(encode(cmd));
  }

  async close() {
    try {
      await this.reader?.cancel();
      this.writer?.releaseLock();
      await this.port.close();
    } catch {
      /* already gone */
    }
  }
}
