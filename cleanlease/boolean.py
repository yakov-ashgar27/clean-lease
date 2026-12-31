# מגיש: יעקב אשגר
"""אחזור בוליאני על אינדקס מיקומי:  וגם / או / לא,  סוגריים,  "ביטוי מדויק",  ו־כוכבית בסוף מילה (ערוב*).

אין כאן ציון או דירוג: קטע מתאים או לא. זה המודל הקלאסי שממנו הגיעו המנועים המדורגים."""
import re
from collections import defaultdict

from .text import normalize, stem

TOKEN = re.compile(r'"[^"]+"|\(|\)|[^\s()"]+')
OPS = {"וגם": "and", "and": "and", "&": "and", "או": "or", "or": "or", "|": "or", "לא": "not", "not": "not", "-": "not"}
WORD = re.compile(r"[א-ת]+(?:[\"׳'][א-ת]+)*|[a-z]+|\d+")


def _words(s):
    return [stem(w.replace('"', "").replace("'", "")) for w in WORD.findall(normalize(s).lower())]


class Positional:
    def __init__(self, chunks):
        self.n = len(chunks)
        self.post = defaultdict(lambda: defaultdict(list))
        self.raw = defaultdict(set)                                   # מילים כפי שהן, בשביל כוכבית
        for i, c in enumerate(chunks):
            text = f"{c.title}. {c.text}"
            for p, t in enumerate(_words(text)):
                self.post[t][i].append(p)
            for w in WORD.findall(normalize(text).lower()):
                self.raw[w].add(i)

    def term(self, w):
        if w.endswith("*"):
            return set().union(*(d for x, d in self.raw.items() if x.startswith(w[:-1]))) if len(w) > 2 else set()
        t = _words(w)
        return set(self.post[t[0]]) if len(t) == 1 and t[0] in self.post else self.phrase(w) if t else set()

    def phrase(self, s):
        """ביטוי: המילים מופיעות ברצף, לפי המיקומים באינדקס."""
        ts = _words(s)
        if not ts or any(t not in self.post for t in ts):
            return set()
        docs = set.intersection(*(set(self.post[t]) for t in ts))
        return {d for d in docs if any(all(p + k in self.post[t][d] for k, t in enumerate(ts)) for p in self.post[ts[0]][d])}

    def search(self, q):
        """מפענח רקורסיבי: או < וגם < לא. מילים בלי אופרטור ביניהן נחשבות "וגם". מחזיר (קבוצת קטעים, צעדים)."""
        toks, steps, pos = TOKEN.findall(normalize(q).lower())[:40], [], 0

        def peek():
            return OPS.get(toks[pos], toks[pos]) if pos < len(toks) else None

        def either():
            nonlocal pos
            a = both()
            while peek() == "or":
                pos += 1
                b = both()
                a = a | b
                steps.append(f"איחוד: {len(a)}")
            return a

        def both():
            nonlocal pos
            a = single()
            while peek() not in (None, "or", ")"):
                if peek() == "and":
                    pos += 1
                b = single()
                a = a & b
                steps.append(f"חיתוך: {len(a)}")
            return a

        def single():
            nonlocal pos
            t = peek()
            if t is None or t in ("and", "or", ")"):
                raise ValueError("הביטוי לא שלם. למשל: ערובה וגם (מימוש או השבה) לא ערב")
            pos += 1
            if t == "not":
                r = set(range(self.n)) - single()
                steps.append(f"שלילה: {len(r)}")
                return r
            if t == "(":
                r = either()
                if peek() != ")":
                    raise ValueError("חסר סוגר")
                pos += 1
                return r
            r = self.phrase(t) if t.startswith('"') else self.term(t)
            steps.append(f"{t.strip(chr(34))}: {len(r)}")
            return r

        r = either()
        if pos < len(toks):
            raise ValueError("יש סוגר מיותר")
        return r, steps
