// מגיש: יעקב אשגר
"use strict";
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const TOOL = { search_law: "חיפוש בחוק (RAG)", read_section: "קריאת סעיף", guarantee_cap: "חישוב תקרת ערובות", cpi_linkage: "מדד המחירים (API של הלמ״ס)", date_info: "לוח חגים (API של Hebcal)", days_before: "חישוב תאריך" };
const LEVEL = { void: "מנוגד לחוק", attention: "כדאי לתקן", info: "לידיעה" };
let contract = "", busy = false, last = null;
const IOS = /iPhone|iPad|iPod/.test(navigator.userAgent) || navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1;
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, sleep = ms => new Promise(r => setTimeout(r, ms));

/* ---- ניווט ---- */
function route() {
  const v = ["check", "saved", "ask", "lab", "eval"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "check";
  $$("main>section").forEach(s => s.hidden = s.id !== "v-" + v);
  $$(".bar a:not(.brand)").forEach(a => a.hash === "#" + v ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if (v === "saved") saved();
  if (v === "lab" && !$("#labout").innerHTML) labTab("flow");
  if (v === "eval" && !$("#evalout").innerHTML) evaluation();
  scrollTo(0, 0);
}
addEventListener("hashchange", route);

/* השרת החינמי נרדם אחרי 15 דקות בלי שימוש, ומתעורר תוך כדקה. עד אז מסבירים ומנסים שוב. */
const WAKING = "השרת מתעורר, זה יכול לקחת עד דקה…";
function bar(text, button, label = "רענון") { const b = $("#bar"), k = $("button", b); b.hidden = !text; $("span", b).textContent = text || ""; k.hidden = !button; k.textContent = label; k.onclick = button || null; }
async function api(url, opt) {
  let r; const slow = setTimeout(() => bar(WAKING), 5000);
  try {
    for (let i = 0; ; i++) {
      try { r = await fetch(url, opt); } catch { throw new Error("אין חיבור לשרת. בדקו את האינטרנט ונסו שוב."); }
      if (r.headers.get("x-app")) break;                    // התשובה הגיעה מהאפליקציה ולא ממסך ההמתנה
      if (i > 20) throw new Error("השרת לא התעורר. נסו שוב בעוד דקה.");
      bar(WAKING); await sleep(4000);
    }
  } finally { clearTimeout(slow); if ($("#bar span").textContent === WAKING) bar(""); }
  if (!r.ok) { let d; try { d = (await r.json()).detail; } catch { } throw new Error(typeof d === "string" ? d : r.status === 422 ? "הטקסט קצר או ארוך מדי." : "משהו השתבש בשרת. נסו שוב."); }
  return r;
}
const post = (url, body) => api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

/* ---- הבניין: כל חלון הוא סעיף בחוזה ---- */
const ROOF = `<div class="roof" aria-hidden="true"><svg viewBox="0 0 92 58"><path d="M12 56 40 22h34L46 56z" fill="#24566b" stroke="#10292f" stroke-width="3" stroke-linejoin="round"/><path d="M26 39h34M52 22 24 56" stroke="#a9dcf0" stroke-width="2"/><rect x="36" y="5" width="50" height="19" rx="9.5" fill="#fff" stroke="#10292f" stroke-width="3"/><path d="M78 24v32" stroke="#10292f" stroke-width="3"/></svg><svg viewBox="0 0 50 58"><path d="M25 58V10M9 16h32M14 26h22M9 10v12M41 10v12" stroke="#10292f" stroke-width="3" fill="none" stroke-linecap="round"/></svg></div>`;
const DOOR = `<div class="door" aria-hidden="true"><svg viewBox="0 0 40 52"><path d="M20 52V30" stroke="#10292f" stroke-width="4"/><circle cx="20" cy="18" r="16" fill="#0e7a5f" stroke="#10292f" stroke-width="3"/></svg><i></i><svg viewBox="0 0 40 52"><path d="M8 36h24l-4 16H12z" fill="#ff9f45" stroke="#10292f" stroke-width="3" stroke-linejoin="round"/><path d="M20 36V14M20 26c-9 0-12-6-12-11 8 0 12 4 12 11zm0-6c0-8 5-13 13-13 0 8-5 13-13 13z" fill="#0e7a5f" stroke="#10292f" stroke-width="3" stroke-linejoin="round"/></svg></div>`;
function house(items, live) {
  const cols = items.length > 24 ? 6 : items.length > 12 ? 5 : 4;
  $("#house").innerHTML = `${ROOF}<div class="wins" style="--cols:${cols}" ${live ? "" : 'aria-hidden="true"'}>${items.map(c => live ? `<button type="button" class="win" data-c="${c.id}" aria-label="סעיף ${esc(c.label || "פתיחה")}"><b>${esc(c.label || "·")}</b></button>` : `<span class="win ${c}"></span>`).join("")}</div>${DOOR}`;
}
const words = (h, p, extra = "") => $("#words").innerHTML = `<h1 tabindex="-1">${h}</h1><p id="now" role="status">${p}</p>${extra}`;
function idle() {
  $("#scene").className = "day"; $("#report").hidden = true; $("#intake").hidden = $("#get").hidden = false; last = null; if (standalone()) $("#get").hidden = true;
  words("לפני שנכנסים לדירה, בודקים את החוזה", "מעלים חוזה שכירות, והסוכן משווה כל סעיף לחוק ומציע נוסח מתוקן.");
  house(["", "open ok", "", "", "open ok", "", "open attention", "", "", "", "open ok", "open void"]);
}

/* ---- בדיקת חוזה ---- */
const say = m => $("#msg").textContent = m || "";
function refuse(m, photo, go) {
  $("#msg").innerHTML = `<span class="stop"><b>זה לא חוזה שכירות</b>${esc(m)}${photo ? " אם צילמתם חוזה שכירות, ייתכן שהצילום לא ברור. נסו לצלם שוב, מקרוב ובאור טוב." : ""} <button type="button" class="link">זה כן חוזה שכירות, לבדוק בכל זאת</button></span>`;
  $("#msg button").onclick = go; $("#msg").scrollIntoView({ block: "center" });
}
async function take(f) {
  if (!f) return;
  const t = $("#fl"), old = t.textContent; say(""); t.textContent = "קורא את הקובץ…";
  try {
    const fd = new FormData(); fd.append("file", f);
    const r = await (await api("/api/extract", { method: "POST", body: fd })).json();
    if (r.lease === false) { $("#text").value = ""; return refuse(r.message, f.type.startsWith("image/"), () => { $("#text").value = r.text; analyze(true); }); }
    $("#text").value = r.text;
    if (f.type.startsWith("image/")) say("הטקסט נקרא מהתמונה. כדאי לעבור עליו ולתקן טעויות לפני הבדיקה. " + r.warning);
    else return analyze();
    $("#text").rows = 14; $("#text").scrollIntoView({ block: "center" });
  } catch (x) { say(x.message); } finally { t.textContent = old; $("#file").value = ""; }
}
$("#file").onchange = e => take(e.target.files[0]);
const drop = $(".drop");
drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); }; drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = e => { e.preventDefault(); drop.classList.remove("over"); take(e.dataTransfer.files[0]); };
$$("[data-sample]").forEach(b => b.onclick = async () => { try { $("#text").value = await (await api(`samples/${b.dataset.sample}.txt`)).text(); analyze(); } catch (x) { say(x.message); } });
$("#form").onsubmit = e => { e.preventDefault(); analyze(); };

async function analyze(force) {
  if (busy) return;
  const text = $("#text").value.trim();
  if (text.length < 20) return say("צריך להעלות חוזה או להדביק טקסט.");
  busy = true; say(""); contract = text;
  $("#intake").hidden = $("#get").hidden = $("#report").hidden = true; $("#scene").className = "night";
  words("הסוכן עובר מחלון לחלון", "קורא את החוזה…"); scrollTo(0, 0); $("#words h1").focus({ preventScroll: true });
  const st = { steps: {}, llm: null, critic: null };
  try {
    const r = await post("/api/analyze", { text, force: force === true }), rd = r.body.getReader(), dec = new TextDecoder(); let buf = "";
    for (; ;) {
      const { done, value } = await rd.read(); if (done) break;
      buf += dec.decode(value, { stream: true }); const lines = buf.split("\n"); buf = lines.pop();
      for (const l of lines) if (l) await onEvent(JSON.parse(l), st);
    }
    if (!st.done) throw new Error("הבדיקה נקטעה. נסו שוב.");
    last = st; await keep(text, st); report(st);
  } catch (x) { idle(); if (x.code === "not_lease") refuse(x.message, false, () => analyze(true)); else say(x.message); $("#msg").scrollIntoView({ block: "center" }); }
  busy = false;
}
const light = (id, cls) => { const w = $(`.win[data-c="${id}"]`); if (w) w.className = "win open " + cls; };
async function onEvent(e, st) {
  const now = t => { if ($("#now")) $("#now").textContent = t; };
  if (e.type === "error") throw Object.assign(new Error(e.message), { code: e.code });
  if (e.type === "start") { st.start = e; st.lab = Object.fromEntries(e.clauses.map(c => [c.id, c.label || ""])); house(e.clauses, true); now(`נמצאו ${e.clauses.length} סעיפים`); if (!calm) await sleep(500); }
  if (e.type === "skip") light(e.clause, "ok");
  if (e.type === "clause") {
    st.steps[e.clause] = e.steps; light(e.clause, "look"); now(`סעיף ${st.lab[e.clause] || "הפתיחה"}: ${e.steps.map(stepShort).join(", ")}`);
    if (!calm) await sleep(Math.min(190, 3600 / st.start.clauses.length)); light(e.clause, e.found ? "void" : "ok");
  }
  if (e.type === "llm_start") now("מודל השפה קורא את הסעיפים שנותרו…");
  if (e.type === "llm") { st.llm = e; now(e.error || `מודל השפה הפעיל ${e.steps.filter(s => s.type === "tool").length} כלים והוסיף ${e.found} ממצאים`); if (!calm) await sleep(700); }
  if (e.type === "critic") { st.critic = e; now(`הסוכן המבקר בדק ${e.checked} ממצאים ופסל ${e.dropped.length}`); if (!calm) await sleep(700); }
  if (e.type === "done") st.done = e;
}
function stepShort(s) {
  if (s.type === "think") return "חיפוש חוזר עם משוב";
  const r = s.result || {};
  if (s.tool === "search_law") return "אוחזרו " + [...new Set((r.hits || []).map(h => h.section))].slice(0, 3).map(esc).join(", ");
  return esc(TOOL[s.tool] || s.tool) + (r.ok === false ? " (לא זמין)" : "");
}
function stepLong(s) {
  if (s.type === "think") return `<li>${esc(s.text)}</li>`;
  const r = s.result || {};
  if (s.tool === "search_law") return `<li>${TOOL.search_law}: ${(r.hits || []).slice(0, 5).map(h => `${esc(h.id)} (${h.score.toFixed(2)})`).join(", ")}${(r.expanded || []).length ? `. הרחבת שאילתה: <span class="add">${r.expanded.slice(0, 8).map(esc).join(", ")}</span>` : ""}</li>`;
  return `<li>${esc(TOOL[s.tool] || s.tool)}: ${r.ok === false && r.error ? esc(r.error) : esc(Object.entries(r).filter(([k]) => k !== "ok").map(([k, v]) => `${k}=${v}`).join(", ")).slice(0, 260)}</li>`;
}

function report(st, tab) {
  const d = st.done, by = {}; d.findings.forEach(f => (by[f.clause] ??= []).push(f));
  const n = l => d.findings.filter(f => f.level === l).length, v = n("void"), a = n("attention"), ai = d.findings.filter(f => f.by === "מודל שפה").length;
  const level = id => ["void", "attention"].find(l => (by[id] || []).some(f => f.level === l)) || "ok";
  const clean = st.start.clauses.filter(c => level(c.id) === "ok").length;
  st.start.clauses.forEach(c => light(c.id, level(c.id)));
  words(v ? "עוד לא חותמים" : a ? "כמעט אפשר לחתום" : st.start.lease === false ? "המסמך לא זוהה כחוזה שכירות" : "לא נמצאו בעיות בחוזה", (v ? "יש סעיפים שמנוגדים לחוק. לחצו על חלון כדי לראות מה כתוב בו." : a ? "כדאי לתקן כמה סעיפים לפני החתימה." : "ייתכן שיש סעיפים שהמערכת לא מכירה, אז קראו שוב לפני החתימה.") + (ai ? ` מודל השפה הוסיף ${ai === 1 ? "הערה אחת" : ai + " הערות"} שכדאי לבדוק.` : ""),
    `<ul class="count"><li class="void"><b>${v}</b>מנוגדים לחוק</li><li class="attention"><b>${a}</b>כדאי לתקן</li><li class="ok"><b>${clean}</b>בלי הערות</li></ul>`);
  const S = d.summary, T = [["sum", "סיכום"], ["issues", `ממצאים (${d.findings.length})`], ["doc", "החוזה המלא"], ...(d.deadlines.length ? [["dates", "תאריכים"]] : []), ...(d.message ? [["letter", "הודעה למשכיר"]] : [])];
  $("#report").innerHTML = `<div class="pdf noprint"><div><b>${esc(st.title || S.title)}</b><span>${st.kept ? "נשמר תחת «החוזים שלי», במכשיר הזה" : "הבדיקה לא נשמרה"}</span></div><button class="btn" id="pdf">הורדת דוח PDF</button></div><div class="tabs" role="tablist">${T.map(([k, t]) => `<button role="tab" id="t-${k}" aria-controls="p-${k}">${t}</button>`).join("")}</div>
  <div class="pane" id="p-sum" role="tabpanel" aria-labelledby="t-sum">${insights(st)}</div>
  <div class="pane" id="p-issues" role="tabpanel" aria-labelledby="t-issues">${st.start.applies ? "" : `<p class="note">${esc(st.start.reason)}</p>`}${st.llm?.error ? `<p class="note">${esc(st.llm.error)}</p>` : ""}
   ${d.missing.length ? `<p class="note"><b>חסר בחוזה:</b> ${d.missing.map(esc).join(", ")}. החוק מונה את הפרטים האלה בתוספת השנייה.</p>` : ""}
   ${d.findings.map((f, i) => issue(f, i, st)).join("") || `<div class="card">אין מה לתקן לפי הבדיקות של המערכת.</div>`}
   <p class="fine">הסוכן הפעיל כלים ${d.tool_calls} פעמים, והמבקר פסל ${st.critic.dropped.length} ממצאים. ${st.llm && !st.llm.error ? `מודל השפה הפעיל ${st.llm.steps.filter(s => s.type === "tool").length} כלים והוסיף ${st.llm.found} ממצאים. ` : ""}מנוע: ${esc(st.llm?.brain || st.start.brain)}.</p></div>
  <div class="pane card" id="p-doc" role="tabpanel" aria-labelledby="t-doc">${d.topics ? `<div class="chips topics noprint"><button type="button" aria-pressed="true" data-t="">הכול</button>${[...new Set(Object.values(d.topics))].map(t => `<button type="button" aria-pressed="false" data-t="${esc(t)}">${esc(t)}</button>`).join("")}</div>` : ""}${st.start.clauses.map(c => `<div class="cl ${level(c.id)}" id="c-${c.id}" data-topic="${esc(d.topics?.[c.id])}"><span class="no">${esc(c.label || "·")}</span><p>${d.topics?.[c.id] ? `<span class="tag">${esc(d.topics[c.id])}</span>` : ""}${esc(c.text)}${(by[c.id] || []).map(f => `<br><a href="#check" data-i="${d.findings.indexOf(f)}">${esc(f.title)}</a>`).join("")}</p></div>`).join("")}</div>
  <div class="pane card" id="p-dates" role="tabpanel" aria-labelledby="t-dates"><ul class="dates">${d.deadlines.map(x => { const [y, m, dd] = x.date.split("-"); return `<li><div class="leaf"><i>${["ינו׳", "פבר׳", "מרץ", "אפר׳", "מאי", "יוני", "יולי", "אוג׳", "ספט׳", "אוק׳", "נוב׳", "דצמ׳"][m - 1]}</i><b>${+dd}</b><span>${y}</span></div><div><b>${esc(x.title)}</b><br><span class="fine">${esc(x.note)}</span></div></li>`; }).join("")}</ul><button class="btn noprint" id="ics">הוספה ליומן</button></div>
  <div class="pane card" id="p-letter" role="tabpanel" aria-labelledby="t-letter"><pre id="letter">${esc(d.message)}</pre><button class="btn noprint" id="copy">העתקת ההודעה</button></div>
  <div class="row noprint"><button class="btn" id="again">בדיקת חוזה אחר</button><a class="btn alt" href="#ask">שאלה על החוזה</a><button class="btn alt" id="print">הדפסה</button></div>`;
  $("#report").hidden = false; $("#words h1").focus({ preventScroll: true });
  const open = k => { T.forEach(([x]) => { $("#t-" + x).setAttribute("aria-selected", x === k); }); $$("#report .pane").forEach(p => p.hidden = p.id !== "p-" + k); };
  const jump = el => { el.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" }); el.classList.add("flash"); setTimeout(() => el.classList.remove("flash"), 1700); };
  T.forEach(([k]) => $("#t-" + k).onclick = () => open(k)); open(tab || "sum");
  $("#pdf").onclick = e => pdf(st, e.target);
  $("#p-sum").onclick = e => { const b = e.target.closest("[data-f]"); if (b) { open("issues"); jump($("#f-" + b.dataset.f)); } };
  $("#house").onclick = e => { const w = e.target.closest("[data-c]"); if (!w || busy) return; const i = d.findings.findIndex(f => f.clause == w.dataset.c); if (i >= 0) { open("issues"); jump($("#f-" + i)); } else { open("doc"); only(""); jump($("#c-" + w.dataset.c)); } };
  const only = t => { $$("#p-doc .topics button").forEach(b => b.setAttribute("aria-pressed", b.dataset.t === t)); $$("#p-doc .cl").forEach(c => c.hidden = !!t && c.dataset.topic !== t); };
  $("#p-doc").onclick = e => { if (e.target.dataset.t !== undefined) return only(e.target.dataset.t); if (e.target.dataset.i) { e.preventDefault(); open("issues"); jump($("#f-" + e.target.dataset.i)); } };
  $("#p-issues").onclick = e => { if (e.target.dataset.fix) copy(d.findings[e.target.dataset.fix].fix, e.target); };
  $("#again").onclick = () => { if (fresh) return location.reload(); $("#text").value = ""; $("#text").rows = 5; idle(); scrollTo(0, 0); };
  $("#print").onclick = () => { $$("#report details").forEach(x => x.open = true); print(); };
  $("#copy").onclick = e => copy(d.message, e.target); $("#ics").onclick = () => ics(d.deadlines);
}
const lines = (xs, cls) => `<ul class="${cls}">${xs.map(x => `<li>${esc(x)}</li>`).join("")}</ul>`;
function insights(st) {
  const d = st.done, S = d.summary, lab = id => st.start.clauses.find(c => c.id === id)?.label || "·";
  const bad = d.findings.map((f, i) => [f, i]).filter(([f]) => f.level !== "info");
  return `<div class="twobox"><section class="card yes"><h2>מה לעשות</h2>${lines(S.do, "tick")}</section><section class="card nope"><h2>מה לא לעשות</h2>${lines(S.dont, "cross")}</section></div>
  <section class="card"><h2>מה לא תקין</h2>${bad.length ? `<ul class="rows">${bad.map(([f, i]) => `<li><button type="button" data-f="${i}"><span class="no ${f.level}">${esc(lab(f.clause))}</span><span>${esc(f.title)}<small>${LEVEL[f.level]}</small></span></button></li>`).join("")}</ul>` : "<p>לא נמצאו סעיפים שצריך לתקן.</p>"}</section>
  <section class="card"><h2>מה נבדק ונמצא תקין</h2>${S.verified.length ? `<ul class="rows">${S.verified.map(v => `<li><span class="no ok">${esc(v.label || "·")}</span><span>${esc(v.text)}</span></li>`).join("")}</ul>` : "<p>אין בחוזה הזה סעיף שהמערכת יכולה לאשר בוודאות.</p>"}
  ${(d.absent || []).length ? `<p class="note"><b>לא מצאתי בחוזה סעיף על:</b> ${d.absent.map(esc).join(", ")}. כדאי להוסיף. הזיהוי אוטומטי, אז בדקו קודם שזה באמת חסר.</p>` : ""}
  ${S.quiet.length ? `<p class="fine"><b>בלי הערות:</b> ${S.quiet.map(q => `סעיף ${esc(q.label)} (${esc(q.text)})`).join(", ")}. לא נמצאה בהם בעיה, אבל זה לא אישור שהם תקינים.</p>` : ""}</section>`;
}
async function pdf(st, b) {
  const old = b.textContent, d = st.done, s = st.start; b.disabled = true; b.textContent = "מכין את הדוח…";
  try {
    const title = (st.title || d.summary.title).slice(0, 120), at = new Date(st.at || Date.now()), day = `${at.getFullYear()}-${String(at.getMonth() + 1).padStart(2, "0")}-${String(at.getDate()).padStart(2, "0")}`;
    const r = await post("/api/report", { title, date: day, reason: s.applies ? "" : s.reason, clauses: s.clauses, facts: s.facts, findings: d.findings, missing: d.missing, deadlines: d.deadlines, message: d.message, summary: d.summary });
    const name = `דוח ${title}`.replace(/[^\p{L}\d ._-]/gu, "") + ".pdf", file = new File([await r.blob()], name, { type: "application/pdf" });
    const save = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(file); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60e3); };
    if (IOS && navigator.canShare?.({ files: [file] })) {          // באייפון ההורדה היא דרך חלון השיתוף, והוא נפתח רק בלחיצה
      const share = () => navigator.share({ files: [file] }).then(() => bar("")).catch(x => x.name === "AbortError" ? bar("") : bar("הדוח מוכן.", share, "שמירה או שיתוף"));
      await share();
    } else save();
  } catch (x) { bar(x.message, () => bar(""), "סגירה"); } finally { b.disabled = false; b.textContent = old; }
}

/* ---- מחסן החוזים: IndexedDB במכשיר בלבד, כי בחוזה יש פרטים אישיים ---- */
const db = () => new Promise((ok, no) => { const r = indexedDB.open("clean-lease", 1); r.onupgradeneeded = () => r.result.createObjectStore("leases", { keyPath: "id" }); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
async function store(mode, f) { const d = await db(); try { return await new Promise((ok, no) => { const t = d.transaction("leases", mode), q = f(t.objectStore("leases")); t.oncomplete = () => ok(q.result); t.onerror = t.onabort = () => no(t.error); }); } finally { d.close(); } }
const all = () => store("readonly", s => s.getAll());
async function keep(text, st) {
  st.at = Date.now(); st.title = st.done.summary.title; st.kept = false;
  if (!$("#keep").checked) return;
  try {
    const was = (await all()).find(x => x.text === text);             // אותו חוזה שנבדק שוב מתעדכן ולא מוכפל
    if (was) st.title = was.st.title;
    st.id = was?.id || crypto.randomUUID?.() || String(st.at); st.kept = true;
    await store("readwrite", s => s.put({ id: st.id, text, st })); navigator.storage?.persist?.();
  } catch { st.kept = false; }
}
const count = (st, l) => st.done.findings.filter(f => f.level === l).length;
async function saved() {
  const o = $("#list"); let xs; try { xs = (await all()).sort((a, b) => b.st.at - a.st.at); } catch { o.innerHTML = `<p class="note">הדפדפן לא מאפשר שמירה במכשיר, למשל בגלישה פרטית.</p>`; $("#findbox").hidden = true; return; }
  $("#findbox").hidden = xs.length < 2; const q = $("#find").value.trim();
  const hit = xs.filter(x => xs.length < 2 || !q || (x.st.title + " " + x.text).includes(q));
  o.innerHTML = hit.map(({ id, st }) => { const v = count(st, "void"), a = count(st, "attention"); return `<article class="card lease" data-id="${esc(id)}"><div class="hd"><span class="no ${v ? "void" : a ? "attention" : "ok"}" aria-hidden="true">${v || a || "✓"}</span><div><h2>${esc(st.title)}</h2><p class="fine">נבדק ב־${new Date(st.at).toLocaleDateString("he-IL")} · ${v || a ? [v && `${v} מנוגדים לחוק`, a && `${a} כדאי לתקן`].filter(Boolean).join(" · ") : "לא נמצאו בעיות"}</p></div></div><div class="row"><button class="btn" data-do="open">פתיחה</button><button class="btn alt" data-do="pdf">PDF</button><button class="link" data-do="name">שינוי שם</button><button class="link" data-do="del">מחיקה</button></div></article>`; }).join("")
    || `<div class="card">${xs.length ? "לא נמצא חוזה מתאים." : `עוד לא נבדקו חוזים במכשיר הזה. <a href="#check">בדיקת חוזה</a>`}</div>`;
  o.onclick = async e => {
    const k = e.target.dataset.do; if (!k) return; const card = e.target.closest("[data-id]"), x = xs.find(y => y.id === card.dataset.id);
    if (k === "open") show(x);
    if (k === "pdf") pdf(x.st, e.target);
    if (k === "name") { const h = $("h2", card); h.innerHTML = `<input class="rename" maxlength="80" aria-label="שם החוזה">`; const i = $("input", h); i.value = x.st.title; i.focus(); i.select(); let gone = false;
      const end = async ok => { if (gone) return; gone = true; if (ok && i.value.trim()) { x.st.title = i.value.trim(); await store("readwrite", s => s.put(x)); if (last?.id === x.id) last.title = x.st.title; } saved(); };
      i.onkeydown = v => { if (v.key === "Enter") end(true); if (v.key === "Escape") end(false); }; i.onblur = () => end(true); }
    if (k === "del") { await store("readwrite", s => s.delete(x.id)); saved(); bar("החוזה נמחק מהמכשיר.", async () => { bar(""); await store("readwrite", s => s.put(x)); saved(); }, "ביטול"); setTimeout(() => $("#bar span").textContent.startsWith("החוזה נמחק") && bar(""), 8000); }
  };
}
$("#find").oninput = saved;
function show(x) {
  if (busy) return;
  last = x.st; contract = x.text; $("#intake").hidden = $("#get").hidden = true; $("#scene").className = "night";
  house(x.st.start.clauses, true); location.hash = "#check"; report(x.st); scrollTo(0, 0);
}
async function copy(t, b) { const old = b.textContent; try { await navigator.clipboard.writeText(t); b.textContent = "הועתק"; } catch { b.textContent = "לא הצלחתי להעתיק, סמנו ידנית"; } setTimeout(() => b.textContent = old, 2000); }
function issue(f, i, st) {
  const c = st.start.clauses.find(x => x.id === f.clause), steps = st.steps[f.clause];
  return `<article class="card issue ${f.level}" id="f-${i}"><div class="hd"><span class="no">${esc(c.label || "·")}</span><div><span class="kind">${f.by === "מודל שפה" ? "הערה של מודל השפה, כדאי לבדוק" : LEVEL[f.level]}</span><h3>${esc(f.title)}</h3></div></div><div class="bd"><p>${esc(f.why)}</p>
  <div class="swap"><div><b>כתוב בחוזה</b>${esc(c.text)}</div>${f.fix ? `<div class="new"><b>כדאי לכתוב</b>${esc(f.fix)}<br><button type="button" class="copy noprint" data-fix="${i}">העתקת הנוסח</button></div>` : ""}</div>
  <details class="more"><summary>מה כתוב בחוק (סעיף ${esc(f.section)})</summary><p class="q">${esc(f.quote)}</p></details>
  ${steps ? `<details class="more noprint"><summary>איך הסוכן הגיע לזה</summary><ul>${steps.map(stepLong).join("")}<li>זוהה על ידי ${esc(f.by)}, ואומת מול המקור${f.critic.length ? `. המבקר העיר: ${f.critic.map(esc).join(". ")}` : ""}</li></ul></details>` : ""}</div></article>`;
}
function ics(items) {
  const f = s => s.replace(/[\\;,]/g, "\\$&").replace(/\n/g, "\\n"), z = new Date().toISOString().replace(/[-:]|\.\d+/g, "");
  const next = d => { const x = new Date(d + "T12:00:00Z"); x.setUTCDate(x.getUTCDate() + 1); return x.toISOString().slice(0, 10).replace(/-/g, ""); };
  const t = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//clean-lease//he", ...items.flatMap((x, i) => ["BEGIN:VEVENT", `UID:${z}-${i}@clean-lease`, `DTSTAMP:${z}`, `DTSTART;VALUE=DATE:${x.act_by.replace(/-/g, "")}`, `DTEND;VALUE=DATE:${next(x.act_by)}`, `SUMMARY:${f(x.title)}`, `DESCRIPTION:${f(x.note)}`, "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:תזכורת", "TRIGGER:-P7D", "END:VALARM", "END:VEVENT"]), "END:VCALENDAR"].join("\r\n");
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([t], { type: "text/calendar" })); a.download = "lease-dates.ics"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/* ---- שאלות ---- */
$("#qs").innerHTML = ["כמה פיקדון מותר לבקש?", "מי מתקן את המזגן?", "מתי צריך להודיע על האופציה?", "כמה 5000 ש״ח מ־2024 שווים היום לפי המדד?"].map(q => `<button type="button">${q}</button>`).join("");
$("#qs").onclick = e => { if (e.target.tagName === "BUTTON") { $("#q").value = e.target.textContent; askQ(); } };
$("#qform").onsubmit = e => { e.preventDefault(); askQ(); };
const MARKS = "marks";                                             // הסימונים נשמרים במכשיר ונשלחים עם השאלה הבאה
const marks = () => { try { return JSON.parse(localStorage.getItem(MARKS)) || []; } catch { return []; } };
const didYou = (s, act) => s ? `<p class="note">האם התכוונתם ל<button type="button" class="link" data-act="${act}" data-t="${esc(s.text)}">${esc(s.text)}</button>?</p>` : "";
async function askQ() {
  const q = $("#q").value.trim(); if (q.length < 2) return;
  const box = document.createElement("article"), me = `<p class="me">${esc(q)}</p>`; box.innerHTML = me + `<div class="card it">מחפש…</div>`; $("#answers").prepend(box); $("#q").value = "";
  try {
    const r = await (await post("/api/ask", { question: q, contract, marks: marks() })).json();
    box.innerHTML = `${me}<div class="card it">${didYou(r.suggest, "again")}<pre>${esc(r.answer)}</pre>${r.sources.map(h => `<details class="more"><summary>סעיף ${esc(h.id)}: ${esc(h.title)}</summary><p>${esc(h.text)}</p></details>`).join("")}
    ${r.sources.length ? `<div class="vote"><span>המקור הזה עזר?</span><button type="button" data-act="mark" data-good="1">עזר לי</button><button type="button" data-act="mark">לא עזר</button></div>` : ""}
    ${(r.similar || []).length ? `<details class="more"><summary>סעיפים דומים</summary><ul>${r.similar.map(h => `<li>סעיף ${esc(h.section)}: ${esc(h.title)}</li>`).join("")}</ul></details>` : ""}
    ${r.contract.length ? `<details class="more"><summary>מהחוזה שלך</summary>${r.contract.map(h => `<p>${esc(h.text)}</p>`).join("")}</details>` : ""}<details class="more"><summary>מהלך הסוכן (${esc(r.brain)})</summary><ul>${r.steps.map(stepLong).join("")}</ul></details></div>`;
    box.onclick = e => {
      const b = e.target.closest("[data-act]"); if (!b) return;
      if (b.dataset.act === "again") { $("#q").value = b.dataset.t; return askQ(); }
      const id = r.sources[0].id, good = !!b.dataset.good, keep = marks().filter(m => !(m.q === q && m.id === id));
      try { localStorage.setItem(MARKS, JSON.stringify([...keep, { q, id, good }].slice(-40))); $(".vote", box).textContent = good ? "תודה. בשאלות דומות הסעיף הזה יעלה בדירוג." : "תודה. בשאלות דומות הסעיף הזה ירד בדירוג."; } catch { $(".vote", box).textContent = "הדפדפן לא מאפשר שמירה במכשיר."; }
    };
  } catch (x) { box.innerHTML = `${me}<div class="card it">${esc(x.message)}</div>`; }
}
const Ear = window.SpeechRecognition || window.webkitSpeechRecognition;
if (Ear) {
  const mic = $("#mic"), told = t => { const h = $("#heard"); h.hidden = !t; h.textContent = t; }; let ear = null; mic.hidden = false;
  mic.onclick = () => {
    if (ear) return ear.stop();
    ear = new Ear(); ear.lang = "he-IL"; ear.interimResults = true; let ok = false;
    ear.onresult = e => { $("#q").value = [...e.results].map(r => r[0].transcript).join(" "); ok = e.results[e.results.length - 1].isFinal; };
    ear.onerror = e => told(e.error === "not-allowed" ? "אין הרשאה למיקרופון." : "לא הצלחתי לשמוע. נסו שוב.");
    ear.onend = () => { ear = null; mic.classList.remove("on"); if (ok) { told(""); askQ(); } };
    told("מקשיב… את הדיבור מתמלל הדפדפן, ולא השרת של חוזה נקי."); mic.classList.add("on"); ear.start();
  };
}

/* ---- מעבדת אחזור ---- */
const MODEL = { full: "המערכת", dense: "Word2Vec", ngram: "תלת־אות", bm25: "BM25", ql: "מודל שפה", tfidf: "TF-IDF", lsa: "LSA" };
const PART = [["אותיות", ["ngram"], "s1"], ["משמעות", ["maxsim", "meaning"], "s2"], ["מילים", ["bm25", "ql", "lsa", "coverage"], "s5"], ["כותרת", ["title"], "s3"], ["מרכזיות בחוק", ["special", "pagerank"], "s4"]];
const FEATURE = { ngram: "BM25 על תלת־אותיות", meaning: "דמיון וקטורי אחרי כוונון עדין", maxsim: "המילה הקרובה ביותר (MaxSim)", title: "התאמה לכותרת", pagerank: "PageRank", bm25: "BM25", ql: "מודל שפה", lsa: "LSA", coverage: "כיסוי מונחים", special: "פרק הדירות למגורים" };
const bm = { k1: 1.4, b: 0.6 };
$("#lform").onsubmit = e => { e.preventDefault(); lab(); };
const labData = () => api(`/api/lab?q=${encodeURIComponent($("#lq").value.trim())}&k1=${bm.k1}&b=${bm.b}`).then(r => r.json());
const table = (head, rows, cls = () => "") => `<div class="card scroll"><table><thead><tr>${head.map((h, i) => `<th class="${i ? "num" : ""}">${h}`).join("")}</thead><tbody>${rows.map((r, j) => `<tr class="${cls(j)}">${r.map((c, i) => `<td class="${i ? "num" : ""}">${c}`).join("")}`).join("")}</tbody></table></div>`;
const step = (n, h, p, body) => `<section class="step"><h2><span class="no">${n}</span>${h}</h2><p class="lead">${p}</p>${body}</section>`;
async function lab() {
  const o = $("#labout"); o.innerHTML = `<p>מחפש…</p>`;
  let r; try { r = await labData(); } catch (x) { o.innerHTML = `<p class="note">${esc(x.message)}</p>`; return; }
  const M = Object.keys(MODEL), full = r.models.full, max = full[0]?.score || 1, own = r.terms.filter(t => !t.added), added = r.terms.filter(t => t.added);
  if (!full.length) { o.innerHTML = `<p class="note">לא נמצא שום מונח מהשאלה בחוק. נסו ניסוח אחר.</p>`; return; }
  o.innerHTML = `<p class="note"><b>התשובה שנבחרה:</b> סעיף ${esc(full[0].id)}, ${esc(full[0].title)}</p>
  ${didYou(r.suggest, "lab")}
  ${step(1, "מפרקים את השאלה למונחים", "מנרמלים, מסירים מילות עצירה וגוזרים. לשאלה מצטרפות מילים נרדפות מלשון החוק.", `<div class="card"><p class="terms">${own.map(t => `<span>${esc(t.term)}</span>`).join("")}${added.map(t => `<span class="new">+ ${esc(t.term)}</span>`).join("")}</p><p class="fine">בירוק: הרחבת שאילתה. תלת־אותיות של השאלה: ${r.grams.map(esc).join(" · ")}</p></div>`)}
  ${step(2, "מחפשים באינדקס ההפוך", `לכל מונח שמורה רשימת הקטעים שבהם הוא מופיע. מונח נדיר (df נמוך) מקבל idf גבוה, ולכן משפיע יותר. ${r.index.chunks} קטעים, ${r.index.vocab} מונחים.`,
    `<div class="card scroll"><table><thead><tr><th>מונח<th class="num">משקל<th class="num">df<th class="num">idf<th>רשימת מופעים (קטע×תדירות)</thead><tbody>${r.terms.slice(0, 14).map(t => `<tr><td class="${t.added ? "add" : ""}">${esc(t.term)}<td class="num">${t.weight}<td class="num">${t.df}<td class="num">${t.idf}<td>${t.postings.map(p => `${esc(p[0])}×${p[1]}`).join(", ") || "לא מופיע באינדקס"}`).join("")}</tbody></table></div>`)}
  ${step(3, "חמישה מנועים מדרגים", "Word2Vec מחפש לפי משמעות, גם בלי מילה משותפת. תלת־אות עמיד לתחיליות ולשגיאות כתיב. האחרים משווים מילים או נושאים. המספר הוא המקום שכל מנוע נתן לסעיף.",
    table(["סעיף", "Word2Vec", "תלת־אות", "BM25", "מודל שפה", "LSA"], full.map(h => [`<b>${esc(h.id)}</b>`, ...["dense", "ngram", "bm25", "ql", "lsa"].map(m => h.ranks[m] === 1 ? '<span class="first">1</span>' : h.ranks[m] || "–")])))}
  ${step(4, "המדרג הנלמד מחליט", "המשקל של כל מאפיין לא נקבע ביד. הוא נלמד מ־50 שאלות מתויגות, ומשקל אפס אומר שהמאפיין לא הוסיף מידע מעבר לאחרים.",
    `<div class="card"><p class="legend">${PART.map(([n, , c]) => `<span><i class="${c}"></i>${n}</span>`).join("")}</p>${full.map(h => `<div class="stack"><span><b>${esc(h.id)}</b> ${esc(h.title)}<b>${h.score.toFixed(2)}</b></span><div>${PART.map(([n, ks, c]) => { const v = ks.reduce((a, k) => a + Math.max(0, h.parts[k]), 0); return v > 0.004 ? `<i class="${c}" style="width:${v / max * 92}%" title="${n}: ${v.toFixed(2)}"></i>` : ""; }).join("")}</div></div>`).join("")}</div>
    <details class="more"><summary>המשקלים שנלמדו</summary>${table(["מאפיין", "משקל"], Object.entries(r.weights).sort((a, b) => b[1] - a[1]).map(([k, v]) => [FEATURE[k], v.toFixed(2)]))}</details>`)}
  <h2>נסו בעצמכם: הפרמטרים של BM25</h2><p class="lead">k1 קובע כמה חזרה על מילה מוסיפה לציון. b קובע כמה קטע ארוך נענש.</p>
  <div class="card"><label>k1 = <output id="ok1">${bm.k1}</output><input type="range" id="k1" min="0" max="3" step="0.1" value="${bm.k1}"></label><label>b = <output id="ob">${bm.b}</output><input type="range" id="b" min="0" max="1" step="0.05" value="${bm.b}"></label><div id="bmout" aria-live="polite"></div></div>
  <h2>השוו בין המודלים</h2><p class="lead">סמנו מה רלוונטי, והמדדים יחושבו לכל המודלים.</p><div class="tabs">${M.map(k => `<button data-m="${k}" aria-pressed="${k === "full"}">${MODEL[k]}</button>`).join("")}</div><div id="judge" aria-live="polite"></div><div id="hits"></div>`;
  $$("[data-act=lab]", o).forEach(b => b.onclick = () => { $("#lq").value = b.dataset.t; lab(); });
  const rel = new Set(), sec = m => [...new Set(r.models[m].map(h => h.section))], base = r.models.bm25.map(h => h.id);
  const draw = hits => { const top = hits[0]?.score || 1; $("#bmout").innerHTML = hits.slice(0, 5).map((h, i) => { const was = base.indexOf(h.id), d = was < 0 ? "חדש" : was === i ? "" : was > i ? "עלה" : "ירד"; return `<div class="stack"><span><b>${i + 1}. ${esc(h.id)}</b> ${esc(h.title)} <em>${d}</em><b>${h.score.toFixed(2)}</b></span><div><i class="s1" style="width:${h.score / top * 100}%"></i></div></div>`; }).join("") || "אין תוצאות."; };
  draw(r.models.bm25); let t;
  ["k1", "b"].forEach(k => $("#" + k).oninput = e => { bm[k] = +e.target.value; $("#o" + k).textContent = bm[k]; clearTimeout(t); t = setTimeout(async () => { try { draw((await labData()).models.bm25); } catch (x) { $("#bmout").textContent = x.message; } }, 200); });
  const show = m => { const top = r.models[m][0]?.score || 1; $("#hits").innerHTML = r.models[m].map((h, i) => `<div class="card hit"><h3>${i + 1}. ${esc(h.title)} <span class="fine">${esc(h.id)}</span></h3><div class="meter"><i style="width:${Math.max(3, h.score / top * 100)}%"></i></div><p>${esc(h.text.slice(0, 210))}${h.text.length > 210 ? "…" : ""}</p><p class="fine">ציון ${h.score}. תרומת מונחים ב־BM25: ${h.terms.map(t => `${esc(t.term)} ${t.score}`).join(", ") || "אין מונח משותף"}</p><label><input type="checkbox" value="${esc(h.section)}" ${rel.has(h.section) ? "checked" : ""}>רלוונטי לשאלה</label></div>`).join("") || `<div class="card">אין תוצאות.</div>`; };
  show("full");
  $(".tabs", o).onclick = e => { const m = e.target.dataset.m; if (m) { $$(".tabs button", o).forEach(b => b.setAttribute("aria-pressed", b === e.target)); show(m); } };
  $("#hits").onchange = async e => {
    rel[e.target.checked ? "add" : "delete"](e.target.value); $$("#hits input").forEach(i => i.checked = rel.has(i.value));
    if (!rel.size) { $("#judge").innerHTML = ""; return; }
    try {
      const ms = await Promise.all(M.map(async m => [m, await (await post("/api/metrics", { ranked: sec(m), relevant: [...rel] })).json()]));
      $("#judge").innerHTML = table(["מודל", ...Object.keys(ms[0][1])], ms.map(([m, v]) => [MODEL[m], ...Object.values(v).map(x => x.toFixed(2))]), j => ms[j][0] === "full" ? "sys" : "") + `<button type="button" class="btn alt" id="refine">חיפוש חוזר לפי הסימונים (Rocchio)</button><div id="refined"></div>`;
      $("#refine").onclick = async () => {
        const good = r.models.full.filter(h => rel.has(h.section)).map(h => h.id), last = r.models.full.map(h => rel.has(h.section)).lastIndexOf(true), bad = r.models.full.slice(0, last + 1).filter(h => !rel.has(h.section)).map(h => h.id);
        try { const n = await (await post("/api/refine", { q: $("#lq").value.trim(), good, bad })).json(); $("#refined").innerHTML = `<div class="card"><p class="terms">${n.added.map(t => `<span class="new">+ ${esc(t)}</span>`).join("")}</p><ol>${n.hits.map(h => `<li><b>${esc(h.id)}</b> ${esc(h.title)}</li>`).join("")}</ol><p class="fine">השאילתה זזה לכיוון הסעיפים שסומנו, והתרחקה מאלה שהופיעו מעליהם ולא סומנו.</p></div>`; } catch (x) { $("#refined").innerHTML = `<p class="note">${esc(x.message)}</p>`; }
      };
    } catch (x) { $("#judge").innerHTML = `<p class="note">${esc(x.message)}</p>`; }
  };
}
/* לשוניות המעבדה */
function labTab(k) {
  $$("#labtabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.l === k)); $$("#v-lab>[role=tabpanel]").forEach(p => p.hidden = p.id !== "l-" + k);
  if (k === "flow" && !$("#labout").innerHTML) lab();
  if (k === "bool" && !$("#boolout").innerHTML) bool();
  if ((k === "map" || k === "lang") && !$("#l-" + k).innerHTML) atlas(k);
  if (k === "course") $("#l-course").innerHTML = `<p class="lead">כל מושג, ואיפה הוא מופיע באפליקציה ובקוד.</p>${CONCEPTS.map(([h, xs]) => `<h2>${h}</h2><div class="card">${xs.map(([a, b]) => `<details class="more"><summary>${a}</summary><p>${b}</p></details>`).join("")}</div>`).join("")}`;
}
$("#labtabs").onclick = e => { if (e.target.dataset.l) labTab(e.target.dataset.l); };
$("#bs").innerHTML = ['"שכירות משנה"', "תיקון לא פגם", "ערוב*", "(ביטוח או מסים) וגם שוכר"].map(q => `<button type="button">${esc(q)}</button>`).join("");
$("#bs").onclick = e => { if (e.target.tagName === "BUTTON") { $("#bq").value = e.target.textContent; bool(); } };
$("#bform").onsubmit = e => { e.preventDefault(); bool(); };
async function bool() {
  const o = $("#boolout"); let r; try { r = await (await api("/api/boolean?q=" + encodeURIComponent($("#bq").value.trim()))).json(); } catch (x) { o.innerHTML = `<p class="note">${esc(x.message)}</p>`; return; }
  o.innerHTML = `<p class="note"><b>${r.hits.length} מתוך ${r.total} קטעים</b> מקיימים את הביטוי.</p><details class="more"><summary>איך זה חושב</summary><ol>${r.steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol></details>${r.hits.slice(0, 20).map(h => `<div class="card hit"><h3>${esc(h.title)} <span class="fine">${esc(h.id)}</span></h3><p>${esc(h.text.slice(0, 210))}${h.text.length > 210 ? "…" : ""}</p></div>`).join("")}`;
}
let world = null;
const HUE = ["#0e7a5f", "#c2600a", "#24566b", "#b3261e", "#7a5a00", "#5b4a9c", "#2f6fb0", "#8a3d6b"];
async function atlas(k) {
  const o = $("#l-" + k); o.innerHTML = "<p>טוען…</p>"; try { world ??= await (await api("/api/atlas")).json(); } catch (x) { o.innerHTML = `<p class="note">${esc(x.message)}</p>`; return; }
  if (k === "lang") return language(o);
  const W = 360, H = 380, at = s => [26 + s.x * (W - 52), 26 + (1 - s.y) * (H - 52)], by = Object.fromEntries(world.sections.map(s => [s.id, s])), top = Math.max(...world.sections.map(s => s.rank)), size = s => 8 + 9 * Math.sqrt(s.rank / top), num = Object.fromEntries(world.groups.map((g, i) => [g.id, i]));
  o.innerHTML = `<p class="lead">כל עיגול הוא סעיף. סעיפים עם משמעות קרובה נמצאים קרוב, והמספר הוא האשכול (k-means). עיגול גדול הוא סעיף מרכזי יותר לפי PageRank, וקו הוא הפניה מסעיף לסעיף. לחצו על עיגול.</p>
  <div class="card"><svg class="pr atlas" viewBox="0 0 ${W} ${H}" role="group" aria-label="מפת סעיפי החוק">${Object.entries(world.links).flatMap(([a, xs]) => xs.map(b => { const [p, q] = [at(by[a]), at(by[b])]; return `<path class="ref" data-a="${esc(a)}" data-b="${esc(b)}" d="M${p}L${q}"/>`; })).join("")}
  ${[...world.sections].sort((a, b) => b.rank - a.rank).map(s => { const [x, y] = at(s); return `<g class="node" tabindex="0" role="button" data-s="${esc(s.id)}" aria-label="סעיף ${esc(s.id)}: ${esc(s.title)}"><circle cx="${x}" cy="${y}" r="15" fill="transparent"/><circle cx="${x}" cy="${y}" r="${size(s)}" fill="${HUE[num[s.group]]}" stroke="#fff" stroke-width="2"/><text x="${x}" y="${y + 4}" text-anchor="middle">${num[s.group] + 1}</text></g>`; }).join("")}</svg><div id="node" aria-live="polite"></div></div>
  <h2>האשכולות</h2><p class="lead">האלגוריתם לא קיבל שמות. השם כאן הוא כותרת הסעיף הקרוב ביותר למרכז האשכול.</p><div class="card">${world.groups.map((g, i) => `<details class="more"><summary><span><i class="dot" style="background:${HUE[i]}">${i + 1}</i> ${esc(g.name)} (${g.size})</span></summary><ul>${world.sections.filter(s => s.group === g.id).map(s => `<li>${esc(s.id)}: ${esc(s.title)}</li>`).join("")}</ul></details>`).join("")}<p class="fine">${world.k} אשכולות נבחרו לפי מדד Silhouette (${world.silhouette[world.k].toFixed(2)}). זה ערך נמוך: סעיפי החוק חופפים בנושאים, והחלוקה היא כיוון כללי בלבד.</p></div>
  <h2>הסעיפים המרכזיים</h2><p class="lead">PageRank על ${Object.values(world.links).flat().length} הפניות בין הסעיפים. התכנס אחרי ${world.rounds} סיבובים.</p>${table(["סעיף", "PageRank", "הפניות אליו"], [...world.sections].sort((a, b) => b.rank - a.rank).slice(0, 8).map(s => [`<b>${esc(s.id)}</b> ${esc(s.title)}`, s.rank.toFixed(3), s.cited]))}`;
  const pick = id => { const s = by[id]; $$(".node", o).forEach(n => n.classList.toggle("on", n.dataset.s === id)); $$(".ref", o).forEach(p => p.classList.toggle("on", p.dataset.a === id || p.dataset.b === id));
    $("#node").innerHTML = `<h3>${esc(s.id)}: ${esc(s.title)}</h3><p>${s.cited ? `${s.cited === 1 ? "סעיף אחד מפנה" : s.cited + " סעיפים מפנים"} אליו. ` : ""}${world.links[id]?.length ? `מפנה ל־${world.links[id].map(esc).join(", ")}. ` : ""}<br><b>הכי דומים לו:</b> ${s.similar.map(x => `${esc(x.section)} (${x.score})`).join(", ")}</p>`; };
  $("svg", o).onclick = e => { const n = e.target.closest(".node"); if (n) pick(n.dataset.s); }; $("svg", o).onkeydown = e => { const n = e.target.closest(".node"); if (n && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); pick(n.dataset.s); } };
  pick(world.sections.reduce((a, b) => a.rank > b.rank ? a : b).id);
}
function language(o) {
  const z = world.zipf, W = 340, H = 230, L = 40, lx = r => L + Math.log10(r) / 4 * (W - L - 26), hi = Math.log10(z.points[0][1]), lo = Math.floor(Math.log10(z.points.at(-1)[1])), ly = c => 12 + (hi - Math.log10(c)) / (hi - lo) * (H - 46);
  o.innerHTML = `<h2>חוק Zipf</h2><p class="lead">בעברית, כמו בכל שפה, מעט מילים מופיעות המון, והרוב כמעט לא מופיעות. לכן מסירים מילות עצירה, ולכן למילה נדירה יש idf גבוה.</p>
  <div class="card"><svg class="pr" viewBox="0 0 ${W} ${H}" role="img" aria-label="שכיחות מול דירוג, בסולם לוגריתמי. השיפוע ${z.slope}">${[1, 10, 100, 1000, 10000].map(r => `<path class="grid" d="M${lx(r)} 12V${H - 34}"/><text x="${lx(r)}" y="${H - 18}" text-anchor="middle">${r.toLocaleString()}</text>`).join("")}${Array.from({ length: Math.floor(hi) - lo + 1 }, (_, i) => lo + i).map(p => `<path class="grid" d="M${L} ${ly(10 ** p)}H${W - 14}"/><text x="${L - 5}" y="${ly(10 ** p) + 4}" text-anchor="end">10^${p}</text>`).join("")}<polyline points="${z.points.map(([r, c]) => `${lx(r)},${ly(c)}`).join(" ")}" fill="none" stroke="#0e7a5f" stroke-width="2"/>${z.points.map(([r, c]) => `<circle cx="${lx(r)}" cy="${ly(c)}" r="4" fill="#0e7a5f" stroke="#fff" stroke-width="2"><title>מקום ${r}: ${c.toLocaleString()} הופעות</title></circle>`).join("")}</svg>
  <p class="fine">ציר רוחב: מקום המילה לפי שכיחות. ציר גובה: מספר הופעות משוקלל, מתוך הטקסטים שעליהם אומן המודל. השיפוע הוא ${z.slope}, ולפי Zipf הוא אמור להיות קרוב ל־‎-1. הנפוצות ביותר: ${z.top.map(esc).join(", ")}.</p></div>
  <h2>מילים קרובות</h2><p class="lead">מודל Word2Vec שאומן במיוחד לפרויקט על כ־14.5 מיליון מילים בעברית. מילים שמופיעות בסביבה דומה מקבלות וקטורים קרובים.</p>
  <form id="nform"><label for="nq" class="vh">מילה</label><div class="ask"><input id="nq" maxlength="30" autocomplete="off" value="משכיר"><button class="btn">חיפוש</button></div></form><div id="nout" aria-live="polite"></div>
  <h2>תיקון שגיאות כתיב</h2><p class="lead">מועמדים נבחרים לפי צירופי אותיות משותפים (Jaccard) ומרחק עריכה. המנצח הוא זה שגם נפוץ וגם סביר שהוקלד כך בטעות.</p>
  <form id="sform"><label for="sq" class="vh">מילה עם שגיאה</label><div class="ask"><input id="sq" maxlength="30" autocomplete="off" value="פקידון"><button class="btn">בדיקה</button></div></form><div id="sout" aria-live="polite"></div>`;
  const near = async () => { try { const r = await (await api("/api/word?w=" + encodeURIComponent($("#nq").value.trim()))).json(); $("#nout").innerHTML = r.near.length ? `<div class="card bars">${r.near.map(([w, s]) => `<div><span>${esc(w)}<b>${s.toFixed(2)}</b></span><div class="meter"><i style="width:${s * 100}%"></i></div></div>`).join("")}<p class="fine">המילים מוצגות אחרי גזירה, כפי שהמנוע רואה אותן.</p></div>` : `<p class="note">המילה לא מופיעה מספיק בטקסטים שעליהם אומן המודל.</p>`; } catch (x) { $("#nout").innerHTML = `<p class="note">${esc(x.message)}</p>`; } };
  const fix = async () => { try { const r = await (await api("/api/word?w=" + encodeURIComponent($("#sq").value.trim()))).json(); $("#sout").innerHTML = r.fix ? table(["מועמד", "מרחק עריכה", "Jaccard", "ציון (לוג)"], r.fix.options.map(x => [esc(x.word), x.distance, x.jaccard, x.score]), j => j ? "" : "sys") : `<p class="note">אין תיקון: המילה מוכרת, או שאין מועמד בטוח מעולם השכירות.</p>`; } catch (x) { $("#sout").innerHTML = `<p class="note">${esc(x.message)}</p>`; } };
  $("#nform").onsubmit = e => { e.preventDefault(); near(); }; $("#sform").onsubmit = e => { e.preventDefault(); fix(); }; near(); fix();
}
const CONCEPTS = [
  ["עיבוד טקסט ואינדוקס", [
    ["טוקניזציה, נרמול, גזירה ומילות עצירה", "המעבדה, שלב 1. הגזירה מותאמת לעברית: תחיליות וסופיות. בקוד: text.py."],
    ["חוק Zipf", "המעבדה, מילים ושפה. מחושב מהטקסטים שעליהם אומן המודל."],
    ["אינדקס הפוך, df ו־idf", "המעבדה, שלב 2. מימוש עצמי, בלי ספריית חיפוש: retrieval.py."],
    ["אינדקס מיקומי וביטויים", "חיפוש בוליאני עם מירכאות. בקוד: boolean.py."],
    ["אינדקס k-gram", "תלת־אותיות משמשות גם מנוע חיפוש וגם מקור למועמדים לתיקון כתיב."],
    ["חלוקה לקטעים (chunking)", "כל סעיף קטן בחוק הוא קטע. בלשונית המדידות יש השוואה לשיטות אחרות."]]],
  ["מודלים לאחזור", [
    ["מודל בוליאני", "המעבדה, חיפוש בוליאני: חיתוך, איחוד ושלילה, בלי דירוג."],
    ["TF-IDF ומודל המרחב הווקטורי", "המעבדה, השוואה בין המודלים. הדמיון הוא קוסינוס."],
    ["BM25", "המעבדה, שלב 3, והמחוונים של k1 ו־b."],
    ["מודל שפה הסתברותי", "Query likelihood עם החלקת דיריכלה: מה הסיכוי שהסעיף יצר את השאלה."],
    ["LSA", "פירוק SVD של מטריצת מונח־מסמך ל־40 ממדים."]]],
  ["סמנטיקה ולמידת מכונה", [
    ["Word Embeddings ואחזור צפוף", "Word2Vec שאומן לפרויקט, עם שני מדדים: המילה הקרובה ביותר (MaxSim) ודמיון בין ממוצעים. בקוד: semantic.py."],
    ["כוונון עדין (fine-tuning)", "מטריצה שמזיזה את וקטור השאלה לכיוון לשון החוק, באימון ניגודי. זה כוונון של שכבה מעל המודל, ולא של מודל שפה גדול."],
    ["דירוג מחדש ולמידת דירוג", "המעבדה, שלב 4. משקל לכל מאפיין, שנלמד משאלות מתויגות."],
    ["סיווג", "כל סעיף בחוזה מקבל נושא, בשילוב של Naive Bayes ומסווג Rocchio. מופיע בלשונית «החוזה המלא»."],
    ["אשכול (k-means)", "המעבדה, מפת החוק. מספר האשכולות נבחר לפי Silhouette."]]],
  ["שאילתה ומשתמש", [
    ["תיקון כתיב (מרחק עריכה, ערוץ רועש)", "«האם התכוונתם ל…» בשאלות ובמעבדה. בקוד: spell.py."],
    ["הרחבת שאילתה ומסמך", "מילים נרדפות לשאלה, ותיאור יומיומי לכל סעיף, שנכנס לאינדקס ולא מוצג כציטוט."],
    ["משוב רלוונטיות (Rocchio)", "מפורש: סימון תוצאות במעבדה. מדומה: כשהראיות חלשות הסוכן מחפש שוב."],
    ["משוב משתמש, המלצות ו־cold start", "«עזר לי / לא עזר» משנה את הדירוג בשאלות דומות. בלי סימונים, ההמלצה על סעיפים דומים היא לפי תוכן בלבד."],
    ["מידע לא טקסטואלי", "חוזה מצילום (OCR), ושאלה בקול בדפדפנים שתומכים."]]],
  ["רשת, סוכנים והערכה", [
    ["ניתוח קישורים (PageRank)", "המעבדה, מפת החוק. הקישורים הם הפניות בין סעיפים."],
    ["זחלן (crawler) ורעננות", "פעם בשבוע נבדק אם נוסח החוק השתנה, תוך כיבוד robots.txt. בקוד: scripts/law_watch.py."],
    ["RAG, QA וסוכן עם MCP", "הסוכן מאחזר, בוחר כלים, ועונה עם ציטוט. מבקר פוסל טענה בלי מקור."],
    ["P@k, ‏R@k, ‏MAP, ‏MRR, ‏nDCG ועקומת דיוק־כיסוי", "לשונית המדידות, ובמעבדה אחרי שמסמנים מה רלוונטי."]]]];

/* ---- מדידות ---- */
function prCurve(series) {
  const W = 340, H = 220, L = 34, B = 30, x = i => L + i * (W - L - 12) / 10, y = v => 10 + (1 - v) * (H - B - 10);
  return `<div class="card"><p class="legend">${series.map(([n, , c]) => `<span><i style="background:${c}"></i>${n}</span>`).join("")}</p><svg class="pr" dir="ltr" viewBox="0 0 ${W} ${H}" role="img" aria-label="עקומת דיוק מול כיסוי. הערכים בטבלה שמתחת.">
  ${[0, .25, .5, .75, 1].map(v => `<path d="M${L} ${y(v)}H${W - 12}" class="grid"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("")}${[0, 2, 4, 6, 8, 10].map(i => `<text x="${x(i)}" y="${H - 12}" text-anchor="middle">${i / 10}</text>`).join("")}
  ${series.map(([, d, c]) => `<polyline points="${d.map((v, i) => `${x(i)},${y(v)}`).join(" ")}" fill="none" stroke="${c}" stroke-width="2"/>`).join("")}${series.map(([n, d, c]) => d.map((v, i) => `<circle cx="${x(i)}" cy="${y(v)}" r="4" fill="${c}" stroke="#fff" stroke-width="2"><title>${n}: כיסוי ${i / 10}, דיוק ${v.toFixed(2)}</title></circle>`).join("")).join("")}</svg><p class="fine">ציר רוחב: כיסוי (recall). ציר גובה: דיוק (precision) באינטרפולציה.</p>
  <details class="more"><summary>הערכים בטבלה</summary><div class="scroll"><table><thead><tr><th>כיסוי${series.map(s => `<th class="num">${s[0]}`).join("")}</thead><tbody>${series[0][1].map((_, i) => `<tr><td>${i / 10}${series.map(s => `<td class="num">${s[1][i].toFixed(2)}`).join("")}`).join("")}</tbody></table></div></details></div>`;
}
async function evaluation() {
  const o = $("#evalout"); let r; try { r = await (await api("/api/eval")).json(); } catch (x) { o.innerHTML = `<p class="note">${esc(x.message)}</p>`; return; }
  const A = r.agent.final, R = r.retrieval.final, sys = Object.keys(R).find(n => n.startsWith("הדור הראשון")), keys = Object.keys(R[sys]), f = A["המערכת המלאה"], pc = x => Math.round(x * 100);
  const X = r.external.first, L = r.leases, L2 = L.round2, hold = r.holdout_results, hn = hold.all.models, hk = Object.keys(hn["המנוע החדש"]).filter(k => k !== "curve"), lk = hold.lease.models, H2 = r.holdout2_results, h2k = Object.keys(H2.clean["המנוע החדש"]).filter(k => k !== "curve"), RK = r.ranker, TP = r.topics_results;
  o.innerHTML = `<div class="score"><span class="huge">${X.found}/${X.bad}</span><p>סעיפים פסולים זוהו במבחן עצמאי: ${X.bad + X.good} סעיפים שנכתבו במודל שפה חיצוני, בלי שראה את המערכת. על ${X.good} הסעיפים התקינים היו ${X.false_alarms} אזעקות שווא. זו המדידה הראשונה, לפני שתוקן משהו בעקבותיה.</p></div>
  ${r.external.second ? `<p class="note">סט נוסף מ־29.12.2026: ${r.external.second.source}. בהרצה הראשונה זוהו ${r.external.second.first.found} מתוך ${r.external.second.first.bad} סעיפים פסולים, עם ${r.external.second.first.false_alarms} אזעקות שווא על ${r.external.second.first.good} תקינים. אחרי תיקון הכללים מזוהים כולם, וזו כבר לא מדידה עצמאית.</p>` : ""}
  <h2>חוזים שלמים מבחוץ</h2><p class="lead">שישה חוזים שהמערכת לא ראתה, נמדדו לפי הכללים בלבד. כל סבב נמדד לפני התיקונים, ואחר כך הפך לבדיקת רגרסיה.</p>
  ${table(["חוזים", "זוהו לראשונה", "אזעקות שווא", "אחרי תיקון"], [["א׳–ג׳", `${L.first_run_found}/${L.planted_total}`, L.first_run_false_alarms, `${L.planted_total}/${L.planted_total}`], ["ד׳–ו׳", `${L2.first_run_found}/${L2.planted_total}`, L2.first_run_false_alarms, `${L2.after_found}/${L2.planted_total}`]])}
  <p class="note">המסקנה: על חוזה בניסוח חדש לגמרי המערכת עלולה לפספס, ולכן "בלי הערות" לא אומר "תקין". העמודה "אחרי תיקון" אינה מדידה עצמאית.</p>
  <h2>המנוע החדש, מבחן קפוא שני</h2><p class="lead">${H2.n} שאלות שנשמרו לפני שנוספו Word2Vec ולמידת דירוג, ונמדדו אחרי שהמנוע ננעל.</p>
  ${table(["מנוע", ...h2k], Object.entries(H2.clean).map(([n, m]) => [n, ...h2k.map(k => m[k].toFixed(2))]), j => Object.keys(H2.clean)[j] === "המנוע החדש" ? "sys" : "")}
  ${prCurve([["המנוע החדש", H2.clean["המנוע החדש"].curve, "#067d5f"], ["BM25 בלבד", H2.clean["BM25 בלבד"].curve, "#c2600a"]])}
  <p class="lead">אותן שאלות, עם שגיאת הקלדה אקראית אחת בכל שאלה:</p>${table(["מנוע", ...h2k], Object.entries(H2.typos).map(([n, m]) => [n, ...h2k.map(k => m[k].toFixed(2))]), j => Object.keys(H2.typos)[j] === "המנוע החדש" ? "sys" : "")}
  <p class="note">תיקון כתיב אוטומטי לא שיפר, כי התלת־אות כבר עמיד לשגיאות. לכן הוא מוצג כהצעה ולא מופעל לבד. זה סט קטן, ואת השאלות כתב מי שבנה את המנוע, אז הבדל של כמה מאיות אינו מובהק.</p>
  <h2>מה הלמידה תרמה</h2>${table(["שלב", "MAP לפני", "MAP אחרי"], [["כוונון עדין של הווקטורים", RK.tuning.before.MAP.toFixed(2), RK.tuning.after.MAP.toFixed(2)], ["למידת דירוג, תיקוף צולב", RK.previous.MAP.toFixed(2), RK.cv.MAP.toFixed(2)]])}<p class="fine">נמדד על ${RK.n} שאלות. בכוונון העדין הן לא שימשו לאימון, ובלמידת הדירוג כל שאלה נמדדה במשקלים שלא ראו אותה.</p>
  <h2>סיווג סעיפים לנושאים</h2><p class="lead">${Math.round(TP.first_run_nb * 100)}% מ־${TP.test} הסעיפים בששת החוזים מבחוץ קיבלו את הנושא הנכון בהרצה הראשונה, בין ${TP.topics} נושאים. ניחוש של הנושא הנפוץ היה מגיע ל־${Math.round(TP.majority * 100)}%. רוב הטעויות הן בסעיפי פתיחה וחתימה.</p>
  <h2>הדור הראשון: מבחן קפוא</h2><p class="lead">${hold.all.n} שאלות שנמדדו לפני המנוע החדש. אחר כך הן שימשו לאימון שלו, ולכן אינן מבחן בשבילו.</p>
  ${table(["מנוע", ...hk], Object.entries(hn).map(([n, m]) => [n, ...hk.map(k => m[k].toFixed(2))]), j => Object.keys(hn)[j] === "המנוע החדש" ? "sys" : "")}
  <p class="fine">רוב השיפור מהמנוע הקודם הגיע מ־4 שאלות על חוקים אחרים שנוספו לאינדקס. על ${hold.lease.n} השאלות שעוסקות רק בחוק השכירות ה־MAP כמעט לא השתנה: ${lk["המנוע הקודם"].MAP.toFixed(2)} לפני, ${lk["המנוע החדש"].MAP.toFixed(2)} אחרי. את השאלות כתב מי שבנה את המנוע. אחרי המדידה נוספה עדיפות לחוקים הנוספים. הסט הורץ שוב ב־29.12.2026, וה־MAP נשאר 0.45. בטבלה מופיעה המדידה הראשונה.</p>
  <h2>עקומת דיוק־כיסוי</h2><p class="lead">ממוצע על אותן ${hold.all.n} שאלות. ככל שהקו גבוה יותר, יש פחות רעש ברשימת התוצאות.</p>${prCurve([["המערכת", hn["המנוע החדש"].curve, "#067d5f"], ["BM25 בלבד", hn["BM25 בלבד"].curve, "#c2600a"]])}
  <h2>חיפוש טוב יותר, סוכן טוב יותר</h2><p class="lead">אותו סוכן ואותן בדיקות על ${f.planted} סעיפים ששתלנו ב־30 חוזים, עם מנוע אחזור אחר בכל פעם.</p><div class="card bars">${Object.entries(A).map(([n, x]) => `<div class="${n === "המערכת המלאה" ? "sys" : ""}"><span>${esc(n)}<b>${pc(x.recall)}%</b></span><div class="meter"><i style="width:${x.recall * 100}%"></i></div></div>`).join("")}</div>
  <p class="note">את הסעיפים האלה כתבנו בעצמנו, ולכן ${pc(f.recall)}% הוא מספר אופטימי. לפני שהרחבנו את הכללים זוהו רק ${pc(r.history.final_before)}%. במבחן העצמאי ההבדל בין המנועים קטן יותר.</p>
  <h2>הקוד רץ, צעד אחר צעד</h2><p class="note">מחברת Jupyter מראה את האינדקסים, את ההשוואה בין המנועים ואת החלטות הסוכן, עם קידוד, מסד וקטורי ומודל שפה שרצים מקומית. <a href="https://github.com/yakov-ashgar27/clean-lease/blob/main/clean_lease.ipynb" target="_blank" rel="noopener">המחברת</a> · <a href="https://github.com/yakov-ashgar27/clean-lease/tree/main/index" target="_blank" rel="noopener">הנתונים המאונדקסים</a></p>
  <h2>מה תורם כל רכיב?</h2><p class="lead">הדור הראשון, 20 שאלות יומיומיות שתויגו ידנית. P הוא דיוק ו־R הוא כיסוי.</p>${table(["שיטה", ...keys], Object.entries(R).map(([n, m]) => [esc(n), ...keys.map(k => m[k].toFixed(2))]), j => Object.keys(R)[j] === sys ? "sys" : "")}`;
}

/* ---- התקנה ---- */
let offer = null;
function standalone() { return matchMedia("(display-mode: standalone)").matches || navigator.standalone === true; }
addEventListener("beforeinstallprompt", e => { e.preventDefault(); offer = e; });
addEventListener("appinstalled", () => { offer = null; $("#get").hidden = true; });
async function install() {
  if (offer) { const e = offer; offer = null; e.prompt(); return; }
  const li = (...x) => `<ol>${x.map(i => `<li>${i}</li>`).join("")}</ol>`;
  const S = [["אייפון ואייפד", li("פותחים את האתר ב־Safari", "לוחצים על כפתור השיתוף (ריבוע עם חץ למעלה)", "בוחרים «הוספה למסך הבית»")],
    ["אנדרואיד", li("פותחים את האתר ב־Chrome", "לוחצים על שלוש הנקודות", "בוחרים «התקנת האפליקציה» או «הוספה למסך הבית»")],
    ["מחשב", li("פותחים את האתר ב־Chrome או ב־Edge", "לוחצים על סמל ההתקנה בקצה שורת הכתובת")]];
  if (!IOS) S.push(S.shift());
  $("#how div").innerHTML = S.map(([h, b]) => `<h3>${h}</h3>${b}`).join(""); $("#how").showModal();
}
$("#install").onclick = install;

/* ---- עדכון אוטומטי: גרסה חדשה נטענת לבד, אבל לא באמצע עבודה ---- */
let fresh = false;
const idling = () => !busy && !last && !$("#text").value && !$("#q").value && !$("#answers").children.length && !$("dialog[open], .rename");
function update() { if (!fresh) return; if (idling()) location.reload(); else bar("יש גרסה חדשה של האפליקציה.", () => location.reload()); }
if ("serviceWorker" in navigator) {
  const had = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (had) { fresh = true; update(); } });
  navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" }).then(reg => {
    const check = () => navigator.onLine && reg.update().catch(() => { });
    setInterval(check, 15 * 60e3);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) { check(); update(); } });
  }).catch(() => { });
}
idle(); if (location.hash === "#install") { history.replaceState(null, "", "#check"); install(); } route();
api("/api/health").then(r => r.json()).then(h => $("#ver").textContent = `גרסה ${h.version}.`).catch(() => { });
