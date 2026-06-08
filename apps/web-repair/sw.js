const CACHE_NAME = "repair-web-shell-20260606-recent-queries-collapsed-v13";
const SHELL_URLS = [
  "./",
  "./index.html",
  "./config.js",
  "./styles.css?v=20260606-recent-queries-collapsed-v13",
  "./app.js?v=20260606-recent-queries-collapsed-v13",
  "./duplicate-upload.js",
  "./manifest.webmanifest",
  "./icon.svg",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_URLS))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((names) => Promise.all(
      names.filter((name) => name !== CACHE_NAME).map((name) => caches.delete(name))
    ))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") {
    return;
  }

  const url = new URL(request.url);
  if (
    url.pathname.startsWith("/query") ||
    url.pathname.startsWith("/upload") ||
    url.pathname.startsWith("/sync") ||
    url.pathname.startsWith("/parse-latest") ||
    url.pathname.startsWith("/tasks") ||
    url.pathname.startsWith("/catalog/") ||
    url.pathname.startsWith("/kb/api/") ||
    url.pathname.startsWith("/manual-viewer/") ||
    url.pathname.startsWith("/manual-open/") ||
    url.pathname.startsWith("/manuals/") ||
    url.pathname.startsWith("/documents/")
  ) {
    return;
  }

  if (url.pathname.startsWith("/page-images/")) {
    event.respondWith(cacheFirst(request));
    return;
  }

  if (url.origin === self.location.origin) {
    event.respondWith(staleWhileRevalidate(request));
  }
});

async function cacheFirst(request) {
  const cache = await caches.open(CACHE_NAME);
  const cached = await cache.match(request);
  if (cached) {
    return cached;
  }
  const response = await fetch(request);
  if (response.ok) {
    cache.put(request, response.clone());
  }
  return response;
}

async function staleWhileRevalidate(request) {
  const cache = await caches.open(CACHE_NAME);
  const cached = await cache.match(request);
  const refresh = fetch(request).then((response) => {
    if (response.ok) {
      cache.put(request, response.clone());
    }
    return response;
  }).catch(() => cached);
  return cached || refresh;
}
