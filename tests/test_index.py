# מגיש: יעקב אשגר
"""האינדקס השמור בתיקייה index/ זהה למה שהמנוע בונה מהמאגר, וקובצי הקוד כוללים את שם המגיש."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, "scripts")
from build_index import inverted

from cleanlease.retrieval import Retriever


def test_saved_index_matches_the_engine():
    ix = Retriever("all").index
    chunks = [json.loads(x) for x in Path("index/chunks.jsonl").read_text("utf-8").splitlines()]
    assert [c["id"] for c in chunks] == [c.id for c in ix.chunks] and [c["text"] for c in chunks] == [c.text for c in ix.chunks]
    assert json.loads(Path("index/inverted_index.json").read_text("utf-8")) == inverted(ix)
    assert np.allclose(np.load("index/vectors_word2vec.npy"), ix._dense_docs()[0], atol=1e-3)


def test_every_code_file_names_the_author():
    files = [p for p in subprocess.run(["git", "ls-files", "-z", "*.py", "*.js"], capture_output=True, text=True).stdout.split("\0") if p]
    assert files and [f for f in files if "יעקב אשגר" not in Path(f).read_text("utf-8").split("\n", 1)[0]] == []


def test_notebook_names_the_author_and_type():
    nb = json.loads(Path("clean_lease.ipynb").read_text("utf-8"))
    first = "".join(nb["cells"][0]["source"])
    assert "יעקב אשגר" in first and "Agentic RAG" in first
