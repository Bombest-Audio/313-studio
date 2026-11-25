// The Web Worker that runs the real 313 engine in Python (firmware/sim/web.py in Pyodide). It talks to the page in
// plain messages (see workerWire.ts). Team code runs here, so a loop that never ends stops this worker, not the page.
import type { FromWorker, ToWorker } from './messages';

interface Py {
  FS: { mkdirTree(path: string): void; writeFile(path: string, data: Uint8Array): void };
  globals: { get(name: string): unknown };
  runPython(code: string): unknown;
  toPy(value: unknown): unknown;
  setStdout(options: { batched: (text: string) => void }): void;
  setStderr(options: { batched: (text: string) => void }): void;
}
interface WebBox { write(text: string): void; step(wallMs: number): string }

const TICK_MS = 10;
const ALIVE_MS = 500;
// Team code gets the box, not the internet. The engine needs none of these once it has loaded.
const NO_NETWORK = ['fetch', 'XMLHttpRequest', 'WebSocket', 'WebTransport', 'EventSource', 'importScripts', 'indexedDB', 'caches',
  'Worker', 'BroadcastChannel'];

const page = self as unknown as {
  postMessage(message: FromWorker): void;
  onmessage: ((event: MessageEvent<ToWorker>) => void) | null;
};

let box: WebBox | null = null;

const fromBase64 = (text: string) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
const wall = () => performance.timeOrigin + performance.now();

async function start({ pyodide, boxFiles, files }: Extract<ToWorker, { start: unknown }>['start']) {
  const { loadPyodide } = await import(/* @vite-ignore */ new URL(pyodide + 'pyodide.mjs', self.location.origin).href);
  const [py, bundle] = await Promise.all([
    loadPyodide({ indexURL: new URL(pyodide, self.location.origin).href }) as Promise<Py>,
    fetch(boxFiles).then((r) => r.json() as Promise<Record<string, string>>),
  ]);
  for (const [name, data] of Object.entries(bundle)) {
    const path = '/firmware/' + name;
    py.FS.mkdirTree(path.slice(0, path.lastIndexOf('/')));
    py.FS.writeFile(path, fromBase64(data));
  }
  const print = { batched: (text: string) => page.postMessage({ data: text + '\r\n' }) };
  py.setStdout(print);
  py.setStderr(print);
  py.runPython('import sys\nsys.path.insert(0, "/firmware")\nfrom sim.web import WebBox, guard_imports');
  const make = py.runPython('lambda files: WebBox({k: bytes(v) for k, v in files.items()})') as (files: unknown) => WebBox;
  box = make(py.toPy(files));
  py.runPython('guard_imports()');
  for (const name of NO_NETWORK) {
    try {
      Object.defineProperty(self, name, { value: undefined, configurable: false });
    } catch {
      /* this browser keeps it */
    }
  }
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
  if ('start' in data) start(data.start).catch((e: unknown) => page.postMessage({ failed: String((e as Error)?.message ?? e) }));
  else if (box) {
    box.write(data.write);
    pump();
  }
};
