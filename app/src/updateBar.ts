// A new Studio was deployed while this tab was open. The offline cache serves files first, so an open tab keeps the
// old app until it reloads. The tab now reloads itself once the new app is ready and nothing is in flight: no box
// save or run, no typing in the last few seconds. Work is stored as you go, so a reload loses nothing. While it waits,
// a bar says so, with a button to reload at once.

let holds = 0;
let lastInput = 0;
/** Tell the updater a box save or run is in flight. Call with true when it starts, false when it ends. */
export function holdReload(on: boolean): void {
  holds = Math.max(0, holds + (on ? 1 : -1));
}
export function noteInput(now: number = Date.now()): void {
  lastInput = now;
}
const QUIET_MS = 3000;                  // no key or pointer for this long counts as a pause
const RETRY_MS = 1000;
export function readyToReload(now: number = Date.now(), hidden = false): boolean {
  return holds === 0 && (hidden || now - lastInput >= QUIET_MS);
}

export const UPDATE_TEXT = 'Studio has new fixes. It reloads by itself when you pause.';
const CHECK_MS = 60_000;                // how often an open tab asks the server for a newer app

/** Show the bar (once). Returns the bar. */
export function showUpdateBar(doc: Document, reload: () => void = () => location.reload()): HTMLElement {
  const old = doc.getElementById('update-bar');
  if (old) return old;
  const bar = doc.createElement('div');
  bar.id = 'update-bar';
  bar.setAttribute('role', 'status');
  bar.style.cssText = 'position:fixed;left:16px;right:16px;bottom:16px;z-index:1000;display:flex;gap:12px;align-items:center;'
    + 'justify-content:space-between;flex-wrap:wrap;padding:12px 16px;border-radius:8px;background:var(--amber,#f2a93b);'
    + 'color:var(--ink,#14171c);font-weight:600;box-shadow:0 4px 16px rgba(0,0,0,.35)';
  const words = doc.createElement('span');
  words.textContent = UPDATE_TEXT;
  const button = doc.createElement('button');
  button.type = 'button';
  button.textContent = 'Reload now';
  button.style.cssText = 'min-height:44px;padding:0 18px;border-radius:6px;border:2px solid var(--ink,#14171c);'
    + 'background:var(--ink,#14171c);color:var(--amber,#f2a93b);font:inherit;cursor:pointer';
  button.addEventListener('click', () => reload());
  bar.append(words, button);
  doc.body.append(bar);
  return bar;
}

/** Watch for a newer app. A page that was already under the offline cache reloads into the new one when it is idle. */
export function watchForUpdates(
  workers: ServiceWorkerContainer,
  doc: Document,
  registration?: Promise<ServiceWorkerRegistration | undefined>,
  reload: () => void = () => location.reload(),
) {
  const hadOne = !!workers.controller;                 // the very first install also takes over: that is not an update
  let waiting = false;
  const tryReload = () => {
    if (readyToReload(Date.now(), doc.visibilityState === 'hidden')) return reload();
    setTimeout(tryReload, RETRY_MS);
  };
  workers.addEventListener('controllerchange', () => {
    if (!hadOne || waiting) return;
    waiting = true;
    if (!readyToReload(Date.now(), doc.visibilityState === 'hidden')) showUpdateBar(doc, reload);
    tryReload();
  });
  for (const type of ['keydown', 'pointerdown', 'input']) doc.addEventListener?.(type, () => noteInput(), true);
  void registration?.then((reg) => {
    if (!reg) return;
    const check = () => void reg.update().catch(() => undefined);
    setInterval(check, CHECK_MS);
    doc.addEventListener?.('visibilitychange', () => { if (doc.visibilityState === 'visible') check(); });
  });
}
