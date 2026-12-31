# מגיש: יעקב אשגר
"""שלושת חוזי המבחן שהגיעו מבחוץ. אחרי התיקון הם בדיקות רגרסיה, לא מדידה עצמאית (ראו eval/leases.json)."""
import asyncio
import json
from pathlib import Path

import pytest

from cleanlease import agent
from cleanlease.contract import Clause, canonical, extract_facts, split_clauses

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


@pytest.mark.parametrize("name", DATA["round2"]["after_fix"])
def test_second_round(name):
    got, done = findings(Path(f"web/samples/{name}.txt").read_text("utf-8"))
    assert {c for c, _ in got} == set(DATA["round2"]["after_fix"][name])
    assert not any("90 ימים" in f["why"] and f["section"] == "25י(ה)" for _, f in got)


def test_period_and_signatures_of_the_balanced_lease():
    f = extract_facts([Clause(c.id, c.label, canonical(c.text)) for c in split_clauses(Path("web/samples/test6.txt").read_text("utf-8"))])
    assert (str(f.start), str(f.end), f.months, f.option_tenant) == ("2027-04-01", "2028-03-31", 12, True)


@pytest.mark.parametrize("clause", [
    "המשכיר אחראי לביטוח המבנה, והשוכרים רשאים לבטח את תכולתם.",
    "הפיקדון יוחזר לשוכר בתוך 60 ימים לאחר השבת הדירה, בניכוי חובות שלא שולמו.",
    "בעלת הדירה תתקן על חשבונה כל ליקוי בתוך 30 ימים, והשוכרים יתקנו נזק שגרמו בשימוש בלתי סביר.",
    "כל צד אחראי לנזק שנגרם ברשלנותו.",
])
def test_fair_wording_in_feminine_and_plural(clause):
    assert not findings(BASE % clause)[0]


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


def test_model_cannot_invent_a_late_return():
    t = "הפיקדון יוחזר לשוכר בתוך 60 ימים ממועד סיום השכירות."
    f = lambda text: agent.critic(agent.Finding(1, "25י(ה)", "void", "חזרת ערובה", "מאוחר", by=agent.BY_LLM), {"25י"}, True, "", text)
    assert not f(t).confirmed
    late = f(t.replace("60", "120"))
    assert late.confirmed and late.level == "info"
