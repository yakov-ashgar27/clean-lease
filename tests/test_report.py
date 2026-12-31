# מגיש: יעקב אשגר
"""הסיכום ודוח ה־PDF."""
import io
import json
from pathlib import Path

import pypdfium2
import pytest
from fastapi.testclient import TestClient

from cleanlease.server import app

c = TestClient(app)


def run(name):
    ev = [json.loads(x) for x in c.post("/api/analyze", json={"text": Path(f"web/samples/{name}.txt").read_text("utf-8")}).text.strip().split("\n")]
    s, d = ev[0], ev[-1]
    return {"title": d["summary"]["title"], "date": "2026-12-26", "clauses": s["clauses"], "facts": s["facts"], **{k: d[k] for k in ("findings", "missing", "deadlines", "message", "summary")}}


def test_summary_says_only_what_was_checked():
    fair, bad = run("test6")["summary"], run("test5")["summary"]
    assert {v["label"] for v in fair["verified"]} == {"1", "2", "4", "5", "6", "7"} and len(fair["dont"]) == 1
    assert bad["title"] == "דירה ברחוב הרצל 90" and "3, 6, 7" in bad["do"][0]
    assert [v["text"] for v in bad["verified"]] == ["הערובות (10,000 ₪) לא עוברות את התקרה שבחוק (13,800 ₪)."]      # ההחזרה מותנית, ולכן לא נרשמת כתקינה


@pytest.mark.parametrize("name", ["problem", "clean", "test4"])
def test_pdf(name):
    r = c.post("/api/report", json=run(name))
    assert r.status_code == 200 and r.content[:5] == b"%PDF-" and r.headers["cache-control"] == "no-store"
    pdf = pypdfium2.PdfDocument(io.BytesIO(r.content))
    assert 1 <= len(pdf) <= 9 and len(pdf[0].get_textpage().get_text_range()) > 300


def test_pdf_escapes_the_contract_and_loads_nothing():
    from cleanlease import report
    from cleanlease.server import Report
    b = run("clean") | {"title": '<img src="http://evil/x.png">'}
    page = report.html(Report(**b))
    assert "<img" not in page and "&lt;img" in page
    assert c.post("/api/report", json=b).status_code == 200
    assert c.post("/api/report", json=b | {"clauses": [{"id": 1, "text": "x"}] * 500}).status_code == 422
