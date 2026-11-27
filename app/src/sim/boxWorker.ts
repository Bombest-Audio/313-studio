// The Web Worker that runs the real 313 engine in Python (firmware/sim/web.py in Pyodide). It talks to the page in
// plain messages (see workerWire.ts). Team code runs here, so a loop that never ends stops this worker, not the page.
import type { FromWorker, RuntimeAssets, ToWorker } from './messages';

interface Py {
  FS: { mkdirTree(path: string): void; writeFile(path: string, data: Uint8Array): void };
  runPython(code: string): unknown;
  toPy(value: unknown): unknown;
  setStdout(options: { batched: (text: string) => void }): void;
  setStderr(options: { batched: (text: string) => void }): void;
}
interface WebBox { write(text: string): void; step(wallMs: number): string }

const TICK_MS = 10;
const ALIVE_MS = 500;
const page = self as unknown as {
  postMessage(message: FromWorker): void;
  onmessage: ((event: MessageEvent<ToWorker | { runtime: RuntimeAssets }>) => void) | null;
};

let box: WebBox | null = null;
let runtime: RuntimeAssets | undefined;

const fromBase64 = (text: string) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
const wall = () => performance.timeOrigin + performance.now();

const ASSET_BASE = 'https://virtual-box.invalid/';
const BINARY_TYPES: Record<string, string> = { wasm: 'application/wasm', json: 'application/json' };

async function start(files: Extract<ToWorker, { start: unknown }>['start']['files'], { firmware, pyodide }: RuntimeAssets) {
  // Pyodide reads its local binaries through fetch. Serve only the bytes Studio
  // supplied. The frame's CSP also blocks native network requests.
  self.fetch = async (input) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    const name = url.slice(ASSET_BASE.length);
    if (!url.startsWith(ASSET_BASE) || !Object.hasOwn(pyodide, name)) throw new TypeError('File unavailable in the virtual box');
    return new Response(pyodide[name], { headers: { 'Content-Type': BINARY_TYPES[name.split('.').pop() ?? ''] ?? 'application/octet-stream' } });
  };
  const { loadPyodide } = self as typeof self & { loadPyodide(options: { indexURL: string }): Promise<Py> };
  const py = await loadPyodide({ indexURL: ASSET_BASE });
  for (const [name, data] of Object.entries(firmware)) {
    const path = '/firmware/' + name;
    py.FS.mkdirTree(path.slice(0, path.lastIndexOf('/')));
    py.FS.writeFile(path, fromBase64(data));
  }
  const print = { batched: (text: string) => page.postMessage({ data: `@313 ${JSON.stringify({ log: text })}\r\n` }) };
  py.setStdout(print);
  py.setStderr(print);
  py.runPython('import sys\nsys.path.insert(0, "/firmware")\nfrom sim.web import WebBox, guard_imports');
  // The real pads ignore a second pad a thumb brushes within 25 ms of the first (lib/box/rolloff.py). Nothing brushes the
  // keys or the mouse, and there that rule would eat the notes of a chord.
  py.runPython('import sim.fake_hardware as fake\nfake.ROLL_OFF_MS = 0');
  const make = py.runPython('lambda files: WebBox({k: bytes(v) for k, v in files.items()})') as (files: unknown) => WebBox;
  py.runPython('guard_imports()');
  box = make(py.toPy(files));
  page.postMessage({ ready: true });
  let alive = 0;
  setInterval(() => {
    pump();
    const now = performance.now();
    if (now - alive < ALIVE_MS) return;
    alive = now;
    page.postMessage({ alive: true });
  }, TICK_MS);
}

/** Let the box catch up with the clock, and hand over what it said. */
function pump() {
  const out = box!.step(wall());
  if (out) page.postMessage({ data: out });
}

page.onmessage = ({ data }) => {
  if ('runtime' in data) runtime = data.runtime;
  else if ('start' in data && runtime) {
    const assets = runtime;
    runtime = undefined;
    start(data.start.files, assets).catch((e: unknown) => page.postMessage({ failed: String((e as Error)?.message ?? e) }));
  }
  else if ('write' in data && box) {
    box.write(data.write);
    pump();
  }
};
