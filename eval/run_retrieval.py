# מגיש: יעקב אשגר
"""הערכת מנוע האחזור: מודלי דירוג, ablation ושיטות chunking. שומר ל־eval/retrieval.json."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cleanlease.evaluation import metrics, section_ranking
from cleanlease.retrieval import Retriever

Q = json.loads(Path(__file__).with_name("queries.json").read_text("utf-8"))


def run(r, split, **kw):
    rows = [metrics(section_ranking(r.search(x["q"], k=60, **kw)["hits"]), x["rel"]) for x in Q[split]]
    return {m: round(sum(x[m] for x in rows) / len(rows), 3) for m in rows[0]}


def main():
    base, raw = Retriever(), Retriever(stemming=False)
    gen1 = Retriever("all")
    gen1.weights = None                      # הטבלה הזו מתעדת את הדור הראשון. שאלות final שימשו אחר כך לאימון המדרג, ולכן הוא נמדד רק ב־run_holdout2.py
    exp = {
        "TF-IDF": (base, dict(mode="tfidf")), "BM25 בלי גזירה": (raw, dict(mode="bm25")), "BM25": (base, dict(mode="bm25")),
        "וקטורי (LSA)": (base, dict(mode="lsa")), "משולב BM25+LSA (RRF)": (base, dict(mode="hybrid")),
        "משולב + הרחבת שאילתה": (base, dict(mode="hybrid", expand=True)), "משולב + משוב רלוונטיות": (base, dict(mode="hybrid", prf=True)),
        "המערכת המלאה (+ דירוג מחדש)": (base, dict(mode="full", use_ngram=False)),
        "המערכת + הרחבת מסמך": (Retriever("expanded"), dict(mode="full", use_ngram=False)),
        "הדור הראשון, מלא (+ תלת־אות וחוקים נוספים)": (gen1, dict(mode="full")),
        "BM25 + הרחבת מסמך": (Retriever("expanded"), dict(mode="bm25")), "וקטורי + הרחבת מסמך": (Retriever("expanded"), dict(mode="lsa")),
        "המלאה, chunk = סעיף שלם": (Retriever("section"), dict(mode="full", use_ngram=False)), "המלאה, chunk = 60 מילים": (Retriever("fixed"), dict(mode="full", use_ngram=False)),
    }
    out = {s: {n: run(r, s, **kw) for n, (r, kw) in exp.items()} for s in ([a for a in sys.argv[1:] if a in Q] or list(Q))}
    for s in out:
        print(f"\n== {s} ({len(Q[s])} שאלות)")
        for n, m in out[s].items():
            print("  ".join(f"{k} {v:.2f}" for k, v in m.items()), " ", n)
    Path(__file__).with_name("retrieval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    return out


if __name__ == "__main__":
    main()
