# מגיש: יעקב אשגר
"""חוזה לדוגמה בנוסח מקובל: תאריכים במילים, "אפשרות להאריך" ונספח ליקויים."""
import asyncio

from cleanlease import agent
from cleanlease.contract import extract_facts, split_clauses

LEASE = """הסכם שכירות. דירה ברחוב נורדאו 18. ת"ז 012345678 ת"ז 309876543
.3 תקופת השכירות
תקופת השכירות תחל ביום 1 בינואר 2027 ותסתיים ביום 31 בדצמבר .2027 מסירת החזקה תיעשה במועד.
.5 דמי השכירות
השוכר ישלם למשכיר סך של 5,400 ש״ח לחודש, עד ליום 1 בכל חודש.
.13 בטוחות
להבטחת התחייבויות השוכר יימסרו: פיקדון מזומן בסך %s ש״ח ושטר חוב על סך 15,000 ש״ח בערבות ערב אחד.
.17 הארכה
לשוכר ניתנת אפשרות להאריך את השכירות ב־12 חודשים נוספים, בהודעה לא יאוחר מ־60 ימים לפני תום התקופה.
נספח: מצב הדירה וליקויים קיימים: שריטה ברצפה. ציוד: מזגן.
הסכם שכירות (מסמך לדוגמה) 3 of 2 Page"""


def run(amount):
    async def go():
        return [e async for e in agent.analyze(LEASE % amount)][-1]
    return asyncio.run(go())


def test_word_dates_and_option():
    f = extract_facts(split_clauses(LEASE % "16,200"))
    assert (str(f.start), str(f.end), f.months, f.option_tenant) == ("2027-01-01", "2027-12-31", 12, True)


def test_deposit_exactly_at_the_cap_is_fine_and_one_above_is_not():
    ok, bad = run("16,200"), run("18,000")
    assert not ok["findings"] and not ok["missing"]
    assert [f["section"] for f in bad["findings"]] == ["25י(ב)"]
    assert "2027-11-01" in [d["date"] for d in ok["deadlines"]]


def test_model_cannot_overrule_the_deposit_calculation():
    """טעות אמיתית של gpt-oss-20b: שטר החוב נספר בתקרת הפיקדון."""
    from test_all import FakeBrain, call
    rep = dict(level="void", title="ת", why="כי", fix="נוסח", quote="")
    b = FakeBrain([call("search_law", query="תקרת ערובה פיקדון ערבות בנקאית"), call("report_finding", clause=4, law_section="25י(ב)", **rep),
                   call("report_finding", clause=4, law_section="25י(ד)", **rep)])

    async def go():
        return [e async for e in agent.analyze(LEASE % "16,200", brain=b)]
    ev = asyncio.run(go())
    assert "שטר חוב" in str(next(e for e in ev if e["type"] == "critic")["dropped"])
    assert [(f["section"], f["level"]) for f in ev[-1]["findings"]] == [("25י(ד)", "info")] and not ev[-1]["message"]
