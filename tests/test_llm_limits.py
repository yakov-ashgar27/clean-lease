# מגיש: יעקב אשגר
"""המכסה החינמית של Groq: מעבר למודל גיבוי, המתנה קצרה, ועצירה מסודרת."""
import asyncio
import json

import httpx
import pytest

from cleanlease import llm

OK = {"choices": [{"message": {"content": "שלום"}}]}


@pytest.fixture
def groq(monkeypatch):
    sent, plan, slept = [], [], []
    real = httpx.AsyncClient

    def handler(req):
        sent.append(json.loads(req.content))
        return plan.pop(0) if plan else httpx.Response(200, json=OK)

    async def sleep(s):
        slept.append(s)
        llm._busy.clear()
    monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(llm.asyncio, "sleep", sleep)
    llm._busy.clear()
    yield sent, plan, slept
    llm._busy.clear()


def brain():
    return llm.Brain("Groq · x", "https://x", "k", "openai/gpt-oss-120b")


def limited(s):
    return httpx.Response(429, headers={"retry-after": str(s)}, json={})


def test_switches_model_without_waiting(groq):
    sent, plan, slept = groq
    plan += [limited(30)]
    b = brain()
    assert asyncio.run(b.chat([]))["content"] == "שלום"
    assert [x["model"] for x in sent] == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"] and not slept
    assert b.name.endswith("20b")


def test_waits_for_the_shorter_quota(groq):
    sent, plan, slept = groq
    plan += [limited(30), limited(8)]
    asyncio.run(brain().chat([]))
    assert len(sent) == 3 and 7 < slept[0] < 9


def test_prefers_a_short_wait_over_the_small_model(groq):
    sent, plan, slept = groq
    plan += [limited(8)]
    asyncio.run(brain().chat([]))
    assert [x["model"] for x in sent] == ["openai/gpt-oss-120b"] * 2 and len(slept) == 1


def test_answer_gets_the_right_section_and_rejects_uncited_ones():
    from cleanlease import agent
    contract = open("web/samples/problem.txt", encoding="utf8").read()
    seen = []

    class B(llm.Brain):
        text = "לפי (סעיף 17) צריך להודיע מראש, אבל (חוזה 15) מתיר כניסה."

        async def chat(self, m, tools=None):
            seen.append(m[-1]["content"])
            return {"content": self.text}
    q = "בעל הבית רוצה להיכנס לדירה בלי להודיע לי, מותר לו?"
    r = asyncio.run(agent.ask(q, contract, brain=B("a", "", "", "")))
    assert "[17] (החוזה רשאי לקבוע אחרת)" in seen[0] and "[חוזה 15]" in seen[0]
    assert [s["id"] for s in r["sources"]] == ["17"] and "מותר לשנות בהסכמה" in r["answer"]
    for wrong in ("לפי (סעיף 17) החוזה לא יכול לגרוע מזכויות השוכר.", "לפי (סעיף 17) הסעיף בחוזה אינו תקף.", "לפי (סעיף 17) הסעיף בחוזה בטל."):
        B.text = wrong
        r = asyncio.run(agent.ask(q, contract, brain=B("a", "", "", "")))
        assert r["brain"] == "כללים בלבד" and "רשאי לקבוע אחרת" in seen[-1]
    B.text = "החוק (סעיף 17) דורש הודעה, אבל הסעיף בחוזה אינו בטל ולכן כדאי לתקן אותו."
    assert asyncio.run(agent.ask(q, contract, brain=B("a", "", "", "")))["brain"] == "a"
    B.text = "לא. לפי (סעיף 9(ב)) סעיף 15 בחוזה אינו תקף."      # טעות אמיתית של gpt-oss-120b
    r = asyncio.run(agent.ask(q, contract, brain=B("a", "", "", "")))
    assert r["brain"] == "כללים בלבד" and "17" in r["answer"] and [s["id"] for s in r["sources"]] == ["17"]
    B.text = "מ־1 בינואר 2024 הסכום הוא 5,365 ש״ח."              # תאריך הוא לא ציטוט
    assert asyncio.run(agent.ask("כמה 5000 שקל מ־2024 שווים היום לפי המדד?", contract, brain=B("a", "", "", "")))["brain"] == "a"
    B.text = "לפי (סעיף 25ט(ב)) אסור."
    assert asyncio.run(agent.ask(q, contract, brain=B("a", "", "", "")))["brain"] == "כללים בלבד"


def test_gives_up_when_the_daily_quota_is_gone(groq):
    _, plan, slept = groq
    plan += [limited(4000), limited(4000)]
    with pytest.raises(llm.LLMError, match="המכסה"):
        asyncio.run(brain().chat([]))
    assert not slept


def test_malformed_tool_calls_get_feedback_then_the_other_model(groq):
    sent, plan, _ = groq
    bad = httpx.Response(400, json={"error": {"code": "tool_use_failed", "message": "bad json", "failed_generation": "secret"}})
    plan += [bad] * 2
    asyncio.run(brain().chat([{"role": "user", "content": "q"}], [{}]))
    assert [x["model"][-4:] for x in sent] == ["120b", "120b", "-20b"]
    assert "bad json" in sent[1]["messages"][-1]["content"] and "secret" not in str(sent) and len(sent[2]["messages"]) == 2
    plan += [bad] * 4
    with pytest.raises(llm.LLMError, match="400"):
        asyncio.run(brain().chat([], [{}]))

