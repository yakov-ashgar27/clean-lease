const V = "v1", SHELL = ["/", "/style.css", "/app.js", "/fonts/assistant-hebrew-wght-normal.woff2", "/fonts/frank-ruhl-libre-hebrew-700-normal.woff2", "/icons/icon.svg"];
self.addEventListener("install", e => e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== V).map(x => caches.delete(x)))).then(() => clients.claim())));
// רשת קודם, ומטמון רק כשאין חיבור. בקשות API לא נשמרות אף פעם.
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || u.pathname.startsWith("/api/")) return;
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); } return r; }).catch(() => caches.match(e.request)));
});
