// מגיש: יעקב אשגר
// השרת ממלא כאן את הגרסה ואת רשימת הקבצים. גרסה חדשה = קובץ שונה = הדפדפן מתקין אותה לבד.
const V = "shell-__VERSION__", SHELL = "__SHELL__";
const ours = r => r.ok && r.headers.get("x-app") === "clean-lease";       // לא שומרים את מסך ההמתנה של שרת שמתעורר
self.addEventListener("install", e => e.waitUntil((async () => {
  const c = await caches.open(V);
  await Promise.all(SHELL.map(async u => { const r = await fetch(new Request(u, { cache: "reload" })); if (!ours(r)) throw new Error(u); await c.put(u, r); }));
  await skipWaiting();
})()));
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== V).map(x => caches.delete(x)))).then(() => clients.claim())));
// האפליקציה נפתחת מיד מהמטמון, גם כשהשרת ישן או כשאין רשת. בקשות API לא נשמרות אף פעם.
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || u.pathname.startsWith("/api/") || u.pathname === "/sw.js") return;
  if (SHELL.includes(u.pathname)) e.respondWith(caches.open(V).then(c => c.match(u.pathname)).then(r => r || fetch(e.request)));
});
