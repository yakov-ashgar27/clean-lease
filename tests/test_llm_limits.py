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


def test_gives_up_when_the_daily_quota_is_gone(groq):
    _, plan, slept = groq
    plan += [limited(4000), limited(4000)]
    with pytest.raises(llm.LLMError, match="המכסה"):
        asyncio.run(brain().chat([]))
    assert not slept


def test_retries_a_malformed_tool_call_once(groq):
    sent, plan, _ = groq
    plan += [httpx.Response(400, json={"error": {"code": "tool_use_failed"}})] * 2
    with pytest.raises(llm.LLMError, match="400"):
        asyncio.run(brain().chat([]))
    assert len(sent) == 2
