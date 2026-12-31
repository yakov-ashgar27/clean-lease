# מגיש: יעקב אשגר
"""ניתוח קישורים: סעיף שמפנה לסעיף אחר הוא קישור, ו־PageRank מודד אילו סעיפים מרכזיים בחוק."""
import re
from functools import lru_cache

import numpy as np

from .corpus import section_map

REF = re.compile(r"(?:סעיף|סעיפים|בסעיף|לסעיף|וסעיף|מסעיף|שבסעיף) (?:קטן )?(\d+[א-ת]*)((?:\([^)]*\))*(?:(?:,| ו־?| או | עד )\s*\d+[א-ת]*(?:\([^)]*\))*)*)")


@lru_cache
def links() -> dict[str, list[str]]:
    ids, out = section_map(), {}
    for sid, s in ids.items():
        found = [x for m in REF.finditer(s.body) for x in [m.group(1), *re.findall(r"(?<!\()\d+[א-ת]*", m.group(2) or "")]]
        if sid.startswith("תוספת"):
            found += re.findall(r"סעיף (\d+[א-ת]*)", s.title)
        out[sid] = [x for x in dict.fromkeys(found) if x in ids and x != sid]
        for t in ("ראשונה", "שנייה"):
            if f"תוספת ה{t}" in s.body and f"תוספת {t}" in ids and sid != f"תוספת {t}":
                out[sid].append(f"תוספת {t}")
    return out


def pagerank(graph: dict[str, list[str]], damping=0.85, tol=1e-10):
    """שיטת החזקה: p = (1-d)/n + d·M·p. מסלול בלי יציאה מפזר את המשקל שלו שווה בשווה."""
    ids = list(graph)
    n, at = len(ids), {s: i for i, s in enumerate(ids)}
    m = np.full((n, n), 1 / n)
    for s, outs in graph.items():
        if outs:
            m[:, at[s]] = 0
            for t in outs:
                m[at[t], at[s]] = 1 / len(outs)
    p, rounds = np.full(n, 1 / n), 0
    while True:
        new = (1 - damping) / n + damping * m @ p
        rounds += 1
        if np.abs(new - p).sum() < tol or rounds > 500:
            return {s: float(new[at[s]]) for s in ids}, rounds
        p = new


@lru_cache
def section_rank() -> dict[str, float]:
    p = pagerank(links())[0]
    top = max(p.values())
    return {s: v / top for s, v in p.items()}
