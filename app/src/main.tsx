import { render } from 'preact';
import { App } from './app';
import { keepPyodide } from './sim/pyodideFiles';
import { CLEAR_QUESTION, clearAll } from './storage';
import { watchForUpdates } from './updateBar';
import './styles.css';

/** Under a path, the scope also covers the address typed without its last slash. The site has to allow that (the
 *  Service-Worker-Allowed header, cloudflare/worker.js), so without it the worker keeps its own folder. */
function keepOffline() {
  const workers = navigator.serviceWorker;
  const scope = new URL('.', document.baseURI).pathname.replace(/(.)\/$/, '$1');
  const registered = workers.register('sw.js', { scope }).catch(() => workers.register('sw.js')).catch(() => undefined);
  watchForUpdates(workers, document, registered);
}

/** A mentor opens the address with ?reset to clear one Chromebook before the next team. It asks first. */
async function resetIfAsked(): Promise<void> {
  const url = new URL(location.href);
  if (!url.searchParams.has('reset')) return;
  url.searchParams.delete('reset');
  history.replaceState(null, '', url);
  if (confirm(CLEAR_QUESTION)) await clearAll();
}

void resetIfAsked().then(() => render(<App />, document.getElementById('app')!));

if ('serviceWorker' in navigator && import.meta.env.PROD) {
  keepOffline();
  setTimeout(() => void keepPyodide(), 3000);     // after the app itself has loaded: the virtual box then needs no Wi-Fi
}
