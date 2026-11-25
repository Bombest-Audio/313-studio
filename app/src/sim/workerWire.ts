// The pretend box as a cable: the same small Wire shape as a real serial port (serial/wire.ts), with a Web Worker at
// the other end that runs the real engine. If team code gets stuck (a loop that never ends) the worker is replaced.
import type { Wire } from '../serial/wire';
import { encode, TAG } from '../serial/link';
import type { BoxDisk, FromWorker, ToWorker } from './messages';

export const START_TIMEOUT_MS = 60_000;      // a slow Chromebook on slow Wi-Fi still makes it
const CHECK_MS = 1000;
const SLEPT_MS = 2500;                // a check this late means the page itself was asleep, not the box
export const STUCK_MS = 4000;

export interface BoxWorker {
  postMessage(message: ToWorker): void;
  terminate(): void;
  onmessage: ((event: { data: FromWorker }) => void) | null;
  onerror: ((event: { message?: string }) => void) | null;
}

export const STUCK_TEXT = 'RuntimeError: your code got stuck, so the virtual box started again without it. Look for a loop '
  + 'that never ends, like "while True". Use @box.every instead, then press Run on box.';

export class WorkerWire implements Wire {
  onData: (text: string) => void = () => {};
  onClose: () => void = () => {};
  private worker: BoxWorker | null = null;
  private lastSeen = 0;
  private lastCheck = 0;
  private timer: ReturnType<typeof setInterval> | undefined;

  /**
   * disk(safe) gives the files the box starts with. safe means without the team's code, after it got stuck.
   */
  constructor(
    private make: () => BoxWorker,
    private where: { pyodide: string; boxFiles: string },
    private disk: (safe: boolean) => BoxDisk,
    private now: () => number = () => performance.now(),
  ) {}

  async open() {
    await this.begin(false);
    this.lastCheck = this.now();
    this.timer = setInterval(() => this.check(), CHECK_MS);
  }

  private begin(safe: boolean): Promise<void> {
    const worker = this.make();
    this.worker = worker;
    return new Promise((resolve, reject) => {
      const give = (message: string) => {
        clearTimeout(timeout);
        worker.terminate();
        if (this.worker === worker) this.worker = null;
        reject(new Error(message));
      };
      const timeout = setTimeout(() => give('it took too long to start'), START_TIMEOUT_MS);
      worker.onerror = (e) => give(e.message || 'it could not load');
      worker.onmessage = ({ data }) => {
        if (this.worker !== worker) return;
        this.lastSeen = this.now();
        if ('data' in data) this.onData(data.data);
        else if ('failed' in data) give(data.failed);
        else if ('ready' in data) {
          clearTimeout(timeout);
          worker.onerror = null;
          resolve();
        }
      };
      worker.postMessage({ start: { ...this.where, files: this.disk(safe) } });
    });
  }

  private check() {
    const now = this.now();
    const late = now - this.lastCheck;
    this.lastCheck = now;
    if (late > SLEPT_MS) this.lastSeen = now;
    else if (this.worker && now - this.lastSeen > STUCK_MS) void this.restart();
  }

  /** Throw the stuck worker away and start again without the team's code. */
  private async restart() {
    this.worker?.terminate();
    this.worker = null;
    this.lastSeen = this.now() + START_TIMEOUT_MS;      // no second restart while this one loads
    try {
      await this.begin(true);
      this.worker!.postMessage({ write: encode({ cmd: 'watch', on: true }) });
      this.onData(`${TAG}${JSON.stringify({ err: { hook: 'my_box.py', line: null, text: STUCK_TEXT } })}\r\n`);
    } catch {
      this.finish();
      this.onClose();
    }
  }

  async write(text: string) {
    this.worker?.postMessage({ write: text });
  }

  private finish() {
    clearInterval(this.timer);
    this.worker?.terminate();
    this.worker = null;
  }

  async close() {
    this.finish();
  }
}
