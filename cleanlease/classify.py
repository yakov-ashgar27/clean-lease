"""סיווג סעיפי חוזה לנושאים: Naive Bayes מולטינומי עם החלקת לפלס, שאומן על סעיפים מתויגים (eval/topics.json)."""
import json
import math
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from .text import tokens

TOPICS = {"period": "תקופה והארכה", "rent": "שכר דירה", "dep": "ערבויות", "bills": "חשבונות וביטוח", "fix": "מצב הדירה ותיקונים", "use": "שימוש ושינויים",
          "sub": "שכירות משנה", "entry": "כניסת המשכיר", "end": "ביטול וסיום מוקדם", "sale": "מכירת הדירה", "out": "פינוי והחזרה", "gen": "כללי"}
EXPECTED = ("period", "rent", "dep", "bills", "fix", "entry", "end")          # נושאים שכדאי שכל חוזה יסדיר


def features(text):
    """מילים וצמדי מילים. בסעיף ארוך ההתחלה, שבה הכותרת, נספרת פעמיים."""
    t = tokens(text)
    return t + t[:6] + [f"{a}_{b}" for a, b in zip(t, t[1:])]


class NaiveBayes:
    def __init__(self, data, alpha=0.3):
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


def dataset():
    return json.loads((Path(__file__).resolve().parent.parent / "eval" / "topics.json").read_text("utf-8"))


@lru_cache
def model() -> NaiveBayes:
    return NaiveBayes([tuple(x) for x in dataset()["train"]])


def topic(text: str) -> str:
    return model().predict(text)[0]
