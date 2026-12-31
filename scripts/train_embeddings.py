# מגיש: יעקב אשגר
"""אימון Word2Vec בעברית (skip-gram עם דגימה שלילית) ובניית מילון תדירויות לתיקון כתיב.

הרצה חד־פעמית, מחוץ לשרת:   pip install gensim && python scripts/train_embeddings.py DIR
DIR מכיל: corpus.txt (משפט בשורה: ויקיפדיה ועיתונות מ־NNLP-IL Hebrew QA ומ־UD Hebrew IAHLTwiki),
ו־pby/ (העותק הציבורי של פרויקט בן־יהודה) עם cat.csv. הפלט נכנס ל־models/, והשרת צריך רק numpy.
"""
import csv
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cleanlease.corpus import by_structure_all
from cleanlease.text import normalize, tokens

DIM, KEEP, LEXICON, MAX_WORDS = 100, 40_000, 70_000, 16_000_000
GENRES = ("article", "prose", "memoir", "letters")


def sentences(root):
    modern = (root / "corpus.txt").read_text("utf-8").splitlines()
    for c in by_structure_all():
        yield from [(c.index_text, 1)] * 5
    for s in modern:
        yield s, 3                              # עברית בת זמננו שווה יותר מספרות ישנה
    n = 0
    for row in csv.DictReader(open(root / "cat.csv", encoding="utf-8")):
        if not row["genre"].endswith(GENRES):
            continue
        p = root / "pby" / "txt_stripped" / (row["path"].strip("/") + ".txt")
        if not p.exists() or p.stat().st_size > 900_000:
            continue
        for s in re.split(r"[.!?\n]+", p.read_text("utf-8", errors="ignore")):
            if len(s) > 20:
                n += s.count(" ") + 1
                yield s, 1
        if n > MAX_WORDS:
            return


def main(root):
    from gensim.models import Word2Vec
    surface, docs = Counter(), []
    word = re.compile(r"[א-ת]{2,}")
    for s, w in sentences(root):
        for x in word.findall(normalize(s)):
            surface[x] += w * w
        t = tokens(s)
        if len(t) > 2:
            docs += [t] * w
    print(len(docs), "משפטים", sum(map(len, docs)), "מילים")
    m = Word2Vec(docs, vector_size=DIM, window=5, sg=1, negative=8, min_count=5, sample=1e-4, epochs=4, workers=4, seed=7)
    need = {t for c in by_structure_all() for t in tokens(c.index_text)}
    words = [w for i, w in enumerate(m.wv.index_to_key) if i < KEEP or w in need]
    v = np.stack([m.wv[w] for w in words])
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    freq = np.array([m.wv.get_vecattr(w, "count") for w in words], dtype=np.float32)
    np.savez_compressed(ROOT / "models" / "w2v.npz", words=np.array(words), vecs=np.round(v * 127).astype(np.int8), freq=freq / freq.sum())
    lex = [(w, c) for w, c in surface.most_common(LEXICON) if c > 5]
    np.savez_compressed(ROOT / "models" / "lexicon.npz", words=np.array([w for w, _ in lex]), count=np.array([c for _, c in lex], dtype=np.int32))
    for w in ("דירה", "שכירות", "משכיר", "פיקדון", "חוזה", "נזילה", "כסף", "חשמל"):
        k = tokens(w)[0]
        print(w, [a for a, _ in m.wv.most_similar(k, topn=8)] if k in m.wv else "-")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
