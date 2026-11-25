import { render } from 'preact';
import { App } from './app';
import { keepPyodide } from './sim/pyodideFiles';
import './styles.css';

render(<App />, document.getElementById('app')!);

if ('serviceWorker' in navigator && import.meta.env.PROD) {
  navigator.serviceWorker.register('/sw.js').catch(() => undefined);
  setTimeout(() => void keepPyodide(), 3000);     // after the app itself has loaded: the virtual box then needs no Wi-Fi
}
