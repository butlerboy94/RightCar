// RightCar's service worker (CLAUDE.md D9, section 11). Deliberately
// small: it makes the app installable and shows a friendly offline page
// when a screen can't load, and nothing more.
//
// It never caches deal data, API responses, or documents. A money app
// must never show a stale "funded" or "released" from a cache, and
// documents are private, user-bound, and short-lived by design (D14).
// So /api/ and /documents/ are never touched here, and pages are always
// fetched from the network first, falling back to the offline page only
// when the network is actually unreachable.

const CACHE = "rightcar-shell-v1";
const OFFLINE_URL = "/offline.html";
const SHELL = [OFFLINE_URL, "/icons/icon-192.png", "/icons/icon.svg"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  // Drop caches from older versions of this file.
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);

  // Only page loads, only our own origin, never the API or documents.
  if (request.mode !== "navigate" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/documents/")) return;

  event.respondWith(
    fetch(request).catch(async () => {
      const cached = await caches.match(OFFLINE_URL);
      return cached ?? Response.error();
    }),
  );
});
