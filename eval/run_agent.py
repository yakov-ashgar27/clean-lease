# מגיש: יעקב אשגר
"""הערכת הסוכן מקצה לקצה על חוזים שנבנו עם סעיפים פסולים שתולים. חוזרים על הניסוי עם מנועי אחזור שונים.
פגיעה = הסוכן סימן את סעיף החוזה הנכון עם סעיף החוק הנכון. שומר ל־eval/agent.json."""
import asyncio
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import clauses as bank
from cleanlease import tools
from cleanlease.agent import analyze
from cleanlease.llm import from_env

EXT = Path(__file__).with_name("external.txt")          # שורה לכל סעיף: "25י|נוסח פסול" או "|נוסח תקין"
if EXT.exists():
    rows = [ln.split("|", 1) for ln in EXT.read_text("utf-8").splitlines() if "|" in ln and not ln.startswith("#")]
    bank.EXTERNAL_BAD = [(t.strip(), s.strip()) for s, t in rows if s.strip()]
    bank.EXTERNAL_GOOD = [t.strip() for s, t in rows if not s.strip()] or bank.FINAL_GOOD

tools._get = lambda *a, **k: (_ for _ in ()).throw(KeyError("offline"))     # המדידה לא תלויה ברשת


def contract(split, seed):
    rnd = random.Random(f"{split}-{seed}")
    bad, good = getattr(bank, split.upper() + "_BAD"), getattr(bank, split.upper() + "_GOOD")
    rent, months = rnd.randrange(2800, 9000, 100), rnd.choice([6, 12, 12, 24])
    cap = min(rent * months / 3, rent * 3)
    over = rnd.random() < 0.5
    dep = round(cap * (rnd.uniform(1.2, 2) if over else rnd.uniform(0.4, 0.95)), -2)
    dep_text = rnd.choice(["להבטחת התחייבויותיו יפקיד השוכר פיקדון בסך {d:,.0f} ש\"ח.", "השוכר ימסור למשכיר ערבות בנקאית בסך {d:,.0f} ש\"ח."])
    body = [("המשכיר משכיר לשוכר דירה ברחוב הדוגמה 10, חיפה, למטרת מגורים.", None), (f"תקופת השכירות היא {months} חודשים, החל מיום 1.3.2027.", None),
            (f"השוכר ישלם דמי שכירות בסך {rent:,} ש\"ח לחודש.", None), (dep_text.format(d=dep), "25י" if over else None)]
    picked, used = [], set()
    for text, sec in rnd.sample(bad, len(bad)):
        if sec not in used and len(picked) < 5:
            used.add(sec)
            picked.append((text, sec))
    # סעיף תקין לא נכנס יחד עם סעיף פסול באותו נושא רק אם הוא משנה את המשמעות (זכות ביטול הדדית); כאן אין כאלה.
    picked += [(t, None) for t in rnd.sample(good, min(7, len(good)))]
    rnd.shuffle(picked)
    body += picked
    return "חוזה שכירות לדירת מגורים\n" + "\n".join(f"{i}. {t}" for i, (t, _) in enumerate(body, 1)), {i + 1: s for i, (_, s) in enumerate(body, 1) if s}


async def score(split, n, mode, brain=False, errors=None):
    tp = fp = fn = 0
    for seed in range(n):
        text, gold = contract(split, seed)
        async for e in analyze(text, mode=mode, brain=brain):
            if e["type"] == "start":
                body = {c["id"]: c["text"] for c in e["clauses"]}
            if e["type"] == "done":
                got = {(f["clause"], f["section"].split("(")[0]) for f in e["findings"] if f["level"] != "info"}
        want = set(gold.items())
        eq = {"25ו": "8", "6": "8"}
        got = {(c, eq.get(s, s)) for c, s in got}
        tp, fp, fn = tp + len(got & want), fp + len(got - want), fn + len(want - got)
        if errors is not None:
            errors += [("פספוס", s, body[c]) for c, s in want - got] + [("שווא", s, body[c]) for c, s in got - want]
    p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / max(p + r, 1e-9), 3), "planted": tp + fn, "found": tp, "false_alarms": fp}


async def main():
    n, saved = 30, Path(__file__).with_name("agent.json")
    out = json.loads(saved.read_text("utf-8")) if saved.exists() else {}
    for split in ([a for a in sys.argv[1:] if a in ("dev", "test", "final", "external")] or ("dev", "test", "final")):
        for name, mode in (("המערכת המלאה", "full"), ("BM25 בלבד", "bm25"), ("TF-IDF בלבד", "tfidf"), ("וקטורי בלבד", "lsa")):
            errs = []
            out.setdefault(split, {})[name] = r = await score(split, n, mode, errors=errs)
            print(split, name, r)
            if "-v" in sys.argv and mode == "full":
                for e in sorted(set(errs)):
                    print("   ", *e)
    if from_env():
        out.setdefault("final", {})["המערכת המלאה + מודל שפה"] = r = await score("final", 10, "full", brain=None)
        print("final + LLM", r)
    Path(__file__).with_name("agent.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    asyncio.run(main())
