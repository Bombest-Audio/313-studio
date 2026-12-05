// A new Studio was deployed while this tab was open. The offline cache serves files first, so an open tab keeps the
// old app until it reloads: this bar says so, once, and reloads on a click. Nothing reloads by itself, so no work or
// box save is cut off.

export const UPDATE_TEXT = 'Studio has new fixes. Save to box first if you need to, then reload.';
const CHECK_MS = 5 * 60_000;            // how often an open tab asks the server for a newer app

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

/** Watch for a newer app. A page that was already under the offline cache gets the bar when a new one takes over. */
export function watchForUpdates(workers: ServiceWorkerContainer, doc: Document, registration?: Promise<ServiceWorkerRegistration | undefined>) {
  const hadOne = !!workers.controller;                 // the very first install also takes over: that is not an update
  workers.addEventListener('controllerchange', () => {
    if (hadOne) showUpdateBar(doc);
  });
  void registration?.then((reg) => {
    if (reg) setInterval(() => void reg.update().catch(() => undefined), CHECK_MS);
  });
}
