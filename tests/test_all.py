# מגיש: יעקב אשגר
import asyncio
import json
import sys
from datetime import date
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cleanlease import agent, llm, tools
from cleanlease.checks import Finding, non_waivable
from cleanlease.contract import canonical, extract_facts, fix_ocr, fix_pdf, split_clauses
from cleanlease.corpus import CHUNKERS, section_map, other_laws
from cleanlease.evaluation import metrics, pr_curve
from cleanlease.mcp_server import ToolBox
from cleanlease.retrieval import Retriever, rrf
from cleanlease.server import app
from cleanlease.text import grams, stem, tokens

PROBLEM = (ROOT / "web/samples/problem.txt").read_text("utf-8")
CLEAN = (ROOT / "web/samples/clean.txt").read_text("utf-8")
# תשובות אמיתיות שנשמרו מה־API ב־26.12.2026
CBS = {"answer": {"from_value": 5000.0, "to_value": 5202.03, "from_index_date": "2024-11", "to_index_date": "2026-9", "change_percent": 4.0}}
HEBCAL = {"items": [{"title": "ערב", "date": "2027-04-21", "hebrew": "ערב פסח"}, {"title": "פסח", "date": "2027-04-22", "yomtov": True, "hebrew": "פסח א׳"},
                    {"title": "פסח", "date": "2027-04-28", "yomtov": True, "hebrew": "פסח ז׳"}]}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "LLM_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(tools, "_get", lambda url, params, ttl=0: CBS if "cbs" in url else HEBCAL)


def run(text, **kw):
    async def go():
        return [e async for e in agent.analyze(text, today=date(2026, 12, 26), **kw)]
    return asyncio.run(go())


def test_text():
    assert stem("והשוכר") == stem("שוכר") == stem("לשוכר")
    assert "של" not in tokens("הדירה של השוכר")


def test_index_matches_hand_computed():
    ix = Retriever("structure").index
    t = tokens("ערובה")[0]
    assert ix.postings[t] and all(ix.docs[i].count(t) == f for i, f in ix.postings[t].items())
    q = {t: 1.0}
    i = next(iter(ix.postings[t]))
    f, k1, b = ix.postings[t][i], ix.k1, ix.b
    assert ix.bm25(q)[i] == pytest.approx(ix.idf(t) * f * (k1 + 1) / (f + k1 * (1 - b + b * ix.len[i] / ix.avg)))


def test_rrf_and_metrics():
    s = rrf([[1, 2], [2, 3]])
    assert max(s, key=s.get) == 2
    m = metrics(["a", "x", "b"], {"a": 2, "b": 1})
    assert m["P@1"] == 1 and m["MRR"] == 1 and m["MAP"] == pytest.approx((1 + 2 / 3) / 2) and m["R@5"] == 1
    assert metrics(["a"], {"a": 2})["nDCG@5"] == 1


@pytest.mark.parametrize("name", CHUNKERS)
def test_chunkers_cover_the_law(name):
    others = set(other_laws()) if name == "all" else set()
    assert {s for c in CHUNKERS[name]() for s in c.sections} == set(section_map()) | others


def test_plain_text_is_never_shown():
    assert all("סאבלט" not in h["text"] for h in tools.search_law("סאבלט")["hits"])


@pytest.mark.parametrize("q,sec", [("כמה פיקדון מותר לבקש?", "25י"), ("מי משלם למתווך?", "25ט"), ("הדירה נמכרה, אני חייב לצאת?", "21")])
def test_search(q, sec):
    assert sec in [h["section"] for h in tools.search_law(q, 3)["hits"]]


def test_guarantee_cap():
    assert tools.guarantee_cap(5000, 12, 16000)["cap"] == 15000
    assert tools.guarantee_cap(5000, 6, 9000)["cap"] == 10000 and not tools.guarantee_cap(5000, 6, 10000)["exceeds"]
    assert not tools.guarantee_cap(0, 12)["ok"]


def test_external_apis():
    r = tools.cpi_linkage(5000, "2025-01-01", "2026-11-01")
    assert r["ok"] and r["linked_amount"] == 5202.03
    d = tools.date_info("2027-04-28")
    assert d["closed"] == "פסח ז׳" and d["act_by"] == "2027-04-27"
    assert tools.date_info("2027-04-24")["act_by"] == "2027-04-21"          # שבת, שישי וחג
    assert not tools.date_info("abc")["ok"]


def test_api_failure_does_not_stop_the_agent(monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("x")
    monkeypatch.setattr(tools, "_get", boom)
    done = run(PROBLEM)[-1]
    assert done["type"] == "done" and sum(f["level"] == "void" for f in done["findings"]) == 10


def test_parsing():
    c = split_clauses("1. תקופת השכירות: מיום 1.2.2027 ועד 31.1.2028.\n2.1 שכר הדירה 4,500 ש\"ח לחודש.\n3) פיקדון של שלושה חודשי שכירות ושטר חוב בסך 100,000 ש\"ח.")
    f = extract_facts(c)
    assert (f.rent, f.months, [d["amount"] for d in f.deposits]) == (4500, 12, [13500])   # שטר חוב לא נספר
    assert canonical("בעל הדירה ירשה לדייר") == "המשכיר ירשה לשוכר"
    assert fix_pdf(".5 השוכר) להלן: X(") == "5. השוכר (להלן: X)"
    # צילום: גרשיים שנקראו כ־יי, "מרץ" שנקטע, ורעש של מסך הטלפון
    assert fix_ocr("₪ +46 0\nת״ז: תייז 12, 4,600 שייח מיום 15 במר) 2027\n1") == 'ת"ז: ת"ז 12, 4,600 ש"ח מיום 15 במרץ 2027'
    photo = split_clauses("הסכם שכירות של דירה בחיפה\n1 תקופה\n\nתקופה של שנה, תסתיים ביום 14.3.2028.\n\n2. ביטוח\n\nהשוכר יבטח את תכולתו בלבד.\n3. מגורים\n\nהדירה מיועדת למגורים בלבד.\n4. הודעות יישלחו בכתב בלבד.")
    assert [c.label for c in photo] == ["", "1", "2", "3", "4"]
    f = extract_facts(photo)
    assert (str(f.start), str(f.end)) == ("2027-03-15", "2028-03-14")          # רק תאריך הסיום נקרא


def test_end_to_end():
    ev = run(PROBLEM)
    got = {(f["section"], f["level"]) for f in ev[-1]["findings"]}
    want = {"25י(ב)", "25י(ג)", "25י(ד)", "25י(ה)", "25ט(ב)", "25ח(ב)", "25", "25יג(א)", "21(ב)", "25יב(ג)"}
    assert {s for s, lv in got if lv == "void"} == want
    assert {"17", "8", "13(א)"} <= {s for s, lv in got if lv == "attention"}
    assert not [f for f in run(CLEAN)[-1]["findings"] if f["level"] != "info"]


def test_not_a_contract_and_exceptions():
    assert run("שלום עולם מה נשמע")[0]["type"] == "error"
    short = PROBLEM.replace("12 חודשים, מיום 1.2.2027 ועד יום 31.1.2028", "חודשיים, מיום 1.2.2027 ועד יום 31.3.2027").replace("14. לשוכר ניתנת אופציה", "14. הערה: אין")
    ev = run(short)
    assert not ev[0]["applies"] and not [f for f in ev[-1]["findings"] if f["level"] == "void"]


def test_critic():
    ok = lambda **k: agent.critic(Finding(1, **{"section": "25", "level": "void", "title": "", "why": "", **k}), {"25", "17"}, True, "", "")
    assert ok().confirmed and ok().quote == "חובות שהצדדים חבים זה לזה עקב השכירות ניתנים לקיזוז."
    assert not ok(section="99").confirmed and not ok(section="25י(ב)").confirmed
    assert ok(quote="ציטוט מומצא").critic and ok(section="17").level == "attention"
    assert non_waivable("25י(ב)") and not non_waivable("17") and not non_waivable("21(א)")


class FakeBrain(llm.Brain):
    """מודל מדומה: מחפש, מנסה לדווח עם סעיף מומצא, ואז מדווח נכון עם ציטוט שגוי."""
    def __init__(self, script):
        super().__init__("מדומה", "", "", "")
        self.script, self.seen = list(script), []

    async def chat(self, messages, tools=None):
        self.seen.append(messages[-1])
        return self.script.pop(0) if self.script else {"content": "סיימתי (סעיף 25)"}


def call(name, **a):
    return {"content": "", "tool_calls": [{"id": "1", "type": "function", "function": {"name": name, "arguments": json.dumps(a)}}]}


def test_llm_is_grounded_by_the_critic():
    rep = dict(clause=6, level="void", title="ת", why="כי", fix="נוסח", quote="ציטוט שהמודל המציא")
    b = FakeBrain([call("report_finding", law_section="25", **rep), call("no_such_tool"), call("search_law", query="קיזוז חובות"), call("report_finding", law_section="99", **rep),
                   call("report_finding", law_section="25", **rep), {"content": "", "tool_calls": [{"id": "2", "function": {"name": "search_law", "arguments": "{bad"}}]}])
    ev = run(CLEAN, brain=b)
    mine = [f for f in ev[-1]["findings"] if f["by"] == "מודל שפה"]
    assert len(mine) == 1 and mine[0]["quote"].startswith("חובות שהצדדים") and mine[0]["critic"]
    assert next(e for e in ev if e["type"] == "llm")["found"] == 1


def test_llm_failure_falls_back():
    class Dead(FakeBrain):
        async def chat(self, *a, **k):
            raise llm.LLMError("HTTP 429")
    ev = run(PROBLEM, brain=Dead([]))
    assert "error" in next(e for e in ev if e["type"] == "llm") and ev[-1]["type"] == "done"
    r = asyncio.run(agent.ask("כמה פיקדון מותר?", PROBLEM, brain=Dead([])))
    assert "14,400" in r["answer"] and r["sources"]


def test_ask():
    r = asyncio.run(agent.ask("מותר לקזז?", "", brain=FakeBrain([call("search_law", query="קיזוז")])))
    assert r["sources"][0]["id"] == "25"
    assert "02.12.2027" in asyncio.run(agent.ask("מתי צריך להודיע על האופציה?", PROBLEM))["answer"]


def test_mcp_tools():
    async def go():
        async with ToolBox() as t:
            return [s.name for s in t.specs], await t.call("read_section", section="25י"), await t.call("guarantee_cap", monthly_rent="x")
    names, sec, bad = asyncio.run(go())
    assert set(names) == {f.__name__ for f in tools.TOOLS} and sec["title"] == "ערובה" and not bad["ok"]


def test_server():
    c = TestClient(app)
    assert c.get("/").status_code == 200 and "default-src 'self'" in c.get("/").headers["content-security-policy"]
    ev = [json.loads(x) for x in c.post("/api/analyze", json={"text": PROBLEM}).text.splitlines()]
    assert ev[-1]["type"] == "done"
    assert c.post("/api/analyze", json={"text": "x"}).status_code == 422
    assert c.post("/api/extract", files={"file": ("a.exe", b"x")}).status_code == 415
    assert c.post("/api/extract", files={"file": ("a.pdf", b"broken")}).status_code == 422
    assert c.post("/api/extract", files={"file": ("a.txt", b"x" * (8 * 1024 * 1024 + 1))}).status_code == 413
    lab = c.get("/api/lab", params={"q": "פיקדון"}).json()
    assert set(lab["models"]) == {"tfidf", "bm25", "ql", "lsa", "dense", "ngram", "full"}
    assert c.post("/api/metrics", json={"ranked": ["25", "17"], "relevant": ["25"]}).json()["P@1"] == 1
    assert c.get("/../cleanlease/llm.py").status_code == 404


def test_quality_does_not_regress():
    sys.path.insert(0, str(ROOT / "eval"))
    import run_agent
    import run_retrieval
    r = asyncio.run(run_agent.score("final", 30, "full"))
    assert r["recall"] >= 0.9 and r["precision"] >= 0.97
    assert run_retrieval.run(Retriever("all"), "final", mode="full")["R@5"] >= 0.75


def test_external_clauses():
    sys.path.insert(0, str(ROOT / "eval"))
    import run_external
    r = run_external.summary(asyncio.run(run_external.run(brain=False)))
    assert r["found"] == 12 and r["false_alarms"] == 0


def test_second_clause_set():
    sys.path.insert(0, str(ROOT / "eval"))
    import run_external
    r = run_external.summary(asyncio.run(run_external.run("external_law.json", brain=False)))
    assert r == {"bad": 20, "found": 20, "good": 12, "false_alarms": 0}


def test_fair_clauses_that_look_like_bad_ones():
    sys.path.insert(0, str(ROOT / "eval"))
    import run_external
    rows = asyncio.run(run_external.run("lookalikes.json", brain=False))
    assert [r["text"] for r in rows if r["got"]] == []


def test_installed_app_updates_itself():
    c = TestClient(app)
    js = c.get("/sw.js")
    v = c.get("/api/health").json()["version"]
    assert f"shell-{v}" in js.text and "__" not in js.text and js.headers["cache-control"] == "no-cache"
    for path in json.loads(js.text.split("SHELL = ")[1].split(";")[0]):
        r = c.get(path)
        assert r.status_code == 200 and r.headers["x-app"] == "clean-lease" and r.headers["cache-control"] == "no-cache"
    for shot in c.get("/manifest.webmanifest").json()["screenshots"]:
        assert c.get("/" + shot["src"]).status_code == 200


def test_lab_explains_the_final_score():
    c = TestClient(app)
    r = c.get("/api/lab", params={"q": "בעל הבית החליף לי מנעול"}).json()
    top = r["models"]["full"][0]
    assert top["id"] == "19 לחוק המקרקעין" and sum(top["parts"].values()) == pytest.approx(top["score"], abs=0.01)
    flat = c.get("/api/lab", params={"q": "פיקדון", "k1": 0, "b": 0}).json()["models"]["bm25"]
    assert flat != c.get("/api/lab", params={"q": "פיקדון"}).json()["models"]["bm25"]
    assert c.get("/api/lab", params={"q": "פיקדון", "b": 2}).status_code == 422


def test_grams_and_curve():
    assert grams("מנעול")[0] == "_מנ" and set(grams("מנעול")) & set(grams("מנעולים"))
    assert pr_curve(["a", "x", "b"], {"a": 2, "b": 1}) == [1] * 6 + [pytest.approx(2 / 3)] * 5
