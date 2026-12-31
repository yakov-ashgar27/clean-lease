# מגיש: יעקב אשגר
"""ייצוג סמנטי: Word2Vec בעברית (skip-gram) שאומן במיוחד לפרויקט, אחזור צפוף, סעיפים דומים, אשכול k-means ומפה דו־ממדית.

המודל אומן ב־scripts/train_embeddings.py. כאן רק טוענים וקטורים (int8), כדי שהשרת החינמי יסתדר עם זיכרון קטן ובלי ספריית למידה."""
from functools import lru_cache
from pathlib import Path

import numpy as np

MODELS = Path(__file__).resolve().parent.parent / "models"
SMOOTH = 1e-3          # SIF: מילה נפוצה בשפה מקבלת משקל קטן בממוצע


def unit(m):
    return m / (np.linalg.norm(m, axis=-1, keepdims=True) + 1e-9)


class Words:
    def __init__(self, path=MODELS / "w2v.npz"):
        z = np.load(path)
        self.words = z["words"].tolist()
        self.row = {w: i for i, w in enumerate(self.words)}
        self.vecs, self.freq = z["vecs"], z["freq"]
        a = path.with_name("adapter.npy")
        self.adapter = np.load(a).astype(np.float32) if a.exists() else None      # כוונון עדין: סיבוב קל של וקטור השאלה לכיוון לשון החוק

    def vec(self, w):
        i = self.row.get(w)
        return None if i is None else unit(self.vecs[i].astype(np.float32))

    def mean(self, q: dict[str, float]):
        """וקטור של טקסט: ממוצע משוקלל של וקטורי המילים (SIF)."""
        rows = [(self.row[t], w) for t, w in q.items() if t in self.row]
        if not rows:
            return np.zeros(self.vecs.shape[1], dtype=np.float32)
        idx = np.array([r for r, _ in rows])
        w = np.array([x for _, x in rows], dtype=np.float32) * SMOOTH / (SMOOTH + self.freq[idx])
        return w @ unit(self.vecs[idx].astype(np.float32)) / w.sum()

    def near(self, w, k=8):
        v = self.vec(w)
        if v is None:
            return []
        s = self.vecs.astype(np.float32) @ v / 127
        return [(self.words[i], round(float(s[i]), 2)) for i in np.argsort(-s)[1:k + 1]]


@lru_cache
def words() -> Words:
    return Words()


def kmeans(x, k, seed=0, rounds=50):
    """k-means עם אתחול ++k-means, על וקטורים מנורמלים. מחזיר שיוך ומרכזים."""
    rng = np.random.default_rng(seed)
    c = [x[rng.integers(len(x))]]
    while len(c) < k:
        d = np.min([((x - m) ** 2).sum(1) for m in c], axis=0)
        c.append(x[rng.choice(len(x), p=d / d.sum())])
    c = np.array(c)
    lab = None
    for _ in range(rounds):
        new = ((x[:, None] - c[None]) ** 2).sum(-1).argmin(1)
        if lab is not None and (new == lab).all():
            break
        lab = new
        c = np.array([x[lab == j].mean(0) if (lab == j).any() else c[j] for j in range(k)])
    return lab, c


def silhouette(x, lab):
    """מדד לאיכות האשכול: עד כמה כל נקודה קרובה לאשכול שלה יותר מאשר לאשכול השכן."""
    d = np.sqrt(((x[:, None] - x[None]) ** 2).sum(-1))
    out = []
    for i in range(len(x)):
        same = (lab == lab[i]) & (np.arange(len(x)) != i)
        if not same.any():
            out.append(0.0)
            continue
        a = d[i][same].mean()
        b = min(d[i][lab == j].mean() for j in set(lab.tolist()) - {lab[i]})
        out.append((b - a) / max(a, b))
    return float(np.mean(out))


def flat(x):
    """הטלה לשני ממדים (PCA) בשביל המפה."""
    x = x - x.mean(0)
    p = x @ np.linalg.svd(x, full_matrices=False)[2][:2].T
    lo, hi = p.min(0), p.max(0)
    return (p - lo) / (hi - lo + 1e-9)
