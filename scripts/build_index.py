# מגיש: יעקב אשגר
"""שומר לתיקייה index/ את הנתונים המאונדקסים: הקטעים, האינדקס ההפוך והמיקומי, אינדקס תלת־האות, הווקטורים והמסד הווקטורי.

  python scripts/build_index.py            # כל האינדקסים, ומסד וקטורי עם Word2Vec
  python scripts/build_index.py --local    # גם קידוד במודל שפה מקומי (דורש Ollama ו־bge-m3)
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cleanlease.retrieval import Index, Retriever
from cleanlease.vectordb import INDEX, Local, VectorDB


def inverted(ix: Index) -> dict:
    """לכל מונח: df, idf, ורשימת הופעות: מזהה הקטע, התדירות והמיקומים בו."""
    where = [{} for _ in ix.docs]
    for i, doc in enumerate(ix.docs):
        for p, t in enumerate(doc):
            where[i].setdefault(t, []).append(p)
    return {t: {"df": len(post), "idf": round(ix.idf(t), 4), "postings": [[ix.chunks[i].id, f, where[i][t]] for i, f in sorted(post.items())]} for t, post in sorted(ix.postings.items())}


def dump(name, rows):
    """שורה לכל רשומה, כדי שיהיה נוח לקרוא את הקובץ ישר בגיטהאב."""
    (INDEX / name).write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in rows.items()) + "\n}\n", "utf-8")


def main(local=False):
    ix = Retriever("all").index
    INDEX.mkdir(exist_ok=True)
    (INDEX / "chunks.jsonl").write_text("".join(json.dumps({"id": c.id, "section": c.section, "title": c.title, "group": c.group, "text": c.text, "indexed_text": c.index_text, "length": n}, ensure_ascii=False) + "\n" for c, n in zip(ix.chunks, ix.len)), "utf-8")
    dump("inverted_index.json", inverted(ix))
    dump("trigram_index.json", {g: [[ix.chunks[i].id, f] for i, f in sorted(p.items())] for g, p in sorted(ix.g_postings.items())})
    np.save(INDEX / "vectors_lsa.npy", ix.lsa_m.astype(np.float32))
    vectors = ix._dense_docs()[0].astype(np.float32)
    np.save(INDEX / "vectors_word2vec.npy", vectors)
    shutil.rmtree(INDEX / "chroma", ignore_errors=True)
    db = VectorDB()
    print("Chroma, Word2Vec:", db.store("word2vec", ix.chunks, vectors))
    if local:
        v = Local().encode([f"{c.title}. {c.text}" for c in ix.chunks])
        np.save(INDEX / "vectors_local_llm.npy", np.array(v, dtype=np.float32))
        print("Chroma, מודל שפה מקומי:", db.store("local-llm", ix.chunks, v))
    (INDEX / "stats.json").write_text(json.dumps({"chunks": ix.n, "terms": len(ix.vocab), "trigrams": len(ix.g_postings), "tokens": ix.total, "avg_length": round(ix.avg, 2), "k1": ix.k1, "b": ix.b}, indent=1) + "\n", "utf-8")
    print("נשמרו:", ", ".join(sorted(p.name for p in INDEX.iterdir())))


if __name__ == "__main__":
    main("--local" in sys.argv)
