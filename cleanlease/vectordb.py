# מגיש: יעקב אשגר
"""מסד וקטורי מקומי (Chroma) וקידוד במודל שפה מקומי (Ollama). משמש את המחברת ואת בניית התיקייה index/.

השרת החי לא טוען את הקובץ הזה: מודל קידוד לא נכנס בחצי ג׳יגה הזיכרון של השרת החינמי, ולכן שם הווקטורים הם Word2Vec בלבד."""
import json
import os
from pathlib import Path

import httpx

INDEX = Path(__file__).resolve().parent.parent / "index"
OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")


class Local:
    """מודלים שרצים על המחשב עצמו דרך Ollama. שום טקסט לא יוצא החוצה."""

    def __init__(self, encoder="bge-m3", llm="gemma3:4b", url=OLLAMA):
        self.encoder, self.llm, self.url = encoder, llm, url

    def _post(self, path, body):
        r = httpx.post(self.url + path, json=body, timeout=600)
        r.raise_for_status()
        return r.json()

    def ready(self):
        """אילו מהמודלים מותקנים כרגע."""
        try:
            have = {m["name"].removesuffix(":latest") for m in httpx.get(self.url + "/api/tags", timeout=3).json()["models"]}
        except (httpx.HTTPError, KeyError, ValueError):
            have = set()
        return {"encoder": self.encoder in have, "llm": self.llm in have}

    def encode(self, texts):
        return self._post("/api/embed", {"model": self.encoder, "input": list(texts)})["embeddings"]

    def chat(self, system, user, schema=None, tokens=300):
        body = {"model": self.llm, "stream": False, "options": {"temperature": 0, "num_predict": tokens, "num_ctx": 4096},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if schema:
            body["format"] = schema                                    # המודל חייב להחזיר JSON במבנה הזה
        out = self._post("/api/chat", body)["message"]["content"].strip()
        return json.loads(out) if schema else out


class VectorDB:
    """אוסף קטעים ב־Chroma, שמור בתיקייה. הווקטורים מגיעים מבחוץ, כדי שאפשר יהיה להשוות מקודדים."""

    def __init__(self, path=INDEX / "chroma"):
        import chromadb
        from chromadb.config import Settings
        self.client = chromadb.PersistentClient(str(path), settings=Settings(anonymized_telemetry=False))

    def store(self, name, chunks, vectors):
        if name in {c.name for c in self.client.list_collections()}:
            self.client.delete_collection(name)
        col = self.client.create_collection(name, configuration={"hnsw": {"space": "cosine"}}, embedding_function=None)
        col.add(ids=[c.id for c in chunks], embeddings=[[float(x) for x in v] for v in vectors], documents=[c.text for c in chunks],
                metadatas=[{"section": c.section, "title": c.title, "group": c.group} for c in chunks])
        return col.count()

    def search(self, name, vector, k=5):
        r = self.client.get_collection(name, embedding_function=None).query(query_embeddings=[[float(x) for x in vector]], n_results=k)
        return [{"id": i, "section": m["section"], "title": m["title"], "text": t, "score": round(1 - d, 3)}
                for i, m, t, d in zip(r["ids"][0], r["metadatas"][0], r["documents"][0], r["distances"][0])]
