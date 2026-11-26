const CACHE_NAME = "greenvasa-v79";
const APP_SHELL = [
  "/static/css/tailwind.css",
  "/static/css/app.css?v=79",
  "/static/css/auth-confirm.css",
  "/static/css/login.css?v=3",
  "/static/js/app.js?v=31",
  "/static/js/auth-confirm.js?v=1",
  "/static/images/icon.svg",
  "/static/images/lavasa-lakefront.webp",
  "/static/images/lavasa-desktop-panorama.webp",
  "/static/images/lavasa-login-lakeside.webp",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))),
    ),
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith("/static/")) return;
  event.respondWith(caches.match(event.request).then((cached) => cached || fetch(event.request)));
});
