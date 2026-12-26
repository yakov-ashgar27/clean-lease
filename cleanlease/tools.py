"""הכלים שהסוכן יכול להפעיל. search_law הוא ה־RAG; cpi_linkage ו־date_info פונים ל־API חיצוניים אמיתיים."""
import json
import time
from datetime import date, timedelta
from functools import lru_cache

import httpx

from .corpus import SOURCE_URL, other_laws, section_map
from .retrieval import Retriever

CBS = "https://api.cbs.gov.il/index/data/calculator/120010"
HEBCAL = "https://www.hebcal.com/hebcal"
DAYS = ["יום שני", "יום שלישי", "יום רביעי", "יום חמישי", "יום שישי", "שבת", "יום ראשון"]
_cache: dict = {}


@lru_cache
def law_index(corpus: str = "all") -> Retriever:
    """"all" לשאלות (כולל סעיפים מחוקים אחרים), "expanded" לסעיפי חוזה (חוק השכירות בלבד)."""
    return Retriever(corpus)


def search_clause(text: str, k: int, **kw) -> dict:
    """סעיף חוזה הוא שאילתה ארוכה בלשון משפטית: שם תלת־אות מוסיף רעש, ולכן הוא מופעל רק בשאלות."""
    return law_index("expanded").search(text, k=k, use_ngram=False, **kw)


def _get(url, params, ttl=12 * 3600):
    key = url + json.dumps(params, sort_keys=True)
    if key in _cache and time.time() - _cache[key][0] < ttl:
        return _cache[key][1]
    r = httpx.get(url, params=params, timeout=12, follow_redirects=True)
    r.raise_for_status()
    data = r.json()
    if len(_cache) > 500:
        _cache.clear()
    _cache[key] = (time.time(), data)
    return data


def search_law(query: str, k: int = 6, feedback: bool = False, clause: bool = False) -> dict:
    """אחזור מתוך חוק השכירות והשאילה (RAG). מחזיר את הקטעים הרלוונטיים ביותר עם מספר הסעיף והנוסח המלא."""
    query, k = query[:1500], max(1, min(k, 10))
    r = search_clause(query, k, prf=feedback) if clause else law_index().search(query, k=k, prf=feedback)
    return {"ok": True, **r}


def read_section(section: str) -> dict:
    """קריאת סעיף שלם מהחוק לפי מספרו, למשל 25י. זמינים גם: 19 לחוק המקרקעין, 15(א) לחוק התרופות, 4(9) לחוק החוזים האחידים."""
    o = other_laws().get(section.removeprefix("סעיף ").strip())
    if o:
        return {"ok": True, "section": o.id, "title": o.title, "text": o.text, "url": o.meta["url"]}
    s = section_map().get(section.replace("סעיף", "").strip())
    if not s:
        return {"ok": False, "error": f"אין במאגר סעיף {section}"}
    return {"ok": True, "section": s.id, "title": s.title, "text": s.body, "url": SOURCE_URL}


def guarantee_cap(monthly_rent: float, months: float, requested: float = 0) -> dict:
    """תקרת הערובות לפי סעיף 25י(ב): הנמוך מבין שליש מדמי השכירות לכל התקופה לבין שלושה חודשי שכירות."""
    if monthly_rent <= 0 or months <= 0:
        return {"ok": False, "error": "צריך שכר דירה ותקופה חיוביים"}
    third, three = monthly_rent * months / 3, monthly_rent * 3
    cap = min(third, three)
    return {"ok": True, "third_of_period": round(third), "three_months": round(three), "cap": round(cap), "requested": round(requested),
            "excess": max(0, round(requested - cap)), "exceeds": requested > cap + 1}


def cpi_linkage(amount: float, from_date: str, to_date: str = "") -> dict:
    """הצמדה למדד המחירים לצרכן, דרך ה־API של הלשכה המרכזית לסטטיסטיקה. תאריכים בפורמט YYYY-MM-DD."""
    try:
        a, b = date.fromisoformat(from_date), date.fromisoformat(to_date) if to_date else date.today()
        fmt = lambda d: d.strftime("%m-%d-%Y")
        r = _get(f"{CBS}", {"value": amount, "date": fmt(a), "toDate": fmt(b), "format": "json", "download": "false"})["answer"]
        return {"ok": True, "amount": amount, "linked_amount": r["to_value"], "change_percent": r["change_percent"],
                "from_index": r["from_index_date"], "to_index": r["to_index_date"], "source": "הלמ״ס, מדד המחירים לצרכן"}
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
        return {"ok": False, "error": f"שירות המדד של הלמ״ס לא זמין כרגע ({type(e).__name__})"}


def _holidays(y, m):
    d = _get(HEBCAL, {"v": 1, "cfg": "json", "maj": "on", "min": "off", "mod": "off", "nx": "off", "year": y, "month": m, "i": "on", "lg": "he"}, 30 * 86400)
    return {i["date"]: i.get("hebrew", i["title"]) for i in d["items"] if i.get("yomtov")}


def date_info(day: str) -> dict:
    """בודק אם תאריך נופל בשבת או בחג (API של Hebcal) ומחזיר את יום העסקים האחרון שלפניו."""
    try:
        d = date.fromisoformat(day)
    except ValueError:
        return {"ok": False, "error": "תאריך לא תקין"}
    try:
        def off(x):
            return "שבת" if x.weekday() == 5 else _holidays(x.year, x.month).get(x.isoformat(), "יום שישי" if x.weekday() == 4 else "")
        why, b = off(d), d
        while off(b):
            b -= timedelta(days=1)
        return {"ok": True, "date": day, "weekday": DAYS[d.weekday()], "closed": why, "act_by": b.isoformat(), "act_by_weekday": DAYS[b.weekday()], "source": "Hebcal"}
    except (httpx.HTTPError, KeyError, ValueError) as e:
        b = d
        while b.weekday() in (4, 5):
            b -= timedelta(days=1)
        return {"ok": False, "date": day, "act_by": b.isoformat(), "error": f"לוח החגים לא זמין כרגע ({type(e).__name__}), נבדקו רק שישי ושבת"}


def days_before(day: str, days: int) -> dict:
    """מחשב תאריך שחל מספר ימים לפני תאריך נתון (מספר שלילי: אחריו). למשל, מועד הודעה 60 יום לפני סוף החוזה."""
    try:
        return {"ok": True, "date": (date.fromisoformat(day) - timedelta(days=days)).isoformat()}
    except (ValueError, OverflowError):
        return {"ok": False, "error": "תאריך לא תקין"}


TOOLS = [search_law, read_section, guarantee_cap, cpi_linkage, date_info, days_before]
