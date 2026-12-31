# מגיש: יעקב אשגר
"""מדדי הערכה לאחזור מידע, ברמת הסעיף. rel הוא {סעיף: דרגת רלוונטיות} (2 = עונה ישירות, 1 = קשור)."""
import math


def section_ranking(hits):
    seen = []
    for h in hits:
        for s in h["sections"][:1]:
            if s not in seen:
                seen.append(s)
    return seen


def metrics(ranked, rel, k=5):
    good = set(rel)
    hit = [1 if s in good else 0 for s in ranked]
    ap = sum(sum(hit[: i + 1]) / (i + 1) for i, h in enumerate(hit) if h) / len(good)
    dcg = sum((2 ** rel.get(s, 0) - 1) / math.log2(i + 2) for i, s in enumerate(ranked[:k]))
    ideal = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(rel.values(), reverse=True)[:k]))
    return {"P@1": float(hit[0]) if hit else 0.0, "P@3": sum(hit[:3]) / 3, f"R@{k}": sum(hit[:k]) / len(good), "MAP": ap,
            "MRR": next((1 / (i + 1) for i, h in enumerate(hit) if h), 0.0), f"nDCG@{k}": dcg / ideal}


def pr_curve(ranked, rel):
    """עקומת דיוק־כיסוי ב־11 נקודות: הדיוק המרבי בכל רמת כיסוי 0, 0.1, …, 1 (אינטרפולציה)."""
    pts, found = [], 0
    for i, s in enumerate(ranked, 1):
        if s in rel:
            found += 1
            pts.append((found / len(rel), found / i))
    return [max((p for r, p in pts if r >= lvl / 10 - 1e-9), default=0.0) for lvl in range(11)]
