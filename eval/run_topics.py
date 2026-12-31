# מגיש: יעקב אשגר
"""הערכת מסווג הנושאים: תיקוף צולב על סט האימון, ומבחן על ששת החוזים שבאו מבחוץ. שומר ל־eval/topics_results.json."""
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cleanlease import classify as C
from cleanlease.agent import boiler
from cleanlease.contract import Clause


def f1(pairs):
    out = {}
    for t in {y for y, _ in pairs}:
        tp = sum(y == t == p for y, p in pairs)
        out[t] = round(2 * tp / (sum(y == t for y, _ in pairs) + sum(p == t for _, p in pairs)), 2)
    return out


def main():
    d = C.dataset()
    data = [tuple(x) for x in d["train"]]
    random.Random(1).shuffle(data)
    cv = sum(C.Topics([x for i, x in enumerate(data) if i % 10 != f]).predict(t)[0] == y for f in range(10) for t, y in data[f::10]) / len(data)
    m, nb = C.model(), C.NaiveBayes(data)
    test = [(y, "gen" if boiler(Clause(0, "", t)) else m.predict(t)[0]) for t, y in d["test"]]
    acc = lambda ps: round(sum(a == b for a, b in ps) / len(ps), 3)
    score = f1(test)
    out = {"train": len(data), "test": len(test), "topics": len(C.TOPICS), "cv": round(cv, 3), "first_run_nb": 0.804, "nb": acc([(y, max(s := nb.scores(t), key=s.get)) for t, y in d["test"]]), "accuracy": acc(test),
           "macro_f1": round(sum(score.values()) / len(score), 3), "f1": score, "majority": round(Counter(y for y, _ in test).most_common(1)[0][1] / len(test), 3)}
    Path(__file__).with_name("topics_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(out, ensure_ascii=False))
    print([(y, p) for y, p in test if y != p])


if __name__ == "__main__":
    main()
