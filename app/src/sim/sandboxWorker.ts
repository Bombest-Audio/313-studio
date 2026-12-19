// The frame gives the worker an opaque origin and a network-denying CSP. Studio fetches
// the fixed runtime assets so neither startup nor student code needs network permission.
import frameDocument from './sandboxFrame.html?raw';
import type { FromWorker, RuntimeAssets, ToWorker } from './messages';
import { PYODIDE_URLS } from './pyodideFiles';
import type { BoxWorker } from './workerWire';

async function fetchAsset(url: string): Promise<Response> {
  const response = await fetch(url);
  if (!response.ok) throw new Error('The virtual box could not load its files.');
  return response;
}

async function loadRuntime(): Promise<{ source: string; runtime: RuntimeAssets }> {
  const [source, firmware, pyodide] = await Promise.all([
    fetchAsset('pretend/box-worker.js').then((response) => response.text()),
    fetchAsset('pretend/box-files.json').then((response) => response.json() as Promise<RuntimeAssets['firmware']>),
    Promise.all(PYODIDE_URLS.map(async (url) => {
      const response = await fetchAsset(url);
      return [url.slice(url.lastIndexOf('/') + 1), await response.arrayBuffer()] as const;
    })),
  ]);
  return { source, runtime: { firmware, pyodide: Object.fromEntries(pyodide) } };
}

/** Workers on this cable all use the same runtime files, including after a watchdog restart. */
export function sandboxWorkerFactory(): () => BoxWorker {
  let assets: ReturnType<typeof loadRuntime> | undefined;
  return () => {
    const frame = document.createElement('iframe');
    frame.sandbox.add('allow-scripts');
    frame.hidden = true;
    frame.srcdoc = frameDocument;
    const { port1, port2 } = new MessageChannel();
    let closed = false;
    let ready = false;
    const pending: ToWorker[] = [];
    const worker: BoxWorker = {
      onmessage: null,
      onerror: null,
      postMessage(message: ToWorker) {
        if (closed) return;
        if (ready) port1.postMessage(message);
        else pending.push(message);
      },
      terminate() {
        closed = true;
        port1.close();
        port2.close();
        frame.remove();
      },
    };
    port1.onmessage = ({ data }: MessageEvent<FromWorker>) => {
      if (!closed) worker.onmessage?.({ data });
    };
    const loaded = new Promise<void>((resolve) => frame.addEventListener('load', () => resolve(), { once: true }));
    document.body.append(frame);
    assets ??= loadRuntime();
    void Promise.all([loaded, assets]).then(([, { source, runtime }]) => {
      if (closed) return;
      frame.contentWindow!.postMessage({ source, runtime }, '*', [port2]);
      ready = true;
      for (const message of pending.splice(0)) port1.postMessage(message);
      worker.onmessage?.({ data: { loaded: true } });   // the download is over: the start clock begins now
    }).catch((error: Error) => {
      if (!closed) worker.onerror?.({ message: error.message });
    });
    return worker;
  };
}
