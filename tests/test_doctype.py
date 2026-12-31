# מגיש: יעקב אשגר
"""מסמך שאינו חוזה שכירות נעצר, וחוזה אמיתי לא נחסם."""
import json
import random
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cleanlease.doctype import inspect
from cleanlease.server import app

OTHER = json.loads(Path("eval/doctype.json").read_text("utf-8"))["other"]
LEASES = {p.name: p.read_text("utf-8") for p in Path("web/samples").glob("*.txt")}


def test_other_documents_are_stopped():
    assert [k for k, t in OTHER.items() if inspect(t)["lease"]] == []
    assert "בנק" in inspect(OTHER["פירוט עמלות"])["message"]


def test_leases_pass_even_when_the_photo_is_poor():
    rnd = random.Random(1)
    for name, text in LEASES.items():
        assert inspect(text)["lease"], name
        noisy = "".join(rnd.choice("אבגדהוזחטיכלמנסעפצקרשת") if "א" <= c <= "ת" and rnd.random() < 0.1 else c for c in text)
        assert inspect(noisy)["lease"], name


@pytest.mark.parametrize("force", [False, True])
def test_server_stops_before_the_agent_unless_asked(force):
    c, fees = TestClient(app), OTHER["פירוט עמלות"]
    up = c.post("/api/extract", files={"file": ("a.txt", fees.encode())}).json()
    assert up["lease"] is False and "אינו חוזה שכירות" in up["message"]
    ev = [json.loads(x) for x in c.post("/api/analyze", json={"text": fees, "force": force}).text.splitlines()]
    if force:
        assert ev[-1]["type"] == "done" and "לא זוהה כחוזה שכירות" in ev[0]["reason"]
    else:
        assert [(e["type"], e["code"]) for e in ev] == [("error", "not_lease")]
