# מגיש: יעקב אשגר
"""קריאת חוזה: חילוץ טקסט מקובץ או מצילום, חלוקה לסעיפים וזיהוי העובדות (סכומים, תאריכים, ערובות)."""
import calendar
import io
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from .corpus import Chunk
from .text import normalize

NUM = {"אחד": 1, "אחת": 1, "חודשיים": 2, "שני": 2, "שתי": 2, "שניים": 2, "שלושה": 3, "שלוש": 3, "ארבעה": 4, "ארבע": 4, "חמישה": 5, "חמש": 5,
       "שישה": 6, "שש": 6, "שבעה": 7, "שבע": 7, "שמונה": 8, "תשעה": 9, "תשע": 9, "עשרה": 10, "עשר": 10, "שנים עשר": 12, "שניים עשר": 12,
       "ארבעה עשר": 14, "עשרים וארבעה": 24, "שלושים": 30, "ארבעים וחמישה": 45, "שישים": 60, "תשעים": 90, "מאה ועשרים": 120, "מאה עשרים": 120}
NUM_RE = r"(\d[\d,]*(?:\.\d+)?|" + "|".join(sorted(NUM, key=len, reverse=True)) + ")"
ILS = r'(?:ש"ח|שקלים(?: חדשים)?|שקל|₪|nis|ils)'
DATE = r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})"


def num(s):
    s = s.strip()
    return float(NUM[s]) if s in NUM else float(s.replace(",", ""))


@dataclass
class Clause:
    id: int
    label: str
    text: str


@dataclass
class Facts:
    rent: float | None = None
    start: date | None = None
    end: date | None = None
    months: float | None = None
    deposits: list = field(default_factory=list)   # [{clause, kind, amount}]
    linked: bool = False
    option_tenant: bool = False
    option_landlord: bool = False
    relative: bool = False
    special: str = ""                               # סוג דירה שהסימן לא חל עליה

    def as_dict(self):
        d = dict(self.__dict__)
        d["start"], d["end"] = (x.isoformat() if x else None for x in (self.start, self.end))
        return d


def read_file(name: str, data: bytes) -> str:
    ext = name.lower().rsplit(".", 1)[-1]
    if ext == "docx":
        import docx
        d = docx.Document(io.BytesIO(data))
        parts = [p.text for p in d.paragraphs]
        parts += [" | ".join(c.text for c in r.cells) for t in d.tables for r in t.rows]
        return "\n".join(parts)
    if ext == "pdf":
        import pypdfium2
        pdf = pypdfium2.PdfDocument(data)
        if len(pdf) > 30:
            raise ValueError("הקובץ ארוך מ־30 עמודים.")
        text = "\n".join(p.get_textpage().get_text_range() for p in pdf)
        if len(re.findall(r"[א-ת]", text)) > 80:
            return fix_pdf(text)
        return "\n".join(ocr(p.render(scale=2.5).to_pil()) for p in list(pdf)[:12])   # PDF סרוק
    if ext in ("png", "jpg", "jpeg", "webp"):
        from PIL import Image, ImageOps
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > 60_000_000:
            raise ValueError("התמונה גדולה מדי.")
        return ocr(ImageOps.exif_transpose(img))
    if ext in ("txt", "md"):
        return data.decode("utf-8", "replace")
    raise ValueError("סוג הקובץ לא נתמך. אפשר להעלות Word, PDF, טקסט או תמונה.")


def fix_pdf(t: str) -> str:
    """ב־PDF עברי מספר הסעיף מתהפך (".5 השוכר") והסוגריים מתחלפים."""
    t = re.sub(r"(?m)^\s*\.(\d{1,2}(?:\.\d{1,2})*)(?=\s+\S)", r"\1.", t.replace("\r", ""))
    return re.sub(r"(\S)\) ([^()\n]{1,60})\(", r"\1 (\2)", t)


def ocr(img) -> str:
    import pytesseract
    img = img.convert("L")
    if max(img.size) > 3500:
        img.thumbnail((3500, 3500))
    elif max(img.size) < 2400:
        z = 2400 / max(img.size)
        img = img.resize((round(img.width * z), round(img.height * z)))
    # עברית בלבד: יחד עם אנגלית המנוע קורא לפעמים מילה עברית באותיות לטיניות ("אם" הופך ל־DX)
    return fix_ocr(pytesseract.image_to_string(img, lang="heb", config="--psm 6", timeout=90))


def fix_ocr(t: str) -> str:
    """טעויות קבועות של זיהוי עברית: גרשיים שנקראו כ־יי, ורעש של מסך או שוליים."""
    t = re.sub(r"[\u200e\u200f\u0591-\u05c7]", lambda m: m[0] if m[0] == "־" else "", t)
    t = re.sub(r"(?<=\d)(\s*)ש(?:יי|י|''|״|\"|'){1,2}ח\b|(?<=\d)(\s*)שח\b", ' ש"ח', t)
    t = re.sub(r"\bת(?:יי|י|''|״|\"|'){1,2}ז\b", 'ת"ז', t)
    t = re.sub(r"(\d\s*ב)מר(?:[^\sא-ת\d]|\b)(?=\s*\d{4})", r"\1מרץ", t)
    return "\n".join(ln for ln in t.split("\n") if not ln.strip() or re.search(r"[א-ת]{2,}", ln))


HEAD = re.compile(r"^\s*(?:סעיף\s+)?((?:\d{1,2}|[א-ת])(?:\.\d{1,2}){0,2})\s*[.):\-](?!\d)\s*(?=\S)")
SUB = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){1,2})[.)]?\s+(?=\S)")


ROLES = [(r"\b(ו|ש|כש)?(ה|ל|ב|מ)?(?:בעלי? ה(?:דירה|בית|נכס)|בעלת ה(?:דירה|בית|נכס)|בעלים)\b", "משכיר"), (r"\b(ו|ש|כש)?(ה|ל|ב|מ)?(?:דייר|שוכרת|שוכרים)\b", "שוכר"),
         (r"\b(ו|ש|כש)?(ה|ל|ב|מ)?(?:משכירה|משכירים)\b", "משכיר")]


# "בעלת הדירה תחליט" ו"השוכרים ישלמו" הופכים ל"המשכיר יחליט" ו"השוכר ישלם". רק פעלים שמופיעים בחוזי שכירות.
FEM = re.compile(r"\b(ו|ש|כש)?ת(רצה|חליט|ודיע|בדוק|נכה|חזיר|תקן|מכור|בקש|דרוש|חלט|ממש|בטל|חתום|אשר|עביר|מסור)\b")
PLURAL = re.compile(r"\b(ו|ש|כש)?י(שלמ|תקנ|חזיר|מסר|ודיע|בטח|שתתפ|ממנ|רכש|פנ|דאג|בצע)ו\b")
FINAL = {"שלמ": "שלם", "תקנ": "תקן", "מסר": "מסור", "שתתפ": "שתתף", "ממנ": "ממן", "רכש": "רכוש", "פנ": "פנה"}


def canonical(t: str) -> str:
    """מאחד כינויים של הצדדים ("בעל הדירה", "הדייר") למונחי החוק, כדי שהבדיקות לא יהיו תלויות בניסוח."""
    for pat, role in ROLES:
        t = re.sub(pat, lambda m: (m.group(1) or "") + ((m.group(2) or "ה")) + role, t)
    t = FEM.sub(lambda m: f"{m[1] or ''}י{m[2]}", t)
    t = PLURAL.sub(lambda m: f"{m[1] or ''}י{FINAL.get(m[2], m[2])}", t)
    return re.sub(r"\bלהמשכיר\b", "למשכיר", t)


def split_clauses(text: str) -> list[Clause]:
    text = normalize(text).replace("\r", "")
    lines = [re.sub(r"^\.(\d{1,2}) (?=[א-ת])", r"\1. ", ln.strip()) for ln in text.split("\n") if not re.search(r"\bPage \d+ of \d+|\d+ of \d+ Page\b|^\s*עמוד \d+ מתוך \d+\s*$", ln)]
    out, cur, label = [], [], ""

    def flush():
        t = re.sub(r"\s+", " ", " ".join(cur)).strip()
        if len(t) >= 12:
            out.append(Clause(len(out) + 1, label or "", t))

    numbered = sum(bool(HEAD.match(x) or SUB.match(x)) for x in lines) >= 3
    last, signed = 0, False
    second = any(re.match(r"2[.)]?\s+[א-ת]", x) for x in lines)
    for ln in lines:
        if not last and second and re.match(r"1\s+[א-ת]", ln):          # OCR הפיל את הנקודה שאחרי הסעיף הראשון
            ln = "1. " + ln[1:].strip()
        m = re.match(r"(\d{1,2})([.)]?)\s+(?=[א-ת])", ln)          # OCR מפיל לפעמים ספרה או נקודה: אחרי 9 מופיע "0."
        if m and last and int(m[1]) != last + 1 and m[2] and int(m[1]) == (last + 1) % 10 and last >= 9:
            ln = f"{last + 1}. {ln[m.end():]}"
        elif m and not m[2] and last and int(m[1]) == last + 1:
            ln = f"{m[1]}. {ln[m.end():]}"
        m = re.match(r"(\d{1,2})[.)]\s", ln)
        last = int(m[1]) if m else last
        if re.match(r"(?:ו?לראיה|_{4,}|חתימות|חתימת (?:ה|ו)?(?:משכיר|שוכר|צד|ערב|עד|מאשר))", ln):      # שורת החתימה אינה חלק מהסעיף האחרון
            flush()
            cur, label = [], ""
        if signed:
            cur.append(ln)
            continue
        if last and re.match(r"(?:תאריך|ה?(?:משכיר|שוכר)(?:ה|ים|ות)?|בעלת? ה(?:דירה|בית|נכס))\s*:", ln):       # "המשכיר: שם" אחרי הסעיפים הוא בלוק החתימות
            flush()
            cur, label, signed = [ln], "", True
            continue
        m = SUB.match(ln) or HEAD.match(ln)
        if not ln and numbered and label:            # בצילום יש שורה ריקה בין כותרת הסעיף לגוף שלו
            continue
        if m or not ln or not numbered:
            if m or cur and (not ln or not numbered):
                flush()
                cur, label = [], (m.group(1) if m else "")
            if m:
                ln = ln[m.end():]
        if ln:
            cur.append(ln)
    flush()
    return out


def as_chunks(clauses) -> list[Chunk]:
    """סעיפי החוזה נכנסים לאינדקס משלהם, כך שאפשר לאחזר גם מהחוזה."""
    return [Chunk(f"חוזה {c.label or c.id}", c.text, c.text, (str(c.id),), "", "חוזה") for c in clauses]


MONTHS = {"ינואר": 1, "פברואר": 2, "מרץ": 3, "מרס": 3, "אפריל": 4, "מאי": 5, "יוני": 6, "יולי": 7, "אוגוסט": 8, "ספטמבר": 9, "אוקטובר": 10, "נובמבר": 11, "דצמבר": 12}
WORD_DATE = re.compile(rf"(?<!\d)(\d{{1,2}})\s*[בל]?-?\s*({'|'.join(MONTHS)})\s*[.,]?\s*(\d{{4}})")      # ב־PDF הנקודה עוברת לפעמים לפני השנה


def _digits(t):
    """'1 בינואר 2027' הופך ל־'1.1.2027'."""
    return WORD_DATE.sub(lambda m: f"{m[1]}.{MONTHS[m[2]]}.{m[3]} ", t)


def _date(m):
    try:
        y = int(m[2])
        return date(y + 2000 if y < 100 else y, int(m[1]), int(m[0]))
    except ValueError:
        return None


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def extract_facts(clauses: list[Clause]) -> Facts:
    f = Facts()
    for c in clauses:
        t = _digits(c.text)
        if f.rent is None and re.search(r"דמי ה?שכירות|שכר ה?דירה", t):
            m = re.search(NUM_RE + r"\s*" + ILS + r"[^.]{0,25}(?:לחודש|חודשי|מדי חודש|בכל חודש)", t) or \
                re.search(r"(?:חודשי\w*|לחודש)[^.]{0,40}?" + NUM_RE + r"\s*" + ILS, t) or \
                (re.search(NUM_RE + r"\s*" + ILS, t) if re.search(r"חודש", t) else None)
            if m and num(m.group(1)) >= 300:
                f.rent = num(m.group(1))
        if re.search(r"תקופת ה?שכירות|לתקופה|תקופה", t):
            term = t
            ds = [d for d in map(_date, re.findall(DATE, t)) if d]
            if re.search(r"אופציה|ברירה|הארכ", t) and (f.months or f.start or len(ds) < 2):      # תאריכי ההארכה אינם תקופת השכירות
                ds, term = [], ""
            if len(ds) >= 2 and ds[1] > ds[0] and not f.end:
                f.start, f.end = ds[0], ds[1]
            elif ds and not f.start and not f.end:
                if re.search(r"(?:עד|תסתיים|יסתיים|תום)\D{0,25}$", t[: re.search(DATE, t).start()]):      # רק תאריך הסיום נקרא
                    f.end = ds[0]
                else:
                    f.start = ds[0]
            m = re.search(r"(?:תקופ\w+|למשך|בת|של)[^.\d]{0,25}?" + NUM_RE + r"\s*חודשים", term)
            if m and not f.months:
                f.months = num(m.group(1))
            elif not f.months and re.search(r"(?:של|בת|למשך|היא|הינה|תהיה)\s+שנה", term):
                f.months = 12
            elif not f.months and re.search(r"(?:של|בת|למשך|היא|הינה|תהיה)\s+שנתיים", term):
                f.months = 24
        if re.search(r"(?<!א)צמוד|הצמדה|מדד", t):
            f.linked = True
        if re.search(r"אופציה|ברירה|להאריך|הארכ", t):
            f.option_landlord |= bool(re.search(r"למשכיר[^.]{0,40}(?:אופציה|ברירה|זכות|אפשרות)|המשכיר (?:יהיה |יהא )?רשאי להאריך", t))
            f.option_tenant |= bool(re.search(r"לשוכר[^.]{0,40}(?:אופציה|ברירה|זכות|אפשרות)|השוכר (?:יהיה |יהא )?רשאי להאריך", t))
        if re.search(r"קרוב(?:י|ת)? משפחה|(?:בנו|בתו|אחיו|אחותו|אביו|אמו|הוריו) של ה(?:משכיר|שוכר)", t) and not re.search(r"אינ[םו]|לא", t):
            f.relative = True
        m = re.search(r"מעונות (?:ה)?סטודנטים|דיור מוגן|בית מלון|למטרת נופש|דייר מוגן|דמי מפתח", t)
        if m and not re.search(r"(?:לא|אינ\w+)[^.]{0,40}(?:דייר מוגן|דמי מפתח|נופש)|חוק הגנת הדייר[^.]{0,30}(?:לא|אינ)", t):
            f.special = m.group(0)
    if f.start and f.months and not f.end:
        f.end = add_months(f.start, int(f.months)) - timedelta(days=1)
    if f.end and f.months and not f.start:
        f.start = add_months(f.end + timedelta(days=1), -int(f.months))
    if f.start and f.end:
        days = (f.end - f.start).days + 1
        whole = next((n for n in range(1, 181) if add_months(f.start, n) - timedelta(days=1) == f.end or add_months(f.start, n) == f.end), None)
        f.months = whole or round(days / 30.44, 1)
    for c in clauses:
        f.deposits += _deposits(c, f.rent)
    return f


def _deposits(c: Clause, rent):
    """ערובות שכרוכות בהוצאה כספית: מזומן, פיקדון, ערבות בנקאית. שטר חוב וערבים אישיים לא נספרים."""
    out = []
    for m in re.finditer(r"ערבות בנקאית|פי?קדון|במזומן|ערבות מ(?:חברת )?ביטוח|ערבות מבטח", c.text):
        kind = m.group(0)
        if kind == "במזומן" and (re.search(r"פי?קדון", c.text) or not re.search(r"ביטחון|בטחון|ערובה|בטוח|להבטחת", c.text)):
            continue
        seg = c.text[m.start(): m.end() + 110]
        nxt = re.search(r"ערבות בנקאית|פי?קדון|שטר חוב|צ'ק", seg[len(kind):])
        if nxt:
            seg = seg[: len(kind) + nxt.start()]
        a = re.search(NUM_RE + r"\s*" + ILS, seg)
        b = re.search(NUM_RE + r"?\s*(?:חודשי (?:ה)?שכירות|חודשי (?:ה)?שכר|חודשים של שכירות|דמי שכירות של " + NUM_RE + r" חודשים)", seg)
        w = re.search(r"חודשיים", seg)
        amount = num(a.group(1)) if a else None
        if amount is None and rent:
            if b and (b.group(1) or b.group(2)):
                amount = num(b.group(1) or b.group(2)) * rent
            elif w:
                amount = 2 * rent
            elif re.search(r"חודש שכירות|חודש אחד", seg):
                amount = rent
        if amount and not any(o["kind"] == kind and abs(o["amount"] - amount) < 1 for o in out):
            out.append({"clause": c.id, "kind": kind, "amount": amount})
    return out
