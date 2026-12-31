# מגיש: יעקב אשגר
"""שני שלבי למידה על שאלות מתויגות, בלי לגעת במבחן הקפוא האחרון (eval/holdout2.json):

1. כוונון עדין של ה־embeddings: מטריצה 100×100 שמזיזה את וקטור השאלה לכיוון הסעיף הנכון. אימון ניגודי (softmax על כל הקטעים),
   על שאלות dev ו־test ועל התיאורים היומיומיים שב־corpus/plain.txt.
2. למידת דירוג (listwise): משקל אי־שלילי לכל מאפיין. אימון על final ו־holdout, שלא שימשו לשלב 1.

הרצה: python scripts/train_ranker.py   (דורש scipy)
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cleanlease import semantic
from cleanlease.corpus import plain
from cleanlease.evaluation import metrics, section_ranking
from cleanlease.retrieval import FEATURES, RANKER, Retriever, order, rrf

R = Retriever("all")
ix, SEC = R.index, np.array([c.section for c in R.index.chunks])
Q = json.loads((ROOT / "eval" / "queries.json").read_text("utf-8"))
A, B = Q["dev"] + Q["test"], Q["final"] + json.loads((ROOT / "eval" / "holdout.json").read_text("utf-8"))
query = lambda t: R.expand(t, R.base_query(t))[0]
judge = lambda rel: np.array([rel.get(s, 0) for s in SEC], dtype=float)


def evaluate(scores, data):
    m = [metrics(section_ranking([{"sections": (SEC[i],)} for i in np.argsort(-s, kind="stable")]), x["rel"]) for s, x in zip(scores, data)]
    return {k: round(float(np.mean([a[k] for a in m])), 3) for k in m[0]}


def softmax_loss(s, y):
    """מינוס לוג ההסתברות שהמודל נותן לקטעים הרלוונטיים, והנגזרת לפי הציון."""
    p = np.exp(s - s.max(1, keepdims=True))
    p /= p.sum(1, keepdims=True)
    q = p * y
    z = q.sum(1, keepdims=True) + 1e-12
    return -np.log(z).mean(), (p - q / z) / len(s)


def tune(l2=0.01, temp=12):
    words, (docs, common, _) = semantic.words(), ix._dense_docs()

    def vec(t):
        v = words.mean(query(t))
        return semantic.unit(v - v @ common.T @ common)
    pairs = [(x["q"], x["rel"]) for x in A] + [(part, {s: 1}) for s, t in plain().items() for part in re.split(r"[.;?]\s*|, ", t) if len(part) > 8]
    pairs = [(t, judge(r)) for t, r in pairs if judge(r).any()]
    x, y, d = np.array([vec(t) for t, _ in pairs]), np.array([r for _, r in pairs]), docs.shape[1]

    def loss(w):
        w = w.reshape(d, d)
        value, g = softmax_loss(temp * (x @ (np.eye(d) + w) @ docs.T), y)
        return value + l2 * (w ** 2).sum(), (temp * x.T @ g @ docs + 2 * l2 * w).ravel()
    m = np.eye(d) + minimize(loss, np.zeros(d * d), jac=True, method="L-BFGS-B", options={"maxiter": 200}).x.reshape(d, d)
    v = np.array([vec(q["q"]) for q in B])
    result = {"pairs": len(pairs), "before": evaluate(v @ docs.T, B), "after": evaluate(v @ m @ docs.T, B)}
    np.save(semantic.MODELS / "adapter.npy", m.astype(np.float16))
    words.adapter = m.astype(np.float32)
    return result


def fit(x, y, l2=0.003):
    def loss(w):
        value, g = softmax_loss(x @ w, y)
        return value + l2 * ((w - 3) ** 2).sum(), (g[:, :, None] * x).sum((0, 1)) + 2 * l2 * (w - 3)
    return minimize(loss, np.full(x.shape[2], 3.0), jac=True, method="L-BFGS-B", bounds=[(0, None)] * x.shape[2]).x


def main():
    tuned = tune()
    x, y = np.stack([R.features(q["q"], query(q["q"])) for q in B]), np.stack([judge(q["rel"]) for q in B])
    folds = []
    for seed in range(3):                                      # תיקוף צולב: כל שאלה נמדדת במשקלים שלא ראו אותה
        idx = np.random.default_rng(seed).permutation(len(B))
        for f in range(10):
            te = idx[f::10]
            w = fit(np.delete(x, te, 0), np.delete(y, te, 0))
            folds += [evaluate([x[i] @ w], [B[i]]) for i in te]
    w = fit(x, y)
    old = evaluate([_before(b["q"]) for b in B], B)
    out = {"weights": {f: round(float(v), 2) for f, v in zip(FEATURES, w)}, "n": len(B), "cv": {k: round(float(np.mean([f[k] for f in folds])), 3) for k in folds[0]}, "previous": old, "tuning": tuned}
    RANKER.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def _before(text):
    """הדירוג הקודם: RRF של שלושה מנועים ומשקלים שנקבעו ביד. לשם השוואה."""
    q, out = query(text), np.zeros(ix.n)
    for i, v in R.rerank(q, rrf([order(ix.bm25(q), 25), order(ix.lsa(q), 25), order(ix.ngram(text), 25)])).items():
        out[i] = v
    return out


if __name__ == "__main__":
    main()
