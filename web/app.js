"use strict";
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const heDate = d => d ? d.split("-").reverse().join(".") : "";
const TOOL = { search_law: "חיפוש בחוק (RAG)", read_section: "קריאת סעיף", guarantee_cap: "חישוב תקרת ערובות", cpi_linkage: "מדד המחירים (API של הלמ״ס)", date_info: "לוח חגים (API של Hebcal)", days_before: "חישוב תאריך" };
const LEVEL = { void: "מנוגד לחוק", attention: "כדאי לתקן", info: "לידיעה" };
let contract = "", busy = false;

/* ---- ניווט ---- */
function route() {
  const v = ["check", "ask", "lab", "eval"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "check";
  $$("main>section").forEach(s => s.hidden = s.id !== "v-" + v);
  $$(".top nav a").forEach(a => a.hash === "#" + v ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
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

/* ---- בדיקת חוזה ---- */
const say = m => $("#msg").textContent = m || "";
$("#file").onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  const lab = $("label[for=file]"), old = lab.textContent; say(""); lab.textContent = "קורא את הקובץ…";
  try {
    const fd = new FormData(); fd.append("file", f);
    const r = await (await api("/api/extract", { method: "POST", body: fd })).json(); $("#text").value = r.text;
    if (f.type.startsWith("image/")) say("הטקסט נקרא מהתמונה. כדאי לעבור עליו ולתקן טעויות לפני הבדיקה. " + r.warning);
    $("#text").scrollIntoView({ block: "center" });
  } catch (x) { say(x.message); }
  lab.textContent = old; e.target.value = "";
};
$$("[data-sample]").forEach(b => b.onclick = async () => { $("#text").value = await (await api(`samples/${b.dataset.sample}.txt`)).text(); say(""); analyze(); });
$("#form").onsubmit = e => { e.preventDefault(); analyze(); };

async function analyze() {
  if (busy) return;
  const text = $("#text").value.trim();
  if (text.length < 20) return say("צריך להעלות חוזה או להדביק טקסט.");
  busy = true; say(""); contract = text;
  $("#intake").hidden = true; $("#report").hidden = true; $("#run").hidden = false; $("#trace").innerHTML = ""; $("#bar").value = 0; $("#run h2").focus();
  const st = { steps: {}, llm: null, critic: null };
  try {
    const r = await post("/api/analyze", { text }), rd = r.body.getReader(), dec = new TextDecoder(); let buf = "";
    for (; ;) {
      const { done, value } = await rd.read(); if (done) break;
      buf += dec.decode(value, { stream: true }); const lines = buf.split("\n"); buf = lines.pop();
      for (const l of lines) if (l) onEvent(JSON.parse(l), st);
    }
    if (!st.done) throw new Error("הבדיקה נקטעה. נסו שוב.");
    report(st);
  } catch (x) { $("#run").hidden = true; $("#intake").hidden = false; say(x.message); }
  busy = false;
}
function onEvent(e, st) {
  const tr = (h) => { const li = document.createElement("li"); li.innerHTML = h; $("#trace").prepend(li); };
  if (e.type === "error") throw new Error(e.message);
  if (e.type === "start") { st.start = e; st.lab = Object.fromEntries(e.clauses.map(c => [c.id, c.label || ""])); $("#bar").max = e.clauses.length + 2; $("#now").textContent = `נמצאו ${e.clauses.length} סעיפים. ${e.reason}`; }
  if (e.type === "clause") { st.steps[e.clause] = e.steps; $("#bar").value = e.clause; tr(`<b>סעיף ${esc(st.lab[e.clause] || e.clause)}</b>: ${e.steps.map(stepShort).join(" ← ")}${e.found ? ` · <b class="t-void">נמצאו ${e.found}</b>` : ""}`); }
  if (e.type === "llm") { st.llm = e; tr(`<b>מודל שפה</b>: ${e.error ? esc(e.error) : `הפעיל ${e.steps.filter(s => s.type === "tool").length} כלים והוסיף ${e.found} ממצאים`}`); }
  if (e.type === "critic") { st.critic = e; tr(`<b>הסוכן המבקר</b>: בדק ${e.checked} ממצאים, פסל ${e.dropped.length}`); }
  if (e.type === "deadlines") { st.dsteps = e.steps; $("#bar").value = $("#bar").max; }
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
function report(st) {
  const d = st.done, by = {}; d.findings.forEach(f => (by[f.clause] ??= []).push(f));
  const n = l => d.findings.filter(f => f.level === l).length, v = n("void"), a = n("attention");
  const clean = st.start.clauses.filter(c => !(by[c.id] || []).some(f => f.level !== "info")).length;
  $("#report").innerHTML = `
  <h1 tabindex="-1">${v ? "לא לחתום לפני שמתקנים" : a ? "כמעט מוכן, יש מה לשפר" : "לא נמצאו סעיפים בעייתיים"}</h1>
  <div class="verdict"><div class="void"><b>${v}</b>מנוגדים לחוק</div><div class="attention"><b>${a}</b>כדאי לתקן</div><div class="ok"><b>${clean}</b>בלי הערות</div></div>
  ${st.start.applies ? "" : `<p class="note">${esc(st.start.reason)}</p>`}
  ${d.missing.length ? `<p class="note"><b>חסר בחוזה:</b> ${d.missing.map(esc).join(", ")}. החוק מונה את הפרטים האלה בתוספת השנייה.</p>` : ""}
  ${st.llm?.error ? `<p class="note">${esc(st.llm.error)}</p>` : ""}
  <h2>החוזה עם ההערות</h2><div class="doc">${st.start.clauses.map(c => clause(c, by[c.id] || [], st.steps[c.id])).join("")}</div>
  ${d.deadlines.length ? `<h2>תאריכים חשובים</h2><div class="paper"><ul class="dates">${d.deadlines.map(x => `<li><time>${heDate(x.date)}</time><span><b>${esc(x.title)}</b><br><span class="hint">${esc(x.note)}</span></span></li>`).join("")}</ul><button class="btn alt noprint" id="ics">הוספה ליומן</button></div>` : ""}
  ${d.message ? `<h2>הודעה מוכנה למשכיר</h2><div class="paper"><pre id="letter">${esc(d.message)}</pre><button class="btn noprint" id="copy">העתקה</button></div>` : ""}
  <p class="hint">הפעלות של כלים: ${d.tool_calls}. ממצאים שהמבקר פסל: ${st.critic.dropped.length}. מנוע: ${esc(st.start.brain)}. ייתכן שסעיפים בעייתיים לא זוהו.</p>
  <div class="row noprint"><button class="btn alt" id="again">בדיקת חוזה אחר</button><a class="btn alt" href="#ask">שאלה על החוזה</a><button class="btn alt" id="print">הדפסה</button></div>`;
  $("#run").hidden = true; $("#report").hidden = false; $("#report h1").focus({ preventScroll: true }); scrollTo(0, 0);
  $("#again").onclick = () => { $("#report").hidden = true; $("#intake").hidden = false; scrollTo(0, 0); };
  $("#print").onclick = () => { $$("#report .find").forEach(x => x.open = true); print(); };
  if ($("#copy")) $("#copy").onclick = async e => { try { await navigator.clipboard.writeText(d.message); e.target.textContent = "הועתק"; } catch { getSelection().selectAllChildren($("#letter")); e.target.textContent = "סומן, אפשר להעתיק"; } };
  if ($("#ics")) $("#ics").onclick = () => ics(d.deadlines);
}
function clause(c, fs, steps) {
  const worst = fs.some(f => f.level === "void") ? "void" : fs.some(f => f.level === "attention") ? "attention" : "";
  return `<div class="cl ${worst && "m-" + worst}"><span class="n">${esc(c.label)}</span><div class="body"><p>${worst ? `<mark>${esc(c.text)}</mark>` : esc(c.text)}</p>
  ${fs.map(f => `<details class="find ${f.level}"><summary><span class="t-${f.level}">${LEVEL[f.level]}: ${esc(f.title)}</span></summary><div class="in"><p>${esc(f.why)}</p><dl>
   <dt>לשון החוק, סעיף ${esc(f.section)}</dt><dd class="law">${esc(f.quote)}</dd>${f.fix ? `<dt>נוסח מוצע</dt><dd>${esc(f.fix)}</dd>` : ""}
   ${f.critic.length ? `<dt>הערת המבקר</dt><dd>${f.critic.map(esc).join(". ")}</dd>` : ""}<dt>זוהה על ידי</dt><dd>${esc(f.by)}, ואומת מול המקור</dd></dl></div></details>`).join("")}
  ${steps && fs.length ? `<details class="how noprint"><summary>איך הסוכן הגיע לזה</summary><ul>${steps.map(stepLong).join("")}</ul></details>` : ""}</div></div>`;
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
  const box = document.createElement("article"); box.className = "paper a"; box.innerHTML = `<h3>${esc(q)}</h3><p class="hint">מחפש…</p>`; $("#answers").prepend(box); $("#q").value = "";
  try {
    const r = await (await post("/api/ask", { question: q, contract })).json();
    box.innerHTML = `<h3>${esc(q)}</h3><pre>${esc(r.answer)}</pre>${r.sources.map(h => `<details class="find info"><summary><span>סעיף ${esc(h.id)}: ${esc(h.title)}</span></summary><div class="in">${esc(h.text)}</div></details>`).join("")}
    ${r.contract.length ? `<details class="find info"><summary><span>מהחוזה שלך</span></summary><div class="in">${r.contract.map(h => `<p>${esc(h.text)}</p>`).join("")}</div></details>` : ""}
    <details class="how"><summary>מהלך הסוכן (${esc(r.brain)})</summary><ul>${r.steps.map(stepLong).join("")}</ul></details>`;
  } catch (x) { box.innerHTML = `<h3>${esc(q)}</h3><p class="t-void">${esc(x.message)}</p>`; }
}

/* ---- מעבדת אחזור ---- */
const MODEL = { tfidf: "TF-IDF", bm25: "BM25", lsa: "וקטורי (LSA)", full: "המערכת המלאה" };
$("#lform").onsubmit = e => { e.preventDefault(); lab(); };
async function lab() {
  const o = $("#labout"); o.innerHTML = `<p class="hint">מחפש…</p>`;
  let r; try { r = await (await api("/api/lab?q=" + encodeURIComponent($("#lq").value.trim()))).json(); } catch (x) { o.innerHTML = `<p class="t-void">${esc(x.message)}</p>`; return; }
  const ids = [...new Set(Object.values(r.models).flatMap(m => m.slice(0, 5).map(h => h.id)))], pos = (m, id) => { const i = r.models[m].findIndex(h => h.id === id); return i < 0 ? "–" : i + 1; };
  o.innerHTML = `<h2>1. מהשאילתה למונחים</h2><p class="hint">אחרי הסרת מילות עצירה וגזירת תחיליות וסופיות. <span class="add">בכחול</span>: מונחים שנוספו בהרחבת השאילתה. באינדקס ${r.index.chunks} קטעים ו־${r.index.vocab} מונחים.</p>
  <div class="paper scroll"><table><thead><tr><th>מונח<th class="num">משקל<th class="num">df<th class="num">idf<th>postings (קטע×תדירות)</thead><tbody>${r.terms.map(t => `<tr><td class="${t.added ? "add" : ""}">${esc(t.term)}<td class="num">${t.weight}<td class="num">${t.df}<td class="num">${t.idf}<td>${t.postings.map(p => `${esc(p[0])}×${p[1]}`).join(", ") || "לא מופיע באינדקס"}`).join("")}</tbody></table></div>
  <h2>2. מקום בדירוג לפי מודל</h2><div class="paper scroll"><table><thead><tr><th>קטע${Object.values(MODEL).map(m => `<th class="num">${m}`).join("")}</thead><tbody>${ids.sort((a, b) => (+pos("full", a) || 99) - (+pos("full", b) || 99)).map(id => `<tr><td>${esc(id)}${Object.keys(MODEL).map(m => `<td class="num">${pos(m, id)}`).join("")}`).join("")}</tbody></table></div>
  <h2>3. התוצאות והציון</h2><p class="hint">סמנו מה רלוונטי, והמדדים יחושבו לכל מודל.</p><div class="seg">${Object.entries(MODEL).map(([k, v]) => `<button data-m="${k}" aria-pressed="${k === "full"}">${v}</button>`).join("")}</div><div class="paper" id="hits"></div><div id="judge" aria-live="polite"></div>`;
  const rel = new Set(), sec = m => [...new Set(r.models[m].map(h => h.section))];
  const show = m => { $("#hits").innerHTML = r.models[m].map(h => `<div class="hit"><h3>${esc(h.id)} · ${esc(h.title)}<span>ציון ${h.score}</span></h3><p>${esc(h.text.slice(0, 230))}${h.text.length > 230 ? "…" : ""}</p><p class="hint">תרומת מונחים ב־BM25: ${h.terms.map(t => `${esc(t.term)} ${t.score}`).join(", ") || "אין מונח משותף, ההתאמה סמנטית"}</p><label><input type="checkbox" value="${esc(h.section)}" ${rel.has(h.section) ? "checked" : ""}>רלוונטי</label></div>`).join("") || "<p>אין תוצאות.</p>"; };
  show("full");
  $(".seg", o).onclick = e => { const m = e.target.dataset.m; if (m) { $$(".seg button", o).forEach(b => b.setAttribute("aria-pressed", b === e.target)); show(m); } };
  $("#hits").onchange = async e => {
    rel[e.target.checked ? "add" : "delete"](e.target.value); $$("#hits input").forEach(i => i.checked = rel.has(i.value));
    if (!rel.size) { $("#judge").innerHTML = ""; return; }
    try {
      const ms = await Promise.all(Object.keys(MODEL).map(async m => [m, await (await post("/api/metrics", { ranked: sec(m), relevant: [...rel] })).json()]));
      $("#judge").innerHTML = `<div class="paper scroll"><table><thead><tr><th>מודל${Object.keys(ms[0][1]).map(k => `<th class="num">${k}`).join("")}</thead><tbody>${ms.map(([m, v]) => `<tr class="${m === "full" ? "sys" : ""}"><td>${MODEL[m]}${Object.values(v).map(x => `<td class="num">${x.toFixed(2)}`).join("")}`).join("")}</tbody></table></div>`;
    } catch (x) { $("#judge").innerHTML = `<p class="t-void">${esc(x.message)}</p>`; }
  };
}

/* ---- מדידות ---- */
async function evaluation() {
  const o = $("#evalout"); let r; try { r = await (await api("/api/eval")).json(); } catch (x) { o.innerHTML = `<p class="t-void">${esc(x.message)}</p>`; return; }
  const A = r.agent.final, R = r.retrieval.final, sys = "המערכת הסופית (+ הרחבת מסמך)", keys = Object.keys(R[sys]);
  const f = A["המערכת המלאה"];
  o.innerHTML = `<p class="lead">על ${f.planted} סעיפים פסולים שנשתלו ב־30 חוזים, הסוכן זיהה ${Math.round(f.recall * 100)}%, עם ${f.false_alarms} אזעקות שווא. לפני השיפורים הוא זיהה ${Math.round(r.history.final_before * 100)}% בלבד.</p>
  <h2>האחזור קובע את איכות הסוכן</h2><p class="hint">אותו סוכן ואותן בדיקות, עם מנוע אחזור אחר. שיעור הסעיפים הפסולים שזוהו.</p><div class="paper bars">${Object.entries(A).map(([n, x]) => `<span>${esc(n)}</span><i class="${n === "המערכת המלאה" ? "sys" : ""}" style="width:${x.recall * 100}%"></i><b>${Math.round(x.recall * 100)}%</b>`).join("")}</div>
  <h2>השוואת שיטות אחזור</h2><p class="hint">20 שאלות יומיומיות מתויגות ידנית, סט סופי. P = דיוק, R = כיסוי.</p><div class="paper scroll"><table><thead><tr><th>שיטה${keys.map(k => `<th class="num">${k}`).join("")}</thead><tbody>${Object.entries(R).map(([n, m]) => `<tr class="${n === sys ? "sys" : ""}"><td>${esc(n)}${keys.map(k => `<td class="num">${m[k].toFixed(2)}`).join("")}`).join("")}</tbody></table></div>
  <h2>מה המספרים לא אומרים</h2><div class="paper"><p>השאלות והסעיפים נכתבו על ידי מפתחי המערכת, גם אלה שבסט הסופי. לכן התוצאות אופטימיות, וחוזה אמיתי יהיה קשה יותר. הסט הסופי נכתב לפני שהורחבו הכללים, ולא שימש לתיקון טעויות.</p><p>כדי לבדוק על ניסוחים של אנשים אחרים, מוסיפים שורות לקובץ <span dir="ltr">eval/external.txt</span> ומריצים שוב.</p></div>`;
}
if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("sw.js");
route();
