// Where the pretend box's Python lives, and keeping a copy on this Chromebook so it opens with no Wi-Fi. It has its own
// cache: it is big (12 MB) and changes rarely, so a new version of the app must not download it again, and a bad
// download must not stop the app itself from updating.
export const PYODIDE_BASE = `/pyodide/${__PYODIDE_VERSION__}/`;
export const PYODIDE_CACHE = `313-pyodide-${__PYODIDE_VERSION__}`;
const FILES = ['pyodide.mjs', 'pyodide.asm.js', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json'];
export const PYODIDE_URLS = FILES.map((f) => PYODIDE_BASE + f);

/** Keep every file here. Safe to call again: it only fetches what is missing. True when all of them are kept. */
export async function keepPyodide(store: CacheStorage | undefined = globalThis.caches): Promise<boolean> {
  if (!store) return false;
  try {
    for (const name of await store.keys()) {
      if (name.startsWith('313-pyodide-') && name !== PYODIDE_CACHE) await store.delete(name);
    }
    const cache = await store.open(PYODIDE_CACHE);
    for (const url of PYODIDE_URLS) if (!(await cache.match(url))) await cache.add(url);
    return true;
  } catch {
    return false;
  }
}
