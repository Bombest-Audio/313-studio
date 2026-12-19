// The pretend box as a cable: the same small Wire shape as a real serial port (serial/wire.ts), with a Web Worker at
// the other end that runs the real engine. If team code gets stuck (a loop that never ends) the worker is replaced.
import type { Wire } from '../serial/wire';
import { encode, TAG } from '../serial/link';
import type { BoxDisk, FromWorker, ToWorker } from './messages';

// Two clocks. The runtime is about 13 MB, and on event Wi-Fi it took over a minute to download, so the download
// gets its own long limit. Python itself has START_TIMEOUT_MS once its files have arrived.
export const DOWNLOAD_TIMEOUT_MS = 300_000;
export const START_TIMEOUT_MS = 60_000;      // a slow Chromebook still makes it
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
  private cancelStart: (() => void) | undefined;
  private lastSeen = 0;
  private lastCheck = 0;
  private timer: ReturnType<typeof setInterval> | undefined;

  /**
   * disk(safe) gives the files the box starts with. safe means without the team's code, after it got stuck.
   */
  constructor(
    private make: () => BoxWorker,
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
      const finish = (error?: Error) => {
        clearTimeout(timeout);
        this.cancelStart = undefined;
        if (!error) return resolve();
        worker.terminate();
        if (this.worker === worker) this.worker = null;
        reject(error);
      };
      const fail = (message: string) => finish(new Error(message));
      let timeout = setTimeout(() => fail('its files took too long to download. Check the Wi-Fi and try again'), DOWNLOAD_TIMEOUT_MS);
      this.cancelStart = () => fail('the virtual box was closed');
      worker.onerror = (e) => fail(e.message || 'it could not load');
      worker.onmessage = ({ data }) => {
        if (this.worker !== worker) return;
        this.lastSeen = this.now();
        if ('loaded' in data) {
          if (!this.cancelStart) return;
          clearTimeout(timeout);
          timeout = setTimeout(() => fail('it took too long to start'), START_TIMEOUT_MS);
          return;
        }
        if ('data' in data) this.onData(data.data);
        else if ('failed' in data && this.cancelStart) fail(data.failed);
        else if ('failed' in data) void this.restart();
        else if ('ready' in data && this.cancelStart) {
          worker.onerror = () => void this.restart();
          finish();
        }
      };
      worker.postMessage({ start: { files: this.disk(safe) } });
    });
  }

  private check() {
    const now = this.now();
    const late = now - this.lastCheck;
    this.lastCheck = now;
    if (late > SLEPT_MS) this.lastSeen = now;
    else if (this.worker && !this.cancelStart && now - this.lastSeen > STUCK_MS) void this.restart();
  }

  /** Throw the stuck worker away and start again without the team's code. */
  private async restart() {
    this.worker?.terminate();
    this.worker = null;
    this.onData(`${TAG}${JSON.stringify({ err: { hook: 'my_box.py', line: null, text: STUCK_TEXT } })}\r\n`);
    try {
      await this.begin(true);
      if (this.worker) {
        await this.write(encode({ cmd: 'hello' }));
        await this.write(encode({ cmd: 'watch', on: true }));
      }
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
    this.cancelStart?.();
    this.worker?.terminate();
    this.worker = null;
  }

  async close() {
    this.finish();
  }
}
