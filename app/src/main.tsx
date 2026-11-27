import { render } from 'preact';
import { App } from './app';
import { keepPyodide } from './sim/pyodideFiles';
import './styles.css';

/** Under a path, the scope also covers the address typed without its last slash. The site has to allow that (the
 *  Service-Worker-Allowed header, cloudflare/worker.js), so without it the worker keeps its own folder. */
function keepOffline() {
  const workers = navigator.serviceWorker;
  const scope = new URL('.', document.baseURI).pathname.replace(/(.)\/$/, '$1');
  workers.register('sw.js', { scope }).catch(() => workers.register('sw.js')).catch(() => undefined);
}

render(<App />, document.getElementById('app')!);

if ('serviceWorker' in navigator && import.meta.env.PROD) {
  keepOffline();
  setTimeout(() => void keepPyodide(), 3000);     // after the app itself has loaded: the virtual box then needs no Wi-Fi
}
