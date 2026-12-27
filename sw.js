// Safe Service Worker for Karnataka Jobs Hub PWA
// Deletes broken legacy caches that held Cloudflare 308 redirected HTML pages (caused net::ERR_FAILED).
// Never intercepts HTML navigation requests so every tab ALWAYS loads directly and freshly!
const CACHE_NAME = 'kjh-pwa-v7';

self.addEventListener('install', (event) => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  // Always let the browser handle navigations & data fetches natively (zero redirect bugs!)
  if (event.request.mode === 'navigate') return;
  return;
});
