# מגיש: יעקב אשגר
"""מנוע אחזור המידע. הכול כתוב כאן במפורש, בלי ספריית חיפוש:

  אינדקס הפוך של מילים     →  BM25 (להשוואה: TF-IDF)  ┐
  מטריצת מונח-מסמך         →  LSA (חיפוש וקטורי)       ┼→  RRF  →  דירוג מחדש  →  תוצאות
  אינדקס הפוך של תלת־אות  →  BM25                      ┘
  ועליהם: הרחבת שאילתה במילון נרדפות ומשוב רלוונטיות עיוור (Rocchio)
"""
import json
import math
from collections import Counter, defaultdict

import numpy as np

from .corpus import CHUNKERS, Chunk
from .semantic import MODELS
from .text import grams, normalize, tokens

# לשון הדיבור ולשון החוזים מול לשון החוק. כל מילה בצד ימין נוספת לשאילתה במשקל מופחת.
THESAURUS = {
    "פיקדון": "ערובה", "פקדון": "ערובה", "צ'ק": "ערובה", "שיק": "ערובה", "ביטחון": "ערובה", "בטחון": "ערובה",
    "בטוחה": "ערובה", "בטוחות": "ערובה", "ערבות": "ערובה", "ערבויות": "ערובה", "לחלט": "לממש ערובה", "חילוט": "לממש ערובה",
    "מתווך": "תיווך צד שלישי", "תיווך": "תיווך צד שלישי", "עמלה": "תיווך", "בעל הבית": "משכיר", "בעלת הבית": "משכיר",
    "דייר": "שוכר", "שותף": "שכירות משנה הסכמה", "סאבלט": "שכירות משנה הסכמת המשכיר", "תקלה": "פגם ליקוי תיקון",
    "נזילה": "פגם ליקוי תיקון", "קלקול": "פגם ליקוי תיקון", "התקלקל": "פגם ליקוי תיקון", "דוד": "פגם מיתקנים קבועים", "מזגן": "פגם מיתקנים קבועים",
    "אינסטלציה": "פגם ליקוי", "בלאי": "פגם ליקוי שימוש", "עובש": "ליקוי בריאות ראויה למגורים", "שכר דירה": "דמי שכירות", "שכר הדירה": "דמי שכירות",
    "ועד בית": "אחזקה שוטפת נציגות הבית המשותף", "ועד הבית": "אחזקה שוטפת נציגות הבית המשותף", "לפנות": "פינה סיום ביטול חוזה",
    "לסלק": "ביטול חוזה סיום", "לעזוב": "סיום ביטול הודעה", "אופציה": "ברירה להארכת תקופת השכירות", "להאריך": "הארכת ברירה",
    "לחדש": "הארכת ברירה", "מכירה": "הקנה זכות רוכש", "ימכור": "הקנה זכות רוכש", "למכור": "הקנה זכות רוכש", "מכר": "הקנה זכות רוכש",
    "ימכר": "הקנה זכות רוכש", "תימכר": "הקנה זכות רוכש", "נמכרה": "הקנה זכות רוכש", "קונה": "רוכש", "רוכש": "הקנה זכות", "להיכנס": "לבדוק את המושכר",
    "כניסה": "לבדוק את המושכר", "ביקור": "לבדוק את המושכר", "לבקר": "לבדוק את המושכר", "as is": "התאמה פגם ראויה למגורים", "כמות שהיא": "התאמה פגם ראויה למגורים",
    "כמות שהוא": "התאמה פגם ראויה למגורים", "במצבה": "התאמה פגם ראויה למגורים", "לקזז": "קיזוז", "לנכות": "קיזוז הפחית דמי השכירות",
    "ניכוי": "קיזוז להפחית", "להוריד משכר": "להפחית דמי השכירות", "מלחמה": "נמנע להשתמש פטור", "כוח עליון": "נמנע להשתמש פטור",
    "לצבוע": "שינויים במושכר", "לקדוח": "שינויים במושכר", "שיפוץ": "שינויים השבחה", "ביטוח": "דמי ביטוח מבנה", "מעונות": "דירה במעונות סייגים",
    "קרוב משפחה": "קרוב בן זוג הורה", "בלי סיבה": "ביטול בלא עילה", "ללא סיבה": "ביטול בלא עילה", "ללא נימוק": "ביטול בלא עילה",
    "להפסיק": "ביטול עילה", "לסיים": "ביטול עילה", "לקצר": "ביטול תקופת השכירות", "נימוק": "בלא עילה", "טעם": "בלא עילה", "פינוי": "סיום ביטול השבת", "יתפנה": "ביטול עילה סיום",
    "התראה": "הודעה מראש", "פוליסה": "דמי ביטוח", "שטר חוב": "ערובה", "אופציית": "ברירה הארכת", "שותפים": "שכירות משנה הסכמה", "חסומה": "נמנע דרכי הגישה",
    "מום": "פגם אי התאמה", "טענות": "תניה פוטרת פגם התאמה", "מפתח": "לבדוק את המושכר",
    "בעל פה": "כתב ייחתם", "אירבנבי": "נופש", "airbnb": "נופש", "ארנונה": "מסים מחזיק", "חשמל": "צריכה שירותים שוטפים",
}


class Index:
    """אינדקס הפוך: לכל מונח רשימת הופעות (postings) של קטע ותדירות."""

    def __init__(self, chunks: list[Chunk], stemming=True, k1=1.4, b=0.6, lsa_dim=40):
        self.chunks, self.stemming, self.k1, self.b = chunks, stemming, k1, b
        self.docs = [tokens(c.index_text, stemming) for c in chunks]
        self.postings: dict[str, dict[int, int]] = defaultdict(dict)
        for i, doc in enumerate(self.docs):
            for t, f in Counter(doc).items():
                self.postings[t][i] = f
        self.n = len(chunks)
        self.len = [len(d) or 1 for d in self.docs]
        self.avg = sum(self.len) / max(self.n, 1)
        self.vocab = {t: j for j, t in enumerate(self.postings)}
        self._vectors(lsa_dim)
        self.word_docs = None                                # וקטורי Word2Vec של הקטעים, נבנים בשימוש הראשון
        self.total = sum(self.len)
        self.cf = {t: sum(d.values()) for t, d in self.postings.items()}
        self.g_docs = [Counter(grams(c.index_text)) for c in chunks]
        self.g_postings: dict[str, dict[int, int]] = defaultdict(dict)
        for i, doc in enumerate(self.g_docs):
            for g, f in doc.items():
                self.g_postings[g][i] = f
        self.g_len = [sum(d.values()) or 1 for d in self.g_docs]
        self.g_avg = sum(self.g_len) / max(self.n, 1)

    def idf(self, t):
        df = len(self.postings.get(t, ()))
        return math.log(1 + (self.n - df + 0.5) / (df + 0.5))

    # ---- מודל מרחב וקטורי (TF-IDF) ו־LSA ----
    def _vectors(self, dim):
        m = np.zeros((self.n, len(self.vocab)), dtype=np.float32)
        for t, j in self.vocab.items():
            w = self.idf(t)
            for i, f in self.postings[t].items():
                m[i, j] = (1 + math.log(f)) * w
        m /= np.linalg.norm(m, axis=1, keepdims=True) + 1e-9
        self.tfidf_m = m
        u, s, vt = np.linalg.svd(m, full_matrices=False)
        k = min(dim, len(s))
        self.lsa_basis = vt[:k].T                            # הטלה של שאילתה למרחב הסמוי
        d = m @ self.lsa_basis
        self.lsa_m = d / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-9)

    def _qvec(self, q: dict[str, float]):
        v = np.zeros(len(self.vocab), dtype=np.float32)
        for t, w in q.items():
            if t in self.vocab:
                v[self.vocab[t]] = w * self.idf(t)
        return v / (np.linalg.norm(v) + 1e-9)

    # ---- מודלי הדירוג. כל אחד מקבל שאילתה ממושקלת {מונח: משקל} ומחזיר ציון לכל קטע ----
    def bm25(self, q, k1=None, b=None):
        k1, b = self.k1 if k1 is None else k1, self.b if b is None else b
        score = np.zeros(self.n)
        for t, w in q.items():
            idf = self.idf(t)
            for i, f in self.postings.get(t, {}).items():
                score[i] += w * idf * f * (k1 + 1) / (f + k1 * (1 - b + b * self.len[i] / self.avg))
        return score

    def ngram(self, text, k1=1.6, b=0.75):
        """BM25 על תלת־אות במקום על מילים. עמיד לתחיליות, לסופיות ולשגיאות כתיב."""
        score = np.zeros(self.n)
        for g, w in Counter(grams(text)).items():
            post = self.g_postings.get(g, {})
            idf = math.log(1 + (self.n - len(post) + 0.5) / (len(post) + 0.5))
            for i, f in post.items():
                score[i] += (1 + math.log(w)) * idf * f * (k1 + 1) / (f + k1 * (1 - b + b * self.g_len[i] / self.g_avg))
        return score

    def tfidf(self, q):
        return self.tfidf_m @ self._qvec(q)

    def lsa(self, q):
        v = self._qvec(q) @ self.lsa_basis
        return self.lsa_m @ (v / (np.linalg.norm(v) + 1e-9))

    def ql(self, q, mu=120):
        """מודל שפה: לוג הסיכוי שהקטע "יצר" את השאילתה (query likelihood), עם החלקת דיריכלה."""
        score = np.zeros(self.n)
        for t, w in q.items():
            if t in self.postings:
                p = self.cf[t] / self.total
                for i in range(self.n):
                    score[i] += w * (math.log(1 + self.postings[t].get(i, 0) / (mu * p)) + math.log(mu / (self.len[i] + mu)))
        low = score.min() if len(score) else 0
        hit = np.zeros(self.n, dtype=bool)
        for t in q:
            hit[list(self.postings.get(t, {}))] = True
        return np.where(hit, score - low + 1e-3, 0)

    # ---- אחזור צפוף על Word2Vec ----
    def _dense_docs(self):
        from .semantic import unit, words
        if self.word_docs is None:
            w = words()
            m, soft = [], []
            for d in self.docs:
                c = {t: 1 + math.log(f) for t, f in Counter(d).items() if t in w.row}
                m.append(w.mean(c))
                rows = [w.row[t] for t in c]
                soft.append(unit(w.vecs[rows].astype(np.float32)) if rows else np.zeros((1, w.vecs.shape[1]), dtype=np.float32))
            m = np.array(m)
            common = np.linalg.svd(m, full_matrices=False)[2][:1]                 # הרכיב המשותף לכל הקטעים, לפי SIF
            self.word_docs = (unit(m - m @ common.T @ common), common, soft)
        return self.word_docs

    def maxsim(self, q):
        """לכל מונח בשאלה, המילה הכי קרובה אליו במשמעות בקטע. כך "משכיר" פוגש את "שוכר" ו"חשמל" את "גז", גם בלי מילון נרדפות."""
        from .semantic import SMOOTH, unit, words
        w, soft = words(), self._dense_docs()[2]
        rows = [w.row[t] for t in q if t in w.row]
        if not rows:
            return np.zeros(self.n)
        qm = unit(w.vecs[rows].astype(np.float32))
        weight = np.array([q[t] for t in q if t in w.row]) * SMOOTH / (SMOOTH + w.freq[rows])
        return np.array([(qm @ d.T).max(1) @ weight for d in soft]) / weight.sum()

    def meaning(self, q, tuned=True):
        """דמיון בין הווקטור הממוצע של השאלה לזה של הקטע, אחרי הכוונון העדין."""
        from .semantic import unit, words
        w, (docs, common, _) = words(), self._dense_docs()
        v = w.mean(q)
        v = unit(v - v @ common.T @ common)
        if tuned and w.adapter is not None:
            v = unit(v @ w.adapter)
        return docs @ v

    def dense(self, q):
        """אחזור צפוף: שני אותות המשמעות יחד."""
        return np.maximum(0.6 * self.maxsim(q) + 0.4 * self.meaning(q), 0)

    def explain(self, q, i):
        """תרומת כל מונח לציון BM25 של קטע i, לתצוגה במעבדת האחזור."""
        out = []
        for t, w in q.items():
            f = self.postings.get(t, {}).get(i)
            if f:
                idf = self.idf(t)
                s = w * idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
                out.append({"term": t, "tf": f, "df": len(self.postings[t]), "idf": round(idf, 2), "score": round(s, 2)})
        return sorted(out, key=lambda x: -x["score"])


def order(score, limit=None):
    idx = [int(i) for i in np.argsort(-np.asarray(score), kind="stable") if score[i] > 1e-6]
    return idx[:limit] if limit else idx


def rrf(rankings, k=60):
    """Reciprocal Rank Fusion: משלב דירוגים לפי מקום ולא לפי ציון, כי הסקאלות שונות."""
    s = defaultdict(float)
    for r in rankings:
        for pos, i in enumerate(r):
            s[i] += 1 / (k + pos + 1)
    return s


FEATURES = ("bm25", "ql", "lsa", "ngram", "maxsim", "meaning", "coverage", "title", "special", "pagerank")
RANKER = MODELS / "ranker.json"


def spread(s, mode):
    """מביא את ציוני המנועים לסולם דומה: מנועי מילים לפי המרב, מנועי משמעות לפי סטיית התקן."""
    return s / (s.max() + 1e-9) if mode == "max" else (s - s.mean()) / (s.std() + 1e-9) / 4


class Retriever:
    MODES = ("tfidf", "bm25", "ql", "lsa", "dense", "ngram", "hybrid", "full")

    def __init__(self, chunker="structure", stemming=True, chunks=None):
        self.weights = json.loads(RANKER.read_text("utf-8"))["weights"] if chunker == "all" and chunks is None and RANKER.exists() else None
        self.index = Index(chunks if chunks is not None else CHUNKERS[chunker](), stemming)
        self.stemming = stemming

    def base_query(self, text):
        return {t: 1 + math.log(f) for t, f in Counter(tokens(text, self.stemming)).items()}

    def expand(self, text, q, weight=0.5):
        """הרחבת שאילתה: גישור בין לשון הדיבור ללשון החוק."""
        norm, added = " " + normalize(text).lower() + " ", {}
        words = set(tokens(text, self.stemming))
        for key, extra in THESAURUS.items():
            hit = f" {key} " in norm if " " in key else tokens(key, self.stemming, False)[0] in words
            if hit:
                for t in tokens(extra, self.stemming):
                    if t not in q:
                        added[t] = weight
        return {**q, **added}, sorted(added)

    def feedback(self, q, ranking, docs=2, terms=6, beta=0.35):
        """משוב רלוונטיות עיוור (Rocchio): מוסיף את המונחים הבולטים בתוצאות הראשונות."""
        c = Counter()
        for i in ranking[:docs]:
            for t, f in Counter(self.index.docs[i]).items():
                c[t] += f * self.index.idf(t) / docs
        new = [t for t, _ in c.most_common(terms * 3) if t not in q][:terms]
        top = max((c[t] for t in new), default=1)
        return {**q, **{t: beta * c[t] / top for t in new}}, new

    def rerank(self, q, fused, parts=None):
        """דירוג מחדש: כיסוי מונחי השאילתה, התאמה לכותרת, ועדיפות לדין המיוחד על הכללי: פרק השכירות למגורים, וסעיפים מחוקים אחרים שנבחרו למאגר כי הם נוגעים לדירה."""
        ix, total = self.index, sum(w * self.index.idf(t) for t, w in q.items() if t in self.index.postings) or 1
        best = max(fused.values(), default=1)
        out = {}
        for i, s in fused.items():
            cov = sum(w * ix.idf(t) for t, w in q.items() if i in ix.postings.get(t, {})) / total
            title = set(tokens(ix.chunks[i].title, self.stemming))
            th = sum(q.get(t, 0) for t in title) / (len(title) or 1)
            special = 0.06 if ix.chunks[i].group.startswith(("סימן ו", "חוק אחר")) else 0
            p = {"rrf": 0.55 * s / best, "coverage": 0.30 * cov, "title": 0.12 * min(th, 1), "special": special}
            out[i] = sum(p.values())
            if parts is not None:
                parts[i] = {k: round(v, 3) for k, v in p.items()}
        return out

    def features(self, text, q):
        """מאפייני הדירוג של כל קטע: ציוני ששת המנועים, כיסוי המונחים, הכותרת, פרק הדירות ו־PageRank."""
        from .graph import section_rank
        ix, pr = self.index, section_rank()
        total = sum(w * ix.idf(t) for t, w in q.items() if t in ix.postings) or 1
        cover, title = np.zeros(ix.n), np.zeros(ix.n)
        for t, w in q.items():
            for i in ix.postings.get(t, {}):
                cover[i] += w * ix.idf(t) / total
        for i, c in enumerate(ix.chunks):
            words = set(tokens(c.title, self.stemming))
            title[i] = min(sum(q.get(t, 0) for t in words) / (len(words) or 1), 1)
        special = np.array([float(c.group.startswith(("סימן ו", "חוק אחר"))) for c in ix.chunks])
        rank = np.array([pr.get(c.section, 0.3) for c in ix.chunks])
        return np.stack([spread(ix.bm25(q), "max"), spread(ix.ql(q, 300), "max"), spread(ix.lsa(q), "max"), spread(ix.ngram(text), "max"),
                         spread(ix.maxsim(q), "std"), spread(ix.meaning(q), "std"), cover, title, special, rank], 1)

    def learned(self, text, q, parts=None):
        """למידת דירוג: משקל לכל מאפיין, שנלמד משאלות מתויגות (scripts/train_ranker.py)."""
        w = np.array([self.weights[f] for f in FEATURES])
        x = self.features(text, q) * w / w.sum()
        if parts is not None:
            parts |= {i: dict(zip(FEATURES, x[i].round(3).tolist())) for i in range(len(x))}
        return dict(enumerate(x.sum(1)))

    def search(self, text, k=6, mode="full", prf=False, expand=None, trace=False, k1=None, b=None, use_ngram=True, spell=False):
        ix, fixes = self.index, []
        if spell:
            from .spell import speller
            text, fixes = speller().correct(text)
        q = self.base_query(text)
        expand = mode == "full" if expand is None else expand
        added, fb = [], []
        if expand:
            q, added = self.expand(text, q)
        ranks, parts = {}, {}
        if mode == "ngram":
            score = ix.ngram(text)
            rank = order(score)
            final = {i: float(score[i]) for i in rank}
        elif mode in ("tfidf", "bm25", "lsa", "ql", "dense"):
            score = ix.bm25(q, k1, b) if mode == "bm25" else getattr(ix, mode)(q)
            rank = order(score)
            final = {i: float(score[i]) for i in rank}
        else:
            if prf:
                q, fb = self.feedback(q, order(ix.bm25(q)))
            ranks = {"bm25": order(ix.bm25(q, k1, b), 25), "lsa": order(ix.lsa(q), 25)}
            if mode == "full" and use_ngram:
                ranks["ngram"] = order(ix.ngram(text), 25)
            if mode == "full" and self.weights and use_ngram:
                ranks |= {"ql": order(ix.ql(q), 25), "dense": order(ix.dense(q), 25)}
            fused = final = rrf(ranks.values())
            if mode == "full":
                final = self.learned(text, q, parts) if self.weights and use_ngram else self.rerank(q, fused, parts)
            rank = sorted(final, key=lambda i: -final[i])
        total = sum(w * ix.idf(t) for t, w in q.items()) or 1
        hits = []
        for i in rank[:k]:
            c = ix.chunks[i]
            cov = sum(w * ix.idf(t) for t, w in q.items() if i in ix.postings.get(t, {})) / total
            hits.append({"id": c.id, "section": c.section, "sections": list(c.sections), "title": c.title, "text": c.text,
                         "score": round(float(final[i]), 4), "coverage": round(cov, 3)})
            if trace:
                hits[-1]["terms"] = ix.explain(q, i)[:6]
                if parts:
                    hits[-1] |= {"ranks": {m: r.index(i) + 1 if i in r else None for m, r in ranks.items()}, "rrf": round(fused.get(i, 0), 4), "parts": parts[i]}
        return {"query": text, "mode": mode, "terms": {t: round(w, 2) for t, w in q.items()},
                "expanded": added, "feedback": fb, "fixes": fixes, "hits": hits}
