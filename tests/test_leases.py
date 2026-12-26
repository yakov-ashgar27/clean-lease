"""שלושת חוזי המבחן שהגיעו מבחוץ. אחרי התיקון הם בדיקות רגרסיה, לא מדידה עצמאית (ראו eval/leases.json)."""
import asyncio
import json
from pathlib import Path

import pytest

from cleanlease import agent
from cleanlease.contract import split_clauses

DATA = json.loads(Path("eval/leases.json").read_text("utf-8"))


def findings(text):
    async def go():
        return [e async for e in agent.analyze(text)]
    ev = asyncio.run(go())
    label = {c["id"]: c["label"] for c in ev[0]["clauses"]}
    return [(label[f["clause"]], f) for f in ev[-1]["findings"] if f["level"] != "info"], ev[-1]


@pytest.mark.parametrize("name", DATA["planted"])
def test_every_planted_clause_and_nothing_else(name):
    got, _ = findings(Path(f"web/samples/{name}.txt").read_text("utf-8"))
    extra = {"5"} if name == "test1" else set()          # הצמדה עם רצפה: מותרת, אבל מסומנת כהמלצה
    assert {c for c, _ in got} == set(DATA["planted"][name]) | extra


def test_self_eviction_quotes_the_other_law():
    got, done = findings(Path("web/samples/test3.txt").read_text("utf-8"))
    f = next(f for c, f in got if c == "19")
    assert f["level"] == "void" and f["quote"].startswith("מי שמוציא מקרקעין")
    assert "סעיף 19 לחוק המקרקעין)" in done["message"]


BASE = "1. דירה ברחוב הרצל 1 בחיפה.\n2. דמי השכירות הם 4,500 ש\"ח לחודש.\n3. תקופת השכירות מיום 1.1.2027 עד 31.12.2027.\n4. %s"


@pytest.mark.parametrize("clause", [
    "אין בהסכם זה כדי להתיר פינוי עצמי של השוכר או ניתוק שירותים לדירה.",
    "המשכיר לא יהיה רשאי להחליף מנעול או לנתק חשמל.",
    "המשכיר יהיה רשאי לפנות את השוכר לאחר קבלת פסק דין.",
    "השוכר ישלם פיצוי מוסכם של 300 ש\"ח לכל יום איחור בפינוי.",
    "בתום השכירות יחזיר השוכר את הדירה צבועה כפי שקיבל אותה, למעט בלאי סביר.",
    "סמכות השיפוט הבלעדית תהיה לבית המשפט המוסמך בחיפה.",
    "השוכר לא ישכיר את הדירה בשכירות משנה ללא הסכמת המשכיר, שלא יסרב אלא מטעמים סבירים.",
])
def test_fair_versions_are_not_flagged(clause):
    got, _ = findings(BASE % clause)
    assert not got


def test_a_line_that_starts_with_signing_date_stays_in_its_clause():
    c = split_clauses("1. דירה בחיפה עם שני חדרים.\n2. שכר הדירה צמוד למדד הידוע ביום\nחתימת ההסכם ולא יפחת.\n3. תקופה של שנה אחת מהיום.")
    assert "ולא יפחת" in c[1].text and len(c) == 3
