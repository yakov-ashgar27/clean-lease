# מגיש: יעקב אשגר
"""מפת החוק למעבדה: אשכול הסעיפים (k-means), מיקום דו־ממדי, PageRank, סעיפים דומים וחוק Zipf. מחושב פעם אחת."""
from functools import lru_cache

import numpy as np

from .feedback import similar
from .graph import links, pagerank
from .semantic import MODELS, flat, kmeans, silhouette, unit
from .tools import law_index


@lru_cache
def atlas() -> dict:
    ix = law_index().index
    docs = ix._dense_docs()[0]
    secs = list(dict.fromkeys(c.section for c in ix.chunks))
    m = unit(np.array([docs[[i for i, c in enumerate(ix.chunks) if c.section == s]].mean(0) for s in secs]))
    title = {c.section: c.title for c in ix.chunks}
    tries = {k: max((kmeans(m, k, seed)[0] for seed in range(8)), key=lambda lab: silhouette(m, lab)) for k in range(4, 9)}
    quality = {k: round(silhouette(m, lab), 3) for k, lab in tries.items()}
    k = max(quality, key=quality.get)
    lab, xy = tries[k], flat(m)
    groups = []
    for j in sorted(set(lab.tolist())):
        inside = np.flatnonzero(lab == j)
        center = inside[np.argmax(m[inside] @ unit(m[inside].mean(0)))]
        groups.append({"id": j, "name": title[secs[center]], "size": len(inside)})
    rank, rounds = pagerank(links())
    z = np.load(MODELS / "lexicon.npz")
    count = np.sort(z["count"])[::-1].astype(float)
    at = np.unique(np.logspace(0, 4, 24).astype(int))
    slope = float(np.polyfit(np.log10(at), np.log10(count[at - 1]), 1)[0])
    return {"k": k, "silhouette": quality, "groups": groups, "rounds": rounds, "links": links(),
            "sections": [{"id": s, "title": title[s], "x": round(float(xy[i, 0]), 3), "y": round(float(xy[i, 1]), 3), "group": int(lab[i]), "rank": round(rank.get(s, 0), 4),
                          "cited": sum(s in v for v in links().values()), "similar": similar(ix, s)} for i, s in enumerate(secs)],
            "zipf": {"points": [[int(r), int(count[r - 1])] for r in at], "slope": round(slope, 2), "top": z["words"][:6].tolist()}}
