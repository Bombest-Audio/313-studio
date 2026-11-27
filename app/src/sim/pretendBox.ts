// Opens the pretend box in this page.
import { BoxConnection } from '../serial/connection';
import type { BoxDisk } from './messages';
import { sandboxWorkerFactory } from './sandboxWorker';
import { WorkerWire } from './workerWire';

export const PRETEND_WORKS = typeof Worker !== 'undefined' && typeof WebAssembly !== 'undefined';

export function openPretendBox(disk: (safe: boolean) => BoxDisk): Promise<BoxConnection> {
  return BoxConnection.over(new WorkerWire(sandboxWorkerFactory(), disk), true);
}
