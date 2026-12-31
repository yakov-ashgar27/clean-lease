# מגיש: יעקב אשגר
"""מבחן קפוא שני: 30 שאלות שנשמרו בגיט לפני שנוספו embeddings, למידת דירוג ותיקון כתיב. נמדד פעם אחת אחרי שהמנוע ננעל.
גרסת השגיאות: בכל שאלה נוספה שגיאת הקלדה אקראית אחת (seed קבוע) במילה של 5 אותיות ומעלה. שומר ל־eval/holdout2_results.json."""
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cleanlease.evaluation import metrics, pr_curve, section_ranking
from cleanlease.retrieval import Retriever

H = json.loads(Path(__file__).with_name("holdout2.json").read_text("utf-8"))
LETTERS = "אבגדהוזחטיכלמנסעפצקרשת"


def typo(text, rng):
    words = [*re.finditer("[א-ת]{5,}", text)] or [*re.finditer("[א-ת]{4,}", text)]
    m = rng.choice(words)
    w, i = m.group(), rng.randrange(1, len(m.group()) - 1)
    new = {"del": w[:i] + w[i + 1:], "ins": w[:i] + rng.choice(LETTERS) + w[i:], "sub": w[:i] + rng.choice(LETTERS) + w[i + 1:], "swap": w[:i] + w[i + 1] + w[i] + w[i + 2:]}[rng.choice(["del", "ins", "sub", "swap"])]
    return text[:m.start()] + new + text[m.end():]


def run(r, qs, **kw):
    ranked = [(section_ranking(r.search(q, k=80, **kw)["hits"]), rel) for q, rel in qs]
    rows, curves = [metrics(a, b) for a, b in ranked], [pr_curve(a, b) for a, b in ranked]
    return {**{m: round(sum(x[m] for x in rows) / len(rows), 3) for m in rows[0]}, "curve": [round(sum(c[i] for c in curves) / len(curves), 3) for i in range(11)]}


def main():
    raw, new, old = Retriever(), Retriever("all"), Retriever("all")
    old.weights = None
    rng = random.Random(27)
    clean = [(x["q"], x["rel"]) for x in H]
    noisy = [(typo(q, rng), rel) for q, rel in clean]
    out = {"n": len(H), "clean": {n: run(r, clean, **kw) for n, r, kw in [("BM25 בלבד", raw, {"mode": "bm25"}), ("אחזור צפוף בלבד", new, {"mode": "dense"}), ("המנוע הקודם", old, {}), ("המנוע החדש", new, {}), ("החדש + תיקון כתיב אוטומטי", new, {"spell": True})]},
           "typos": {n: run(r, noisy, **kw) for n, r, kw in [("המנוע הקודם", old, {}), ("המנוע החדש", new, {}), ("החדש + תיקון כתיב אוטומטי", new, {"spell": True})]}}
    for s in ("clean", "typos"):
        for n, m in out[s].items():
            print(s, " ".join(f"{k} {v:.2f}" for k, v in m.items() if k != "curve"), n)
    Path(__file__).with_name("holdout2_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    main()
