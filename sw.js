/**
 * MedCare VN - demo-mobileapp Service Worker
 * Strategy: cache-first cho static, network-first cho HTML, network-only cho API
 */
const CACHE_NAME = "medcare-demo-mobileapp-v3";
const APP_SHELL = [
  "/",
  "/index.html",
  "/login.html",
  "/admin-login.html",
  "/admin.html",
  "/manifest.json",
  "/admin-manifest.json",
  "/css/style.css",
  "/js/app.js",
  "/js/admin.js",
  "/js/pwa.js",
  "/assets/avatar.png",
  "/assets/banner-medcare.png",
  "/assets/poster-huongdan.png",
  "/assets/icons/icon-192.png",
  "/assets/icons/icon-512.png",
  "/assets/icons/icon-maskable-512.png",
  "/assets/icons/apple-touch-icon.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      Promise.allSettled(APP_SHELL.map((url) => cache.add(url)))
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // API: network-only, trả JSON gọn khi offline
  if (url.pathname.startsWith("/api/")) {
    event.respondWith(
      fetch(req).catch(() =>
        new Response(
          JSON.stringify({ success: false, offline: true, error: "Đang ngoại tuyến." }),
          { status: 503, headers: { "Content-Type": "application/json; charset=utf-8" } }
        )
      )
    );
    return;
  }

  // Static assets: cache-first + revalidate ngầm
  const ext = url.pathname.split(".").pop().toLowerCase();
  const isStatic = ["css","js","png","jpg","jpeg","webp","svg","woff","woff2","ttf","otf","ico"].includes(ext);
  if (isStatic) {
    event.respondWith(
      caches.open(CACHE_NAME).then((cache) =>
        cache.match(req).then((cached) => {
          const network = fetch(req)
            .then((res) => {
              if (res && res.status === 200) cache.put(req, res.clone());
              return res;
            })
            .catch(() => cached);
          return cached || network;
        })
      )
    );
    return;
  }

  // HTML: network-first, fallback cache
  event.respondWith(
    fetch(req)
      .then((res) => {
        if (res && res.status === 200) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((c) => c.put(req, copy));
        }
        return res;
      })
      .catch(() => caches.match(req).then((c) => c || caches.match("/index.html")))
  );
});