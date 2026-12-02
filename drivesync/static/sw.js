/* Minimal offline shell: the dashboard loads without a network, but API
   calls always go to the live server so stale data is never shown. */
const CACHE = "drivesync-shell-v1";
const SHELL = ["/", "/style.css", "/theme.css", "/app.js", "/boot.js",
               "/icon.svg", "/manifest.webmanifest"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL))
    .then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(
    keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin
      || url.pathname.startsWith("/api/")) return;
  const fresh = req.mode === "navigate" || url.pathname === "/theme.css"
    || url.pathname === "/style.css" || url.pathname === "/app.js";
  if (fresh) {
    event.respondWith(fetch(req).then((resp) => {
      const copy = resp.clone();
      caches.open(CACHE).then((c) => c.put(req, copy)).catch(() => {});
      return resp;
    }).catch(() => caches.match(req)));
  } else {
    event.respondWith(caches.match(req).then((hit) => hit || fetch(req)));
  }
});
