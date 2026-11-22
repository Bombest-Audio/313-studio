// One USB serial connection to a box, via Chrome's Web Serial API (ChromeOS, Chrome 89+).
// Carries three things over the same port: console text, live-link messages, and raw-REPL file writes.
import { encode, LinkParser, type AppCommand, type BoxMessage } from './link';
import { SerialWire, SocketWire, type Wire } from './wire';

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
  private parser = new LinkParser();
  private rx = '';                       // raw text since mark(), for waitFor
  private waiters: { pattern: string | RegExp; resolve: (s: string) => void }[] = [];
  /** While true (raw REPL in progress) live-link parsing pauses so REPL output isn't mistaken for console noise. */
  quiet = false;
  /** True for the pretend box. Only it understands `hand` commands. */
  simulated = false;

  onMessage: Listener<BoxMessage> = () => {};
  onConsole: Listener<string> = () => {};
  onClose: Listener<void> = () => {};

  private constructor(private wire: Wire) {
    wire.onData = (text) => this.receive(text);
    wire.onClose = () => this.onClose();
  }

  /** Must be called from a click: Chrome shows its device picker. The box appears as "313 Box". */
  static async request(): Promise<BoxConnection> {
    if (!navigator.serial) throw new Error('This browser has no Web Serial. Use Chrome on the Chromebook.');
    const port = await navigator.serial.requestPort();
    return BoxConnection.over(new SerialWire(port));
  }

  /** Reconnect without the picker to a box this site was already allowed to use. */
  static async reconnect(): Promise<BoxConnection | null> {
    const ports = (await navigator.serial?.getPorts()) ?? [];
    return ports.length ? BoxConnection.over(new SerialWire(ports[0])) : null;
  }

  /** Connect to the pretend box from firmware/sim (python3 firmware/sim/serve.py). */
  static simulated(url: string): Promise<BoxConnection> {
    return BoxConnection.over(new SocketWire(url), true);
  }

  static async over(wire: Wire, simulated = false): Promise<BoxConnection> {
    const conn = new BoxConnection(wire);
    conn.simulated = simulated;
    await wire.open();
    return conn;
  }

  private receive(text: string) {
    this.rx += text;
    this.checkWaiters();
    if (this.quiet) return;
    const parsed = this.parser.feed(text);
    if (parsed.console) this.onConsole(parsed.console);
    parsed.messages.forEach((m) => this.onMessage(m));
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

  write(text: string) {
    return this.wire.write(text);
  }

  send(cmd: AppCommand) {
    // App commands share the wire. Raw REPL writes use write() directly.
    if (this.quiet) return Promise.resolve();
    return this.write(encode(cmd));
  }

  close() {
    return this.wire.close();
  }
}
