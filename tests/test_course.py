# מגיש: יעקב אשגר
"""המרכיבים שנוספו לפי חומר הקורס."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import law_watch
from cleanlease import classify, feedback, graph, semantic
from cleanlease.agent import LAW, boiler
from cleanlease.boolean import Positional
from cleanlease.contract import split_clauses
from cleanlease.server import app
from cleanlease.spell import distance, speller
from cleanlease.tools import law_index

ROOT = Path(__file__).resolve().parent.parent
api = TestClient(app)


@pytest.fixture(scope="module")
def pos():
    return Positional(law_index().index.chunks)


def test_edit_distance():
    assert distance("cat", "cart") == distance("cart", "cat") == distance("cat", "bat") == distance("form", "from") == 1
    assert distance("חוזה", "חוזה") == 0 and distance("דירה", "ארנונה", 9) >= 3


@pytest.mark.parametrize("typed,word", [("פקידון", "פיקדון"), ("משכריר", "משכיר"), ("חוזא", "חוזה"), ("ארונה", "ארנונה"), ("בפקידון", "בפיקדון")])
def test_spelling(typed, word):
    assert speller().fix(typed)["word"] == word


def test_spelling_leaves_good_questions_alone():
    q = "בעל הבית מכר את הדירה, אני חייב לצאת?"
    assert speller().correct(q) == (q, [])
    assert api.post("/api/ask", json={"question": q}).json()["suggest"] is None


def test_word_vectors_know_related_words():
    w = semantic.words()
    from cleanlease.text import stem
    near = lambda a, b: float(w.vec(stem(a)) @ w.vec(stem(b)))
    assert near("חשמל", "גז") > near("חשמל", "ערבות") and near("שוכר", "משכיר") > near("שוכר", "חשמל")


def test_dense_finds_section_without_shared_words():
    r = law_index()
    hits = r.search("הבויילר דולף", mode="dense", k=6)["hits"]
    assert "25ח" in {h["section"] for h in r.search("הבויילר דולף ואין מים חמים", k=5)["hits"]} and hits


def test_every_engine_answers():
    m = api.get("/api/lab", params={"q": "כמה פיקדון מותר לבקש?"}).json()["models"]
    assert set(m) == {"full", "bm25", "tfidf", "ql", "lsa", "dense", "ngram"}
    assert all(h["section"] == "25י" for h in (m[k][0] for k in ("full", "bm25", "ql", "dense")))


def test_boolean(pos):
    a, b = pos.search("ערובה")[0], pos.search("מימוש")[0]
    assert pos.search("ערובה וגם מימוש")[0] == a & b == pos.search("ערובה מימוש")[0]
    assert pos.search("ערובה או מימוש")[0] == a | b
    assert pos.search("ערובה לא מימוש")[0] == a - b
    assert pos.search("ערובה וגם (מימוש או השבה)")[0] == a & (b | pos.search("השבה")[0])
    assert pos.search('"שכירות משנה"')[0] <= pos.search("שכירות משנה")[0]
    assert pos.search("ערוב*")[0]
    for bad in ("(ערובה", "וגם", "ערובה)", "ערובה או"):
        assert api.get("/api/boolean", params={"q": bad}).status_code == 422
    assert api.get("/api/boolean", params={"q": "(" * 199}).status_code == 422


def test_pagerank():
    p, _ = graph.pagerank({"a": ["b"], "b": ["c"], "c": ["b"], "d": ["b"]})
    assert abs(sum(p.values()) - 1) < 1e-6 and max(p, key=p.get) == "b" and p["a"] == p["d"]
    assert "9" in graph.links()["25ח"] and all(t in graph.links() for v in graph.links().values() for t in v)


def test_kmeans_separates_clear_groups():
    x = np.vstack([np.random.default_rng(0).normal(c, 0.05, (10, 2)) for c in (0, 3, 6)])
    lab, _ = semantic.kmeans(x, 3)
    assert [len(set(lab[i:i + 10])) for i in (0, 10, 20)] == [1, 1, 1] and len(set(lab)) == 3 and semantic.silhouette(x, lab) > 0.9


def test_topics_quality_does_not_drop():
    r = json.loads((ROOT / "eval" / "topics_results.json").read_text("utf-8"))
    m, data = classify.model(), classify.dataset()["test"]
    real = [(t, y) for t, y in data if y != "gen"]
    assert sum(m.predict(t)[0] == y for t, y in real) / len(real) > 0.9 and r["test"] == len(data)


def test_topics_in_analysis():
    text = (ROOT / "web" / "samples" / "problem.txt").read_text("utf-8")
    done = [json.loads(x) for x in api.post("/api/analyze", json={"text": text}).text.splitlines()][-1]
    assert done["type"] == "done" and "ערבויות" in done["topics"].values() and isinstance(done["absent"], list)
    short = split_clauses("1. תקופת השכירות היא 12 חודשים מיום 1.1.2027.\n2. דמי השכירות הם 5,000 ש״ח לחודש וישולמו מראש.\n3. הדירה תשמש למגורים בלבד.")
    assert "ערבויות" in classify.absent(short, classify.topics_of(short, boiler))


def test_feedback_moves_similar_questions_only():
    law, hits = LAW, law_index().search("מי מתקן את המזגן?", k=5)["hits"]
    last = hits[-1]["id"]
    assert feedback.adjust("מי מתקן את המזגן?", hits, [], law) == (hits, "")
    up, note = feedback.adjust("מי צריך לתקן מזגן?", hits, [{"q": "מי מתקן את המזגן?", "id": last, "good": True}], law)
    assert [h["id"] for h in up].index(last) < 4 and last in note
    same, note = feedback.adjust("כמה ערבות מותר לבקש?", hits, [{"q": "מי מתקן את המזגן?", "id": last, "good": True}], law)
    assert same == hits and not note


def test_refine_moves_toward_marked_section():
    q = "הדירה לא טובה"
    before = feedback.refine(law_index(), q, [], [], 40)["hits"]
    after = feedback.refine(law_index(), q, ["25ו(א)"], [], 40)["hits"]
    place = lambda hs: next((i for i, h in enumerate(hs) if h["section"] == "25ו"), 99)
    assert place(after) == 0 and place(after) <= place(before)


def test_atlas():
    a = api.get("/api/atlas").json()
    assert len(a["sections"]) == 39 and sum(g["size"] for g in a["groups"]) == 39 and -1.6 < a["zipf"]["slope"] < -0.4
    assert all(len(s["similar"]) == 3 for s in a["sections"])


def test_crawler_respects_robots_and_frontier():
    site = {"https://x.org/a": '<a href="/b">b</a><a href="/c">c</a><a href="https://y.org/d">d</a><script>no</script>טקסט', "https://x.org/b": '<a href="/a">a</a>', "https://x.org/c": ""}
    out = law_watch.crawl("https://x.org/a", {"https://x.org/b", "https://x.org/c", "https://y.org/d"}, site.__getitem__, lambda u: not u.endswith("/c"), 0)
    assert list(out) == ["https://x.org/a", "https://x.org/b"] and "no" not in "".join(out["https://x.org/a"].text)


def test_law_change_is_detected():
    full = " ".join(s.body for s in law_watch.sections())
    assert law_watch.changed(full) == []
    assert law_watch.changed(full.replace(law_watch.sections()[5].body, ""))


def test_double_question_keeps_both_sides_of_the_option():
    """שאלה שנשאלה בקול: פיקדון ואופציה יחד. בלי 25יב(ג) המודל ענה שהמועד של השוכר הוא רק תנאי חוזי."""
    from cleanlease.llm import together
    from cleanlease.tools import search_law
    hits = search_law("הייתי רוצה לבדוק כמה פיקדון מותר לבקש מתי היא צריכה צריך להודיע על האופציה", 10)["hits"]
    assert {"25י(ב)", "25יב(ב)", "25יב(ג)"} <= {h["id"] for h in together(hits)}
