// Haku Chat service worker — app shell only.
//
// What it does: caches the static app shell so the app opens instantly and
// can be installed on the phone's home screen (PWA). It never caches API
// responses (/api/*), live calls (/v1/*), or audio — those are always live.
//
// Pattern: the minimal install/activate/fetch shape from the simple-pwa
// example (MIT, see ATTRIBUTIONS.md). Written by hand for this app; no code
// copied from that repo.
//
// Network first: the phone always gets the PC's current files when the PC
// answers, and the cached copy is only an offline fallback. So a new release
// never needs a manual cache bump to reach the phone.
const CACHE = "haku-chat-v3";

// The whole app shell. Keep this list in step with server.py asset() —
// a file the gateway won't serve can't be cached, and a file cached here
// but missing from asset() never reaches the phone.
const SHELL = [
  "/",
  "/index.html",
  "/app.js",
  "/studio.js",
  "/studio.css",
  "/media/haku-still.webp",
  "/capture.js",
  "/mascot.js",
  "/manifest.json",
  "/media/icon.svg",
  "/media/icon-192.png",
  "/media/icon-512.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key.startsWith("haku-chat-") && key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  // Only plain GETs, only our own origin, only the shell. Everything else
  // (API calls, the live-call WebSocket, audio) goes straight to the network
  // and is never stored.
  if (event.request.method !== "GET") return;
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/v1/")) return;
  if (!SHELL.includes(url.pathname)) return;
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        if (response.ok) {
          const copy = response.clone();
          event.waitUntil(caches.open(CACHE).then((cache) => cache.put(event.request, copy)));
        }
        return response;
      })
      .catch(() => caches.match(event.request))
  );
});
