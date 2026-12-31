# מגיש: יעקב אשגר
"""תיקון שגיאות כתיב בשאלה, במודל הערוץ הרועש:  argmax P(מילה) · P(שגיאה | מילה).

1. יצירת מועמדים: אינדקס של תלת־אותיות, וסינון לפי מקדם Jaccard ומרחק עריכה (Damerau-Levenshtein) עד 2.
2. בחירה: שכיחות המילה בעברית (models/lexicon.npz) כפול הסיכוי לשגיאה מהסוג הזה."""
import math
import re
from collections import Counter, defaultdict
from functools import lru_cache

import numpy as np

from .semantic import MODELS
from .text import normalize

PAIRS = [set(p) for p in ("טת", "כק", "כח", "אע", "אה", "סש", "בו", "צז", "םן")]      # אותיות שנשמעות דומה או מתבלבלות
KEYS = ("קראטוןםפ", "שדגכעיחלךף", "זסבהנמצתץ")                                            # שורות המקלדת
PREFIX = "והבלמשכ"
SAFE = 3                                                                                    # מילים של עד 3 אותיות לא מתקנים
CONFIDENT = -14.5                                                                           # מתחת לציון הזה לא מציעים תיקון


def distance(a: str, b: str, limit: int = 3) -> int:
    """מרחק עריכה: הוספה, מחיקה, החלפה והיפוך של שתי אותיות סמוכות. תכנון דינמי."""
    if abs(len(a) - len(b)) >= limit:
        return limit
    prev, cur = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev2, prev, cur = prev, cur, [i]
        for j, y in enumerate(b, 1):
            v = min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                v = min(v, prev2[j - 2] + 1)
            cur.append(v)
        if min(cur) >= limit:
            return limit
    return min(cur[-1], limit)


def _near_keys(x, y):
    return any(x in r and y in r and abs(r.index(x) - r.index(y)) == 1 for r in KEYS)


def error_cost(typed: str, word: str) -> float:
    """מינוס לוג של P(שגיאה | מילה), בקירוב: אם קריאה (י/ו), אות דומה, מקש סמוך או היפוך סבירים יותר משגיאה אחרת."""
    d = distance(typed, word)
    cost = 4.6 * d
    if len(typed) != len(word):
        long, short = (typed, word) if len(typed) > len(word) else (word, typed)
        if any(long[:i] + long[i + 1:] == short and (long[i] in "יו" or i and long[i] == long[i - 1]) for i in range(len(long))):
            cost -= 2.6
    elif d == 1:
        diff = [(x, y) for x, y in zip(typed, word) if x != y]
        if len(diff) == 2 or {*diff[0]} in PAIRS or _near_keys(*diff[0]):
            cost -= 1.8
    return cost


class Speller:
    """מתקן רק אל מילים מעולם השכירות: תיקון אחר לא עוזר לחיפוש, ועלול לקלקל שאלה תקינה."""
    def __init__(self, domain, floor=25):
        z = np.load(MODELS / "lexicon.npz")
        self.count = {w: c for w, c in zip(z["words"].tolist(), z["count"].tolist()) if c >= floor or len(w) <= SAFE}
        self.total = sum(self.count.values())
        self.domain = {w: n for w, n in domain.items() if len(w) >= SAFE}
        self.size = sum(self.domain.values())
        self.index = defaultdict(list)
        for w in self.domain:
            for g in self._grams(w):
                self.index[g].append(w)

    @staticmethod
    def _grams(w):
        w = f"_{w}_"
        return {w[i:i + 2] for i in range(len(w) - 1)}

    def prior(self, w):
        """P(מילה): שקלול של שכיחותה בטקסטים של שכירות ושכיחותה בעברית כללית (החלקה ליניארית)."""
        return 0.7 * self.domain.get(w, 0) / self.size + 0.3 * self.count.get(w, 1) / self.total

    def known(self, w):
        if w in self.count or w in self.domain:
            return True
        return any(w[0] in PREFIX and len(r := w[n:]) >= SAFE and (r in self.domain or self.count.get(r, 0) > 1000) for n in (1, 2))

    def candidates(self, w, k=40):
        """מועמדים: מילים עם הכי הרבה זוגות אותיות משותפים (Jaccard), ומרחק עריכה 1–2."""
        mine, share = self._grams(w), defaultdict(int)
        for g in mine:
            for x in self.index.get(g, ()):
                share[x] += 1
        top = sorted(((n / (len(mine) + len(x) + 1 - n), x) for x, n in share.items() if abs(len(x) - len(w)) <= 2), reverse=True)[:200]
        limit = 1 if len(w) <= 5 else 2
        return [(j, x, d) for j, x in top if (d := distance(w, x)) <= limit][:k]

    def fix(self, w):
        """המילה המתוקנת, או None אם המילה מוכרת או שאין מועמד בטוח."""
        if len(w) <= SAFE or not re.fullmatch("[א-ת]+", w) or self.known(w):
            return None
        found = []
        for n in (0, 1, 2):                                    # אולי השגיאה אחרי תחילית: "בפקידון"
            if n and not (w[n - 1] in PREFIX and len(w) - n > SAFE):
                break
            for j, x, d in self.candidates(w[n:]):
                found.append((math.log(self.prior(x)) - error_cost(w[n:], x) - 1.2 * n - (w[n] != x[0]) * 1.5, w[:n] + x, d, round(j, 2)))
        found.sort(reverse=True)
        found = [f for i, f in enumerate(found) if f[1] not in {g[1] for g in found[:i]}]
        if not found or found[0][0] < CONFIDENT:
            return None
        return {"typed": w, "word": found[0][1], "options": [{"word": x, "distance": d, "jaccard": j, "score": round(s, 1)} for s, x, d, j in found[:4]]}

    def correct(self, text):
        """מחזיר את הטקסט המתוקן ואת רשימת התיקונים."""
        done = []

        def swap(m):
            r = self.fix(m.group())
            if not r:
                return m.group()
            done.append(r)
            return r["word"]
        return re.sub(r"(?<![א-ת\"״׳'])[א-ת]+(?![א-ת\"״׳'])", swap, normalize(text)), done


@lru_cache
def speller() -> Speller:
    from .corpus import by_structure_all
    from .retrieval import THESAURUS
    leases = [p.read_text("utf-8") for p in sorted((MODELS.parent / "web" / "samples").glob("*.txt"))]
    text = " ".join([c.index_text for c in by_structure_all()] + [f"{k} {v}" for k, v in THESAURUS.items()] * 3 + leases)
    return Speller(Counter(re.findall(r"[א-ת]{2,}", normalize(text))))
