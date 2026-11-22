// Offline cache so 313 Studio opens with no Wi-Fi at the venue. Cache-first for our own files,
// network-only for everything else (the AI helper's POST, fonts are optional). The build replaces __BUILD_ID__ with a
// hash of the built files (scripts/stampSw.ts), so every new build gets a new cache and old Chromebooks drop the old one.
const VERSION = '313-studio-__BUILD_ID__';

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(VERSION).then((cache) => cache.addAll(['/', '/index.html', '/manifest.webmanifest', '/icon.svg'])));
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k)))),
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== self.location.origin) return;
  event.respondWith(
    caches.match(event.request).then(
      (hit) =>
        hit ||
        fetch(event.request).then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(VERSION).then((cache) => cache.put(event.request, copy));
          }
          return res;
        }),
    ),
  );
});
