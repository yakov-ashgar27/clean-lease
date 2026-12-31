# מגיש: יעקב אשגר
"""סיווג סעיפי חוזה ל־12 נושאים, בשילוב של שני מסווגים שאומנו על סעיפים מתויגים (eval/topics.json):

  Naive Bayes מולטינומי על מילים וצמדי מילים, עם החלקת לפלס
  מסווג Rocchio: המרכז של כל נושא במרחב ה־Word2Vec, ודמיון קוסינוס אליו
"""
import json
import math
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np

from .semantic import unit, words
from .text import tokens

TOPICS = {"period": "תקופה והארכה", "rent": "שכר דירה", "dep": "ערבויות", "bills": "חשבונות וביטוח", "fix": "מצב הדירה ותיקונים", "use": "שימוש ושינויים",
          "sub": "שכירות משנה", "entry": "כניסת המשכיר", "end": "ביטול וסיום מוקדם", "sale": "מכירת הדירה", "out": "פינוי והחזרה", "gen": "כללי"}
EXPECTED = ("period", "rent", "dep", "bills", "fix", "entry", "end")          # נושאים שכדאי שכל חוזה יסדיר


def features(text):
    """מילים וצמדי מילים. בסעיף ארוך ההתחלה, שבה הכותרת, נספרת פעמיים."""
    t = tokens(text)
    return t + t[:6] + [f"{a}_{b}" for a, b in zip(t, t[1:])]


class NaiveBayes:
    def __init__(self, data, alpha=0.1):
        self.docs, self.words = Counter(), defaultdict(Counter)
        for text, y in data:
            self.docs[y] += 1
            self.words[y].update(features(text))
        self.vocab = {w for c in self.words.values() for w in c}
        self.alpha, self.total = alpha, {y: sum(c.values()) for y, c in self.words.items()}

    def scores(self, text):
        n = sum(self.docs.values())
        x = Counter(w for w in features(text) if w in self.vocab)
        s = {y: math.log(self.docs[y] / n) + sum(f * math.log((self.words[y][w] + self.alpha) / (self.total[y] + self.alpha * len(self.vocab))) for w, f in x.items()) for y in self.docs}
        top = max(s.values())
        z = sum(math.exp(v - top) for v in s.values())
        return {y: math.exp(v - top) / z for y, v in s.items()}

    def predict(self, text):
        s = self.scores(text)
        y = max(s, key=s.get)
        return y, s[y]

    def why(self, text, y, k=4):
        """המילים שהכי תרמו לבחירה, מול הממוצע של שאר הנושאים."""
        others = [o for o in self.docs if o != y]
        lp = lambda w, c: math.log((self.words[c][w] + self.alpha) / (self.total[c] + self.alpha * len(self.vocab)))
        return sorted({w for w in features(text) if w in self.vocab and "_" not in w}, key=lambda w: sum(lp(w, o) for o in others) / len(others) - lp(w, y))[:k]


def vector(text):
    return unit(words().mean({t: 1 + math.log(f) for t, f in Counter(tokens(text)).items()}))


class Topics:
    MIX, SHARP = 0.9, 25                    # נבחרו בתיקוף צולב על סט האימון בלבד

    def __init__(self, data):
        self.nb = NaiveBayes(data)
        self.names = sorted(self.nb.docs)
        self.centers = np.array([unit(np.mean([vector(t) for t, y in data if y == n], axis=0)) for n in self.names])

    def scores(self, text):
        nb = self.nb.scores(text)
        s = self.SHARP * (self.centers @ vector(text))
        s = s - s.max() - math.log(np.exp(s - s.max()).sum())
        mix = np.array([(1 - self.MIX) * math.log(nb[n] + 1e-6) + self.MIX * float(v) for n, v in zip(self.names, s)])
        p = np.exp(mix - mix.max())
        return dict(zip(self.names, (p / p.sum()).tolist()))

    def predict(self, text):
        s = self.scores(text)
        y = max(s, key=s.get)
        return y, s[y]


def dataset():
    return json.loads((Path(__file__).resolve().parent.parent / "eval" / "topics.json").read_text("utf-8"))


@lru_cache
def model() -> Topics:
    return Topics([tuple(x) for x in dataset()["train"]])


def topics_of(clauses, is_boiler) -> dict[int, str]:
    """נושא לכל סעיף. סעיפי פתיחה וחתימה, שהסוכן מדלג עליהם ממילא, הם "כללי"."""
    return {c.id: "gen" if is_boiler(c) else model().predict(c.text)[0] for c in clauses}


def absent(clauses, topics) -> list[str]:
    """נושאים שכדאי להסדיר ולא נמצא עליהם סעיף. סעיף אחד יכול לעסוק בכמה נושאים, ולכן נבדק גם הציון השני בכל סעיף."""
    seen = set(topics.values())
    for c in clauses:
        s = model().scores(c.text)
        seen |= {y for y in s if s[y] >= 0.15}
    return [TOPICS[t] for t in EXPECTED if t not in seen]
