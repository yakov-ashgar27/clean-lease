# מגיש: יעקב אשגר
"""מדידה על סעיפים שלא נכתבו על ידי מפתחי המערכת (eval/external_model.json). כל סעיף נבדק בחוזה נפרד."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cleanlease import tools
from cleanlease.agent import analyze
from cleanlease.llm import from_env

BASE = """חוזה שכירות לדירת מגורים
1. המשכיר משכיר לשוכר דירה ברחוב הדוגמה 10, חיפה, למטרת מגורים.
2. תקופת השכירות היא 12 חודשים, מיום 1.3.2027 ועד יום 29.2.2028.
3. השוכר ישלם דמי שכירות בסך 5,000 ש"ח לחודש.
4. """


async def run(path="external_model.json", mode="full", brain=None):
    out = []
    for c in json.loads(Path(__file__).with_name(path).read_text("utf-8"))["clauses"]:
        async for e in analyze(BASE + c["text"], mode=mode, brain=brain):
            if e["type"] == "done":
                got = sorted({f["section"].split("(")[0] for f in e["findings"] if f["level"] != "info" and f["clause"] == 5})
        got = ["8" if g in ("6", "25ו") else g for g in got]
        out.append({"n": c["n"], "want": c["sections"], "got": got, "text": c["text"]})
    return out


def summary(rows):
    bad, good = [r for r in rows if r["want"]], [r for r in rows if not r["want"]]
    hit = [r for r in bad if set(r["got"]) & set(r["want"])]
    return {"bad": len(bad), "found": len(hit), "good": len(good), "false_alarms": sum(bool(r["got"]) for r in good)}


if __name__ == "__main__":
    tools._get = lambda *a, **k: (_ for _ in ()).throw(KeyError("offline"))
    for mode in ("full", "bm25", "tfidf", "lsa"):
        rows = asyncio.run(run(mode=mode, brain=None if from_env() else False))
        print(mode, summary(rows))
        if mode == "full":
            for r in rows:
                ok = bool(set(r["got"]) & set(r["want"])) if r["want"] else not r["got"]
                print("  ", "V" if ok else "X", r["n"], "צפוי", r["want"] or "תקין", "| נמצא", r["got"] or "כלום")
