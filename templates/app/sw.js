// Service worker {{ v }}
// امنیت: صفحه‌ها و داده‌های مالی/شخصی هرگز کش نمی‌شوند (همیشه از شبکه)؛ فقط فایل‌های ظاهری و صفحه‌ی «بدون اینترنت».
// پرداخت در حالت آفلاین ممکن نیست و وانمود هم نمی‌شود.
const CACHE = "{{ v }}";
const SHELL = ["/offline/", "/static/app/tokens.css?v=1", "/static/app/app.css?v=1", "/static/app/app.js?v=1",
  "/static/buildings/fonts/Vazirmatn.woff2", "/static/brand/logo-512.png", "/static/brand/logo-on-dark-512.png",
  "/static/brand/icon-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;
  if (req.mode === "navigate") {
    e.respondWith(fetch(req).catch(() => caches.match("/offline/")));
    return;
  }
  if (url.pathname.startsWith("/static/")) {
    e.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((res) => {
      if (res.ok) { const cp = res.clone(); caches.open(CACHE).then((c) => c.put(req, cp)); }
      return res;
    })));
  }
  // /media/ و بقیه: بدون کش
});
