// Opens the pretend box in this page.
import { BoxConnection } from '../serial/connection';
import type { BoxDisk } from './messages';
import { PYODIDE_BASE } from './pyodideFiles';
import { WorkerWire, type BoxWorker } from './workerWire';

export const PRETEND_WORKS = typeof Worker !== 'undefined' && typeof WebAssembly !== 'undefined';

export function openPretendBox(disk: (safe: boolean) => BoxDisk): Promise<BoxConnection> {
  const make = () => new Worker(new URL('./boxWorker.ts', import.meta.url), { type: 'module' }) as unknown as BoxWorker;
  return BoxConnection.over(new WorkerWire(make, { pyodide: PYODIDE_BASE, boxFiles: '/pretend/box-files.json' }, disk), true);
}
