// Offline cache so 313 Studio opens with no Wi-Fi at the venue. Cache-first for our own files, network-only for
// everything else (fonts are optional). The build fills in the cache name and the file list in the
// two constants below (scripts/stampSw.ts): a new build gets a new cache holding every one of its files, installed before
// the old cache goes, so a Chromebook that updated online still opens the new app offline.
const VERSION = '313-studio-__BUILD_ID__';
const PRECACHE = __PRECACHE__;      // relative to this file
const HOME = new URL('./', self.location.href);

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(VERSION).then((cache) => cache.addAll(PRECACHE)));
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION && k.startsWith('313-studio-')).map((k) => caches.delete(k)))),
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== self.location.origin) return;
  // The address typed without its last slash. Other apps may share this site: their pages are not ours to keep.
  if (url.pathname + '/' === HOME.pathname) return event.respondWith(Response.redirect(HOME.href));
  if (!url.pathname.startsWith(HOME.pathname)) return;
  if (url.pathname.startsWith(HOME.pathname + 'firmware/')) return;      // board images for the flash page: always fresh, never kept
  event.respondWith(
    caches.match(event.request, { ignoreVary: true }).then(      // the same file for everyone, whatever a server in between says
      (hit) =>
        hit ||
        fetch(event.request).then((res) => {
          if (res.ok && !url.pathname.startsWith(HOME.pathname + 'pyodide/')) {     // Pyodide keeps its own cache (pyodideFiles.ts)
            const copy = res.clone();
            caches.open(VERSION).then((cache) => cache.put(event.request, copy));
          }
          return res;
        }),
    ),
  );
});
