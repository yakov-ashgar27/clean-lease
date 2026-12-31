# מגיש: יעקב אשגר
"""מבחן קפוא: 30 שאלות שנכתבו ונשמרו לפני שינוי המנוע ונמדדו פעם אחת אחריו. הכיוון נעשה רק על dev ו־test.
4 שאלות מכוונות לחוקים אחרים, שלא היו באינדקס הקודם, ולכן הן נמדדות גם בנפרד. שומר ל־eval/holdout_results.json."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cleanlease.evaluation import metrics, pr_curve, section_ranking
from cleanlease.retrieval import Retriever

H = json.loads(Path(__file__).with_name("holdout.json").read_text("utf-8"))
LEASE = [x for x in H if not any(" לחוק" in s for s in x["rel"])]


def run(r, qs, **kw):
    ranked = [(section_ranking(r.search(x["q"], k=60, **kw)["hits"]), x["rel"]) for x in qs]
    rows = [metrics(a, b) for a, b in ranked]
    curves = [pr_curve(a, b) for a, b in ranked]
    return {**{m: round(sum(x[m] for x in rows) / len(rows), 3) for m in rows[0]}, "curve": [round(sum(c[i] for c in curves) / len(curves), 3) for i in range(11)]}


def main():
    raw, old, new = Retriever(), Retriever("expanded"), Retriever("all")
    new.weights = None                       # "החדש" כאן הוא הדור הראשון. השאלות האלה שימשו אחר כך לאימון המדרג
    exp = {"BM25 בלבד": (raw, dict(mode="bm25")), "וקטורי בלבד (LSA)": (raw, dict(mode="lsa")), "המנוע הקודם": (old, dict(mode="full", use_ngram=False)),
           "המנוע החדש": (new, dict(mode="full"))}
    out = {name: {"n": len(qs), "models": {n: run(r, qs, **kw) for n, (r, kw) in exp.items()}} for name, qs in (("all", H), ("lease", LEASE))}
    Path(__file__).with_name("holdout_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    for name, o in out.items():
        print(f"\n== {name} ({o['n']})")
        for n, m in o["models"].items():
            print("  ".join(f"{k} {v:.2f}" for k, v in m.items() if k != "curve"), " ", n)


if __name__ == "__main__":
    main()
