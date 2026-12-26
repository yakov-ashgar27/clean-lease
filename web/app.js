"use strict";
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const TOOL = { search_law: "חיפוש בחוק (RAG)", read_section: "קריאת סעיף", guarantee_cap: "חישוב תקרת ערובות", cpi_linkage: "מדד המחירים (API של הלמ״ס)", date_info: "לוח חגים (API של Hebcal)", days_before: "חישוב תאריך" };
const LEVEL = { void: "מנוגד לחוק", attention: "כדאי לתקן", info: "לידיעה" };
let contract = "", busy = false, last = null;
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, sleep = ms => new Promise(r => setTimeout(r, ms));

/* ---- ניווט ---- */
function route() {
  const v = ["check", "ask", "lab", "eval"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "check";
  $$("main>section").forEach(s => s.hidden = s.id !== "v-" + v);
  $$(".bar a:not(.brand)").forEach(a => a.hash === "#" + v ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  if (v === "lab" && !$("#labout").innerHTML) lab();
  if (v === "eval" && !$("#evalout").innerHTML) evaluation();
  scrollTo(0, 0);
}
addEventListener("hashchange", route);

async function api(url, opt) {
  let r;
  try { r = await fetch(url, opt); } catch { throw new Error("אין חיבור לשרת. בדקו את האינטרנט ונסו שוב."); }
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
  $("#scene").className = "day"; $("#report").hidden = true; $("#intake").hidden = false;
  words("לפני שנכנסים לדירה, בודקים את החוזה", "מעלים חוזה שכירות, והסוכן משווה כל סעיף לחוק ומציע נוסח מתוקן.");
  house(["", "open ok", "", "", "open ok", "", "open attention", "", "", "", "open ok", "open void"]);
}

/* ---- בדיקת חוזה ---- */
const say = m => $("#msg").textContent = m || "";
async function take(f) {
  if (!f) return;
  const t = $("#fl"), old = t.textContent; say(""); t.textContent = "קורא את הקובץ…";
  try {
    const fd = new FormData(); fd.append("file", f);
    const r = await (await api("/api/extract", { method: "POST", body: fd })).json(); $("#text").value = r.text;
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

async function analyze() {
  if (busy) return;
  const text = $("#text").value.trim();
  if (text.length < 20) return say("צריך להעלות חוזה או להדביק טקסט.");
  busy = true; say(""); contract = text;
  $("#intake").hidden = true; $("#report").hidden = true; $("#scene").className = "night";
  words("הסוכן עובר מחלון לחלון", "קורא את החוזה…"); scrollTo(0, 0); $("#words h1").focus({ preventScroll: true });
  const st = { steps: {}, llm: null, critic: null };
  try {
    const r = await post("/api/analyze", { text }), rd = r.body.getReader(), dec = new TextDecoder(); let buf = "";
    for (; ;) {
      const { done, value } = await rd.read(); if (done) break;
      buf += dec.decode(value, { stream: true }); const lines = buf.split("\n"); buf = lines.pop();
      for (const l of lines) if (l) await onEvent(JSON.parse(l), st);
    }
    if (!st.done) throw new Error("הבדיקה נקטעה. נסו שוב.");
    last = st; report(st);
  } catch (x) { idle(); say(x.message); $("#msg").scrollIntoView({ block: "center" }); }
  busy = false;
}
const light = (id, cls) => { const w = $(`.win[data-c="${id}"]`); if (w) w.className = "win open " + cls; };
async function onEvent(e, st) {
  const now = t => { if ($("#now")) $("#now").textContent = t; };
  if (e.type === "error") throw new Error(e.message);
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
  const n = l => d.findings.filter(f => f.level === l).length, v = n("void"), a = n("attention");
  const level = id => ["void", "attention"].find(l => (by[id] || []).some(f => f.level === l)) || "ok";
  const clean = st.start.clauses.filter(c => level(c.id) === "ok").length;
  st.start.clauses.forEach(c => light(c.id, level(c.id)));
  words(v ? "עוד לא חותמים" : a ? "כמעט אפשר לחתום" : "לא נמצאו בעיות בחוזה", v ? "יש סעיפים שמנוגדים לחוק. לחצו על חלון כדי לראות מה כתוב בו." : a ? "כדאי לתקן כמה סעיפים לפני החתימה." : "ייתכן שיש סעיפים שהמערכת לא מכירה, אז קראו שוב לפני החתימה.",
    `<ul class="count"><li class="void"><b>${v}</b>מנוגדים לחוק</li><li class="attention"><b>${a}</b>כדאי לתקן</li><li class="ok"><b>${clean}</b>תקינים</li></ul>`);
  const T = [["issues", `ממצאים (${d.findings.length})`], ["doc", "החוזה המלא"], ...(d.deadlines.length ? [["dates", "תאריכים"]] : []), ...(d.message ? [["letter", "הודעה למשכיר"]] : [])];
  $("#report").innerHTML = `<div class="tabs" role="tablist">${T.map(([k, t]) => `<button role="tab" id="t-${k}" aria-controls="p-${k}">${t}</button>`).join("")}</div>
  <div class="pane" id="p-issues" role="tabpanel" aria-labelledby="t-issues">${st.start.applies ? "" : `<p class="note">${esc(st.start.reason)}</p>`}${st.llm?.error ? `<p class="note">${esc(st.llm.error)}</p>` : ""}
   ${d.missing.length ? `<p class="note"><b>חסר בחוזה:</b> ${d.missing.map(esc).join(", ")}. החוק מונה את הפרטים האלה בתוספת השנייה.</p>` : ""}
   ${d.findings.map((f, i) => issue(f, i, st)).join("") || `<div class="card">אין מה לתקן לפי הבדיקות של המערכת.</div>`}
   <p class="fine">הסוכן הפעיל כלים ${d.tool_calls} פעמים, והמבקר פסל ${st.critic.dropped.length} ממצאים. ${st.llm && !st.llm.error ? `מודל השפה הפעיל ${st.llm.steps.filter(s => s.type === "tool").length} כלים והוסיף ${st.llm.found} ממצאים. ` : ""}מנוע: ${esc(st.llm?.brain || st.start.brain)}.</p></div>
  <div class="pane card" id="p-doc" role="tabpanel" aria-labelledby="t-doc">${st.start.clauses.map(c => `<div class="cl ${level(c.id)}" id="c-${c.id}"><span class="no">${esc(c.label || "·")}</span><p>${esc(c.text)}${(by[c.id] || []).map(f => `<br><a href="#check" data-i="${d.findings.indexOf(f)}">${esc(f.title)}</a>`).join("")}</p></div>`).join("")}</div>
  <div class="pane card" id="p-dates" role="tabpanel" aria-labelledby="t-dates"><ul class="dates">${d.deadlines.map(x => { const [y, m, dd] = x.date.split("-"); return `<li><div class="leaf"><i>${["ינו׳", "פבר׳", "מרץ", "אפר׳", "מאי", "יוני", "יולי", "אוג׳", "ספט׳", "אוק׳", "נוב׳", "דצמ׳"][m - 1]}</i><b>${+dd}</b><span>${y}</span></div><div><b>${esc(x.title)}</b><br><span class="fine">${esc(x.note)}</span></div></li>`; }).join("")}</ul><button class="btn noprint" id="ics">הוספה ליומן</button></div>
  <div class="pane card" id="p-letter" role="tabpanel" aria-labelledby="t-letter"><pre id="letter">${esc(d.message)}</pre><button class="btn noprint" id="copy">העתקת ההודעה</button></div>
  <div class="row noprint"><button class="btn" id="again">בדיקת חוזה אחר</button><a class="btn alt" href="#ask">שאלה על החוזה</a><button class="btn alt" id="print">הדפסה</button></div>`;
  $("#report").hidden = false; $("#words h1").focus({ preventScroll: true });
  const open = k => { T.forEach(([x]) => { $("#t-" + x).setAttribute("aria-selected", x === k); }); $$("#report .pane").forEach(p => p.hidden = p.id !== "p-" + k); };
  const jump = el => { el.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" }); el.classList.add("flash"); setTimeout(() => el.classList.remove("flash"), 1700); };
  T.forEach(([k]) => $("#t-" + k).onclick = () => open(k)); open(tab || "issues");
  $("#house").onclick = e => { const w = e.target.closest("[data-c]"); if (!w || busy) return; const i = d.findings.findIndex(f => f.clause == w.dataset.c); if (i >= 0) { open("issues"); jump($("#f-" + i)); } else { open("doc"); jump($("#c-" + w.dataset.c)); } };
  $("#p-doc").onclick = e => { if (e.target.dataset.i) { e.preventDefault(); open("issues"); jump($("#f-" + e.target.dataset.i)); } };
  $("#p-issues").onclick = e => { if (e.target.dataset.fix) copy(d.findings[e.target.dataset.fix].fix, e.target); };
  $("#again").onclick = () => { $("#text").value = ""; $("#text").rows = 5; idle(); scrollTo(0, 0); };
  $("#print").onclick = () => { $$("#report details").forEach(x => x.open = true); print(); };
  $("#copy").onclick = e => copy(d.message, e.target); $("#ics").onclick = () => ics(d.deadlines);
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
async function askQ() {
  const q = $("#q").value.trim(); if (q.length < 2) return;
  const box = document.createElement("article"), me = `<p class="me">${esc(q)}</p>`; box.innerHTML = me + `<div class="card it">מחפש…</div>`; $("#answers").prepend(box); $("#q").value = "";
  try {
    const r = await (await post("/api/ask", { question: q, contract })).json();
    box.innerHTML = `${me}<div class="card it"><pre>${esc(r.answer)}</pre>${r.sources.map(h => `<details class="more"><summary>סעיף ${esc(h.id)}: ${esc(h.title)}</summary><p>${esc(h.text)}</p></details>`).join("")}
    ${r.contract.length ? `<details class="more"><summary>מהחוזה שלך</summary>${r.contract.map(h => `<p>${esc(h.text)}</p>`).join("")}</details>` : ""}<details class="more"><summary>מהלך הסוכן (${esc(r.brain)})</summary><ul>${r.steps.map(stepLong).join("")}</ul></details></div>`;
  } catch (x) { box.innerHTML = `${me}<div class="card it">${esc(x.message)}</div>`; }
}

/* ---- מעבדת אחזור ---- */
const MODEL = { full: "המערכת", tfidf: "TF-IDF", bm25: "BM25", lsa: "וקטורי" };
$("#lform").onsubmit = e => { e.preventDefault(); lab(); };
async function lab() {
  const o = $("#labout"); o.innerHTML = `<p>מחפש…</p>`;
  let r; try { r = await (await api("/api/lab?q=" + encodeURIComponent($("#lq").value.trim()))).json(); } catch (x) { o.innerHTML = `<p class="note">${esc(x.message)}</p>`; return; }
  const M = Object.keys(MODEL), ids = [...new Set(M.flatMap(m => r.models[m].slice(0, 5).map(h => h.id)))], pos = (m, id) => r.models[m].findIndex(h => h.id === id) + 1;
  o.innerHTML = `<h2>מי דירג מה, ובאיזה מקום</h2><div class="card scroll"><table><thead><tr><th>סעיף${M.map(m => `<th class="num">${MODEL[m]}`).join("")}</thead><tbody>${ids.sort((a, b) => (pos("full", a) || 99) - (pos("full", b) || 99)).map(id => `<tr><td><b>${esc(id)}</b>${M.map(m => { const p = pos(m, id); return `<td class="num">${p === 1 ? '<span class="first">1</span>' : p || "–"}`; }).join("")}`).join("")}</tbody></table></div>
  <h2>התוצאות של כל מודל</h2><p class="lead">סמנו מה רלוונטי, והמדדים יחושבו לכל המודלים.</p><div class="tabs">${M.map(k => `<button data-m="${k}" aria-pressed="${k === "full"}">${MODEL[k]}</button>`).join("")}</div><div id="judge" aria-live="polite"></div><div id="hits"></div>
  <h2>איך השאילתה הפכה למונחים</h2><p class="lead">אחרי הסרת מילות עצירה וגזירה. <span class="add">בירוק</span>: מונחים שנוספו בהרחבת השאילתה. באינדקס ${r.index.chunks} קטעים ו־${r.index.vocab} מונחים.</p>
  <div class="card scroll"><table><thead><tr><th>מונח<th class="num">משקל<th class="num">df<th class="num">idf<th>האינדקס ההפוך (קטע×תדירות)</thead><tbody>${r.terms.map(t => `<tr><td class="${t.added ? "add" : ""}">${esc(t.term)}<td class="num">${t.weight}<td class="num">${t.df}<td class="num">${t.idf}<td>${t.postings.map(p => `${esc(p[0])}×${p[1]}`).join(", ") || "לא מופיע באינדקס"}`).join("")}</tbody></table></div>`;
  const rel = new Set(), sec = m => [...new Set(r.models[m].map(h => h.section))];
  const show = m => { const top = r.models[m][0]?.score || 1; $("#hits").innerHTML = r.models[m].map((h, i) => `<div class="card hit"><h3>${i + 1}. ${esc(h.title)} <span class="fine">${esc(h.id)}</span></h3><div class="meter"><i style="width:${Math.max(3, h.score / top * 100)}%"></i></div><p>${esc(h.text.slice(0, 210))}${h.text.length > 210 ? "…" : ""}</p><p class="fine">ציון ${h.score}. תרומת מונחים ב־BM25: ${h.terms.map(t => `${esc(t.term)} ${t.score}`).join(", ") || "אין מונח משותף"}</p><label><input type="checkbox" value="${esc(h.section)}" ${rel.has(h.section) ? "checked" : ""}>רלוונטי לשאלה</label></div>`).join("") || `<div class="card">אין תוצאות.</div>`; };
  show("full");
  $(".tabs", o).onclick = e => { const m = e.target.dataset.m; if (m) { $$(".tabs button", o).forEach(b => b.setAttribute("aria-pressed", b === e.target)); show(m); } };
  $("#hits").onchange = async e => {
    rel[e.target.checked ? "add" : "delete"](e.target.value); $$("#hits input").forEach(i => i.checked = rel.has(i.value));
    if (!rel.size) { $("#judge").innerHTML = ""; return; }
    try {
      const ms = await Promise.all(M.map(async m => [m, await (await post("/api/metrics", { ranked: sec(m), relevant: [...rel] })).json()]));
      $("#judge").innerHTML = `<div class="card scroll"><table><thead><tr><th>מודל${Object.keys(ms[0][1]).map(k => `<th class="num" dir="ltr">${k}`).join("")}</thead><tbody>${ms.map(([m, v]) => `<tr class="${m === "full" ? "sys" : ""}"><td>${MODEL[m]}${Object.values(v).map(x => `<td class="num">${x.toFixed(2)}`).join("")}`).join("")}</tbody></table></div>`;
    } catch (x) { $("#judge").innerHTML = `<p class="note">${esc(x.message)}</p>`; }
  };
}

/* ---- מדידות ---- */
async function evaluation() {
  const o = $("#evalout"); let r; try { r = await (await api("/api/eval")).json(); } catch (x) { o.innerHTML = `<p class="note">${esc(x.message)}</p>`; return; }
  const A = r.agent.final, R = r.retrieval.final, sys = "המערכת הסופית (+ הרחבת מסמך)", keys = Object.keys(R[sys]), f = A["המערכת המלאה"];
  const X = r.external.first;
  o.innerHTML = `<div class="score"><span class="huge">${X.found}/${X.bad}</span><p>סעיפים פסולים זוהו במבחן עצמאי: ${X.bad + X.good} סעיפים שנכתבו ב־מודל שפה חיצוני, בלי שראה את המערכת. על ${X.good} הסעיפים התקינים היו ${X.false_alarms} אזעקות שווא. זו המדידה הראשונה, לפני שתוקן משהו בעקבותיה.</p></div>
  <div class="card"><h3>למה לא ${Math.round(f.recall * 100)}%?</h3><p>על ${f.planted} סעיפים ששתלנו ב־30 חוזים זוהו ${Math.round(f.recall * 100)}%, אבל את הסעיפים האלה כתבנו בעצמנו, ולכן המספר אופטימי. המבחן העצמאי קטן יותר אבל הוגן יותר. לפני שהרחבנו את הכללים, גם על הסעיפים שלנו זוהו רק ${Math.round(r.history.final_before * 100)}%.</p></div>
  <h2>חיפוש טוב יותר, סוכן טוב יותר</h2><p class="lead">אותו סוכן ואותן בדיקות על הסעיפים שלנו, עם מנוע אחזור אחר. במבחן העצמאי ההבדל קטן יותר: BM25 ו־TF-IDF השיגו אותה תוצאה.</p><div class="card bars">${Object.entries(A).map(([n, x]) => `<div class="${n === "המערכת המלאה" ? "sys" : ""}"><span>${esc(n)}<b>${Math.round(x.recall * 100)}%</b></span><div class="meter"><i style="width:${x.recall * 100}%"></i></div></div>`).join("")}</div>
  <h2>השוואת שיטות האחזור</h2><p class="lead">20 שאלות יומיומיות שתויגו ידנית. P הוא דיוק ו־R הוא כיסוי.</p><div class="card scroll"><table><thead><tr><th>שיטה${keys.map(k => `<th class="num" dir="ltr">${k}`).join("")}</thead><tbody>${Object.entries(R).map(([n, m]) => `<tr class="${n === sys ? "sys" : ""}"><td>${esc(n)}${keys.map(k => `<td class="num">${m[k].toFixed(2)}`).join("")}`).join("")}</tbody></table></div>`;
}
if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("sw.js");
idle(); route();
