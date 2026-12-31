# מגיש: יעקב אשגר
"""מהממצאים לתובנות: מה נבדק ונמצא תקין, מה לא, מה לעשות ומה לא לעשות. נכתב בקוד ולא במודל שפה, כדי שכל שורה תישען על בדיקה."""
import re

from .checks import base, days_in, has
from .contract import canonical

TOPICS = [("הדירה המושכרת", r"^המשכיר (?:משכיר|מסכים להשכיר)"), ("ערבויות ופיקדון", r"פי?קדון|ערבות|ערובה|שטר חוב|בטוח(?:ה|ות)|ערבים"), ("תיקונים", r"תיקון|לתקן|יתקן|תיקונ|ליקוי|תקלה|תחזוקה"), ("כניסה לדירה", r"להיכנס|כניסת|כניסה ל|ביקור"),
          ("סיום מוקדם", r"סיום מוקדם|לסיים|לבטל|ביטול|פינוי מוקדם"), ("הפרה ופינוי", r"הפרה|הפרת|פינוי|לפנות"), ("ביטוח", r"ביטוח|פוליס"), ("שכירות משנה", r"שכירות משנה|שוכר חלופי|להעביר את זכויותיו"),
          ("דמי השכירות", r"דמי ה?שכירות (?:החודשיים |הם |הינם |יהיו |יעמדו )|שכר ה?דירה הוא|ישלם[^.]{0,30}דמי ה?שכירות"), ("חשבונות ותשלומים", r"ארנונה|חשמל|ועד ה?בית"), ("תקופת השכירות", r"תקופת ה?שכירות|לתקופה"),
          ("שינויים בדירה", r"שינוי[^.]{0,30}(?:מושכר|דירה)|שיפורים"), ("שימוש בדירה", r"למטרת מגורים|למגורי|בעלי חיים|לעשן")]


def topic(text):
    """נושא הסעיף: לפי המילים הראשונות (הכותרת), ואם אין שם רמז לפי כל הסעיף."""
    for part in (text[:45], text):
        for name, pat in TOPICS:
            if has(part, pat):
                return name
    return "הוראות כלליות"


def _good(c, t, f, cap, bad):
    """בדיקות שעברו. נרשם כאן רק מה שהמערכת באמת אימתה מול כלל או חישוב, ורק אם אין על אותו סעיף ממצא באותו עניין (bad)."""
    out = []
    if f.deposits and c.id == f.deposits[-1]["clause"] and cap:
        total = sum(d["amount"] for d in f.deposits)
        if total <= cap + 1:
            out.append(("25י(ב)", f"הערובות ({total:,.0f} ₪) לא עוברות את התקרה שבחוק ({cap:,.0f} ₪)."))
    if has(t, r"פי?קדון|ערבות|ערובה") and has(t, r"יוחזר|תוחזר|יושב|תושב") and 0 < max(days_in(t), default=0) <= 60:
        out.append(("25י(ה)", "הערובה חוזרת בתוך 60 ימים לכל היותר, כמו בחוק."))
    if has(t, r"המשכיר[^.]{0,30}יתקן") and 0 < max(days_in(t), default=0) <= 30:
        out.append(("25ח(ב)", "המשכיר מתחייב לתקן ליקויים בתוך 30 ימים לכל היותר, כמו בחוק."))
    if has(t, r"להיכנס|כניסה") and has(t, r"תיאום|בתיאום|שעות מראש|התראה של"):
        out.append(("17", "המשכיר נכנס לדירה בתיאום מראש."))
    if has(t, r"כל צד רשאי (?:לסיים|לבטל)") and max(days_in(t), default=0) >= 90:
        out.append(("25יג", "גם השוכר וגם המשכיר יכולים לסיים מוקדם, והמשכיר מודיע 90 ימים מראש."))
    if f.option_tenant and has(t, r"אופציה|ברירה") and 0 < min(days_in(t), default=0) <= 60:
        out.append(("25יב(ג)", "לשוכר יש אופציה להאריך, ומועד ההודעה תואם את החוק."))
    if has(t, r"אינ\w+ צמוד|לא (?:יוצמד|יהיו צמוד)"):
        out.append(("13(א)", "שכר הדירה אינו צמוד למדד."))
    return [text for sec, text in out if not any(b.startswith(sec) for b in bad)]


DO = {"25י(ב)": "לשלם או להפקיד ערובות רק עד התקרה שבחוק.", "25ח(ב)": "לבקש שהמשכיר יתקן כל ליקוי שלא נגרם משימוש לא סביר.", "25ט(ב)": "לבקש למחוק תשלומים שהחוק מטיל על המשכיר.",
      "25יג(א)": "לבקש זכות יציאה זהה לשני הצדדים, או למחוק את זכות הביטול של המשכיר.", "17": "לסכם שכניסה לדירה היא רק בתיאום מראש.", "13(א)": "לבדוק איך ההצמדה למדד תשפיע על שכר הדירה."}
DONT = {"25י(ג)": "לא להסכים שהמשכיר יקבע לבדו כמה לנכות מהפיקדון.", "25י(ה)": "לא להסכים לעיכוב הפיקדון עד לצביעה, ניקיון או מסמכים.", "25ח(ב)": "לא לשלם על תיקון שלא באשמתך לפני שדרשת מהמשכיר לתקן.",
        "25יג(א)": "לא לעזוב רק כי המשכיר ביקש, לפני שבדקת אם מותר לו לדרוש זאת.", "19 לחוק המקרקעין": "לא להסכים להחלפת מנעול, לניתוק חשמל או לפינוי בלי פסק דין.",
        "8": "לא לוותר מראש על טענות לגבי פגמים או נזקים.", "15(א) לחוק התרופות": "לא להסכים לקנס גבוה בלי תקרה.", "21(ב)": "לא להסכים שמכירת הדירה תסיים את החוזה."}


def _name(clauses):
    """הדירה המושכרת היא הכתובת האחרונה במבוא, אחרי כתובות הצדדים."""
    head = " ".join(c.text for c in clauses if not c.label and c.id < 4) or clauses[0].text
    m = re.findall(r"רחוב ([א-ת][א-ת\"'׳״-]+(?: (?!דירה|קומה|מספר|מס)[א-ת][א-ת\"'׳״-]+)?)[ ,]*(\d{1,3})?", head)
    return f"דירה ברחוב {m[-1][0]} {m[-1][1]}".strip() if m else "חוזה שכירות"


def summarize(clauses, facts, findings, missing, deadlines, by_llm):
    real = [f for f in findings if f.level in ("void", "attention") and f.by != by_llm]
    flagged = {f.clause for f in real}
    label = {c.id: c.label for c in clauses}
    cap = min(facts.rent * facts.months / 3, facts.rent * 3) if facts.rent and facts.months else 0
    verified, quiet = [], []
    for c in clauses:
        for g in _good(c, canonical(c.text), facts, cap, {f.section for f in real if f.clause == c.id}):
            verified.append({"clause": c.id, "label": c.label, "text": g})
        if c.label and c.id not in flagged and c.id not in {v["clause"] for v in verified}:
            quiet.append({"clause": c.id, "label": c.label, "text": topic(c.text)})
    void = sorted({label[f.clause] for f in real if f.level == "void" and label[f.clause]}, key=lambda s: [int(x) if x.isdigit() else 0 for x in s.split(".")])
    secs = [f.section for f in real]
    pick = lambda table: list(dict.fromkeys(table[k] for s in secs for k in (s, base(s)) if k in table))
    do = []
    if real:
        do.append("לשלוח למשכיר את ההודעה המוכנה, ולבקש לתקן לפני החתימה" + (f", קודם כול את {'סעיף' if len(void) == 1 else 'סעיפים'} {', '.join(void)}." if void else "."))
    do += pick(DO)
    if missing:
        do.append("להשלים בחוזה: " + ", ".join(missing) + ".")
    for d in deadlines:
        if "האופציה" in d["title"]:
            do.append(f"לרשום ביומן: עד {'.'.join(str(int(x)) for x in reversed(d['act_by'].split('-')))} להודיע בכתב אם רוצים להאריך.")
    do += ["לצלם את הדירה ביום הכניסה וביום היציאה, ולשמור עותק חתום של החוזה ואישורי תשלום."]
    dont = (["לא לחתום לפני שהתיקונים כתובים בחוזה עצמו. הבטחה בעל פה קשה להוכיח."] if real else []) + pick(DONT)
    if void:
        dont.append("לא להניח שסעיף שמנוגד לחוק מבטל את כל החוזה. שאר הסעיפים עדיין מחייבים.")
    dont.append("לא להסתמך רק על הבדיקה הזאת. סעיף בלי הערות אינו בהכרח תקין, ובמקרה של ספק כדאי לשאול עורך דין.")
    return {"title": _name(clauses), "verified": verified, "quiet": quiet, "do": do, "dont": dont, "cap": round(cap)}
