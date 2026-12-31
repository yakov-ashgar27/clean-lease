# מגיש: יעקב אשגר
"""דוח PDF מעוצב מתוך ניתוח שכבר נעשה. השרת לא שומר אותו: הנתונים מגיעים מהמכשיר, והקובץ חוזר אליו."""
from html import escape
from pathlib import Path

FONTS = Path(__file__).resolve().parent / "fonts"
FACES = [("RubikHe", "rubik-hebrew", 400), ("RubikHe", "rubik-hebrew", 700), ("RubikLa", "rubik-latin", 400), ("RubikLa", "rubik-latin", 700), ("SecHe", "secular-hebrew", 400), ("SecLa", "secular-latin", 400)]

CSS = "".join(f'@font-face{{font-family:{n};src:url("{f}-{w}.ttf");font-weight:{w}}}' for n, f, w in FACES) + """
@page{size:A4;margin:17mm 16mm 18mm;@bottom-right{content:"חוזה נקי · כלי עזר, לא ייעוץ משפטי";font:8.5pt RubikHe,RubikLa;color:#4b656b}@bottom-left{content:"עמוד " counter(page) " מתוך " counter(pages);font:8.5pt RubikHe,RubikLa;color:#4b656b}}
@page:first{margin-top:0}
*{box-sizing:border-box}body{margin:0;font:400 10.5pt/1.55 RubikHe,RubikLa;color:#10292f}h1,h2,h3{font-family:SecHe,SecLa;font-weight:400;line-height:1.2;margin:0}
.top{margin:0 -16mm;padding:13mm 16mm 9mm;background:#a9dcf0}.top small{font-size:10pt;font-weight:700}.top h1{font-size:27pt;margin:2mm 0 1mm}.top p{margin:0;font-size:11.5pt}
.tiles{display:flex;gap:4mm;margin:6mm 0 0}.tile{flex:1;border:1.6pt solid #10292f;border-radius:9pt 9pt 3pt 3pt;padding:2.5mm 4mm}.tile b{font:400 21pt/1.1 SecHe,SecLa;display:block}.void{background:#ff8487}.attention{background:#ffb571}.ok{background:#ffe27a}
h2{font-size:16pt;margin:8mm 0 3mm;break-after:avoid}
table{width:100%;border-collapse:collapse}td{padding:1.8mm 0;border-bottom:.6pt solid #cfdfdd;vertical-align:top}td:first-child{color:#4b656b;width:42mm}
.two{display:flex;gap:5mm;margin-top:7mm}.box{flex:1;border-radius:9pt;padding:4.5mm 5mm}.box h2{margin:0 0 2mm}.do{background:#dcf3ea}.dont{background:#ffe4e2}.box ul{margin:0;padding:0 4.5mm 0 0}.box li{margin:0 0 1.8mm}
.f{border:.8pt solid #cfdfdd;border-radius:9pt;margin:0 0 5mm;overflow:hidden;break-inside:avoid}.f .h{display:flex;gap:4mm;align-items:center;padding:3mm 4.5mm;break-after:avoid;break-inside:avoid}.f.v .h{background:#ffe4e2}.f.a .h{background:#ffe9cf}.f.i .h{background:#f1f7f6}
.no{width:11mm;height:11mm;flex:none;border:1.5pt solid #10292f;border-radius:6pt 6pt 2pt 2pt;text-align:center;font-weight:700;line-height:10mm}.h small{display:block;font-weight:700}.v small{color:#b3202a}.a small{color:#934700}.i small{color:#4b656b}.h h3{font-size:13pt}
.b{padding:3mm 4.5mm 4mm}.b p{margin:0 0 2mm}.q{color:#3b545a;border-right:2.4pt solid #cfdfdd;padding-right:3mm}.new{background:#dcf3ea;border-radius:7pt;padding:2.5mm 3.5mm;break-inside:avoid}.law{font-size:9pt;color:#4b656b}
.l{margin:0;padding:0;list-style:none}.l li{display:flex;gap:4mm;padding:1.8mm 0;border-bottom:.6pt solid #cfdfdd;break-inside:avoid}.l b{flex:none;width:21mm}
.chips span{display:inline-block;background:#f1f7f6;border-radius:6pt;padding:1mm 3mm;margin:0 0 2mm 2mm}.note{background:#fff1c2;border-radius:8pt;padding:3mm 4.5mm;break-inside:avoid}.letter{break-inside:avoid;white-space:pre-wrap;border:.8pt solid #cfdfdd;border-radius:9pt;padding:5mm 6mm}"""


def _d(iso):
    iso = str(iso)
    y, m, d = map(int, iso.split("-"))
    return f"{d} ב{['ינואר', 'פברואר', 'מרץ', 'אפריל', 'מאי', 'יוני', 'יולי', 'אוגוסט', 'ספטמבר', 'אוקטובר', 'נובמבר', 'דצמבר'][m - 1]} {y}"


def _cut(s, n=650):
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def html(r) -> str:
    e = lambda s: escape(str(s))
    s, f = r.summary, r.facts
    label = {c.id: c.label or "פתיחה" for c in r.clauses}
    text = {c.id: c.text for c in r.clauses}
    real = [x for x in r.findings if x.level != "info" and x.by != "מודל שפה"]
    notes = [x for x in r.findings if x not in real]
    n = {lv: sum(x.level == lv for x in real) for lv in ("void", "attention")}
    head = "עוד לא חותמים" if n["void"] else "כמעט אפשר לחתום" if n["attention"] else "המסמך לא זוהה כחוזה שכירות" if r.reason.startswith("המסמך לא זוהה") else "לא נמצאו בעיות בחוזה"
    sub = "יש בחוזה סעיפים שמנוגדים לחוק. כדאי לתקן אותם לפני החתימה." if n["void"] else "כדאי לתקן כמה סעיפים לפני החתימה." if n["attention"] else "ייתכן שיש סעיפים שהמערכת לא מכירה, ולכן כדאי לקרוא שוב לפני החתימה."
    facts = []
    if f.rent:
        facts.append(("שכר דירה", f"{f.rent:,.0f} ₪ לחודש"))
    if f.start and f.end:
        facts.append(("תקופה", f"{_d(f.start)} עד {_d(f.end)}" + (f" ({f.months:g} חודשים)" if f.months else "")))
    if f.deposits:
        facts.append(("ערובות", " + ".join(f"{d.kind} {d.amount:,.0f} ₪" for d in f.deposits) + (f". התקרה בחוק: {s.cap:,} ₪" if s.cap else "")))
    li = lambda xs: "<ul>" + "".join(f"<li>{e(x)}</li>" for x in xs) + "</ul>"
    rows = lambda xs: '<ul class="l">' + "".join(f"<li><b>סעיף {e(x.label)}</b><span>{e(x.text)}</span></li>" for x in xs) + "</ul>"
    kind = {"void": ("v", "void", "מנוגד לחוק"), "attention": ("a", "attention", "כדאי לתקן"), "info": ("i", "", "לידיעה")}

    def card(x):
        c, bg, k = kind[x.level]
        if x.by == "מודל שפה":
            c, bg, k = "i", "", "הערה של מודל השפה, כדאי לבדוק"
        lb = label.get(x.clause, "")
        no = f'<div class="no {bg}">{e(lb)}</div>' if len(lb) <= 4 else ""
        fix = f'<div class="new"><b>כדאי לכתוב במקום:</b> {e(x.fix)}</div>' if x.fix else ""
        return f'<div class="f {c}"><div class="h">{no}<div><small>{k}</small><h3>{e(x.title)}</h3></div></div><div class="b"><p>{e(x.why)}</p><p class="q"><b>כתוב בחוזה:</b> {e(_cut(text.get(x.clause, "")))}</p>{fix}<p class="law" style="margin:2mm 0 0">המקור: סעיף {e(x.section)}{"" if " לחוק" in x.section else " לחוק השכירות והשאילה"}</p></div></div>'
    out = [f'<div class="top"><small>חוזה נקי · דוח בדיקת חוזה שכירות · {_d(r.date)}</small><h1>{head}</h1><p><b>{e(r.title)}.</b> {sub}</p>'
           f'<div class="tiles"><div class="tile void"><b>{n["void"]}</b>מנוגדים לחוק</div><div class="tile attention"><b>{n["attention"]}</b>כדאי לתקן</div><div class="tile ok"><b>{len(s.verified)}</b>בדיקות שעברו</div></div></div>']
    if facts:
        out.append("<h2>החוזה בקצרה</h2><table>" + "".join(f"<tr><td>{a}</td><td><b>{e(b)}</b></td></tr>" for a, b in facts) + "</table>")
    out.append(f'<div class="two"><div class="box do"><h2>מה לעשות</h2>{li(s.do)}</div><div class="box dont"><h2>מה לא לעשות</h2>{li(s.dont)}</div></div>')
    if r.reason:
        out.append(f'<p class="note" style="margin-top:6mm">{e(r.reason)}</p>')
    if real:
        out.append("<h2>מה לא תקין, ואיך לתקן</h2>" + "".join(map(card, real)))
    if s.verified:
        out.append("<h2>מה נבדק ונמצא תקין</h2>" + rows(s.verified))
    if s.quiet:
        out.append('<h2>סעיפים בלי הערות</h2><p>המערכת לא מצאה בהם בעיה. זה לא אישור שהם תקינים.</p><p class="chips">' + "".join(f"<span><b>{e(x.label)}</b> {e(x.text)}</span>" for x in s.quiet) + "</p>")
    if notes:
        out.append("<h2>הערות נוספות</h2>" + "".join(map(card, notes)))
    if r.missing:
        out.append(f'<h2>מה חסר בחוזה</h2><p class="note">{e(", ".join(r.missing))}. החוק מונה את הפרטים האלה בתוספת השנייה.</p>')
    if r.deadlines:
        out.append('<h2>תאריכים חשובים</h2><ul class="l">' + "".join(f"<li><b style='width:36mm'>{_d(d.date)}</b><span><b style='width:auto'>{e(d.title)}</b><br>{e(d.note)}</span></li>" for d in r.deadlines) + "</ul>")
    if r.message:
        out.append(f'<h2>הודעה מוכנה למשכיר</h2><div class="letter">{e(r.message)}</div>')
    return f'<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8"><title>{e(r.title)}, דוח בדיקה</title><style>{CSS}</style></head><body>{"".join(out)}</body></html>'


def pdf(r) -> bytes:
    import logging

    from weasyprint import HTML
    from weasyprint.urls import URLFetcher, URLFetcherResponse
    for name in ("weasyprint", "fontTools"):              # הספריות רושמות עשרות שורות לכל דוח
        logging.getLogger(name).setLevel(logging.ERROR)

    class Fonts(URLFetcher):
        """הדוח לא טוען שום דבר מהרשת, גם אם הטקסט של החוזה מנסה."""
        def fetch(self, url, headers=None):
            p = FONTS / url.rsplit("/", 1)[-1]
            if p.suffix != ".ttf" or not p.is_file():
                raise ValueError("משאב חסום")
            return URLFetcherResponse(url, p.read_bytes(), {"Content-Type": "font/ttf"})

    return HTML(string=html(r), base_url=FONTS.as_uri() + "/", url_fetcher=Fonts()).write_pdf()
