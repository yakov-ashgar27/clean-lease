# מגיש: יעקב אשגר
"""משוב מהמשתמש. הסימונים "עזר לי / לא עזר" נשמרים במכשיר בלבד, ונשלחים עם השאלה הבאה.

בלי סימונים (cold start) הדירוג נשאר כמו שהוא. כשיש, שאלה שדומה לשאלה קודמת מקבלת חיזוק לסעיפים שעזרו והורדה לאלה שלא:
אותו עיקרון של מערכת המלצות, עם משקל לפי הדמיון בין השאלות."""
import numpy as np

from .classify import vector
from .semantic import unit

NEAR, FORCE = 0.6, 0.3


def adjust(question, hits, judged, law):
    """judged: [{"q", "id", "good"}]. מחזיר (תוצאות בסדר חדש, הסבר)."""
    if not judged:
        return hits, ""
    v, delta = vector(question), {}
    for j in judged:
        sim = float(v @ vector(j["q"]))
        if sim >= NEAR and j["id"] in law:
            delta[j["id"]] = delta.get(j["id"], 0) + (FORCE if j["good"] else -FORCE) * sim
    delta = {i: float(np.clip(d, -2 * FORCE, 2 * FORCE)) for i, d in delta.items() if d}
    if not delta:
        return hits, ""
    have = {h["id"] for h in hits}
    hits = hits + [{"id": i, "section": law[i].section, "sections": list(law[i].sections), "title": law[i].title, "text": law[i].text, "score": 0.3, "coverage": 1.0} for i, d in delta.items() if d > 0 and i not in have]
    out = sorted(({**h, "score": round(h["score"] + delta.get(h["id"], 0), 4)} for h in hits), key=lambda h: -h["score"])
    up, down = [i for i, d in delta.items() if d > 0], [i for i, d in delta.items() if d < 0]
    return out, "לפי הסימונים שלך בשאלות דומות: " + "; ".join(x for x in (f"חוזקו {', '.join(up)}" if up else "", f"הורדו {', '.join(down)}" if down else "") if x) + "."


def refine(r, text, good, bad, k=6):
    """Rocchio מפורש: השאילתה זזה לכיוון הקטעים שסומנו כרלוונטיים ומתרחקת מאלה שסומנו כלא רלוונטיים. q' = q + 0.75·D⁺ − 0.25·D⁻"""
    ix = r.index
    q = r.expand(text, r.base_query(text))[0]
    at = {c.id: i for i, c in enumerate(ix.chunks)}
    move = {}
    for ids, w in ((good, 0.75), (bad, -0.25)):
        ids = [at[i] for i in ids if i in at]
        for i in ids:
            for t in set(ix.docs[i]):
                move[t] = move.get(t, 0) + w * ix.idf(t) * (1 + np.log(ix.docs[i].count(t))) / len(ids)
    top = max((abs(v) for v in move.values()), default=1)
    new = {t: q.get(t, 0) + v / top for t, v in move.items()}
    strong = sorted((t for t in new if new[t] > 0 and t not in q), key=lambda t: -new[t])[:10]
    q2 = {**{t: w for t in q if (w := new.get(t, q[t])) > 0}, **{t: new[t] for t in strong}} or q
    score = ix.bm25(q2) / (ix.bm25(q2).max() + 1e-9) + np.maximum(ix.meaning(q2, tuned=False), 0)
    order = np.argsort(-score, kind="stable")[:k]
    return {"added": strong, "hits": [{"id": ix.chunks[i].id, "section": ix.chunks[i].section, "title": ix.chunks[i].title, "score": round(float(score[i]), 3)} for i in order]}


def similar(ix, section, k=3):
    """סעיפים דומים לפי תוכן: דמיון קוסינוס בין וקטורי הסעיפים."""
    docs = ix._dense_docs()[0]
    secs = list(dict.fromkeys(c.section for c in ix.chunks))
    if section not in secs:
        return []
    m = unit(np.array([docs[[i for i, c in enumerate(ix.chunks) if c.section == s]].mean(0) for s in secs]))
    s = m @ m[secs.index(section)]
    title = {c.section: c.title for c in ix.chunks}
    return [{"section": secs[i], "title": title[secs[i]], "score": round(float(s[i]), 2)} for i in np.argsort(-s) if secs[i] != section][:k]
