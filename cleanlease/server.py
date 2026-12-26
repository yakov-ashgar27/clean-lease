"""שרת האפליקציה. החוזה נשמר בזיכרון לזמן הבדיקה בלבד ולא נכתב לדיסק."""
import hashlib
import json
import re
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, llm
from .contract import read_file
from .corpus import SOURCE_URL, sections
from .evaluation import metrics, section_ranking
from .retrieval import order
from .text import grams, tokens
from .tools import law_index

ROOT = Path(__file__).resolve().parent.parent
MAX_FILE = 8 * 1024 * 1024
# מזהה הגרסה מחושב מתוכן קבצי האתר, ולכן כל שינוי בהם מפעיל עדכון אצל מי שהתקין, בלי להעלות מספר ידנית
SHELL = ["index.html", "style.css", "app.js", "manifest.webmanifest", *sorted(f"{d}/{p.name}" for d in ("fonts", "icons") for p in (ROOT / "web" / d).iterdir())]
VERSION = hashlib.sha256(b"".join((ROOT / "web" / f).read_bytes() for f in [*SHELL, "sw.js"])).hexdigest()[:8]
app = FastAPI(title="חוזה נקי", docs_url="/api/docs", redoc_url=None)
_hits: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method == "POST":
        ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
        q, now = _hits[ip], time.time()
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= 150:
            return StreamingResponse(iter(['{"detail":"יותר מדי בקשות. נסו שוב בעוד דקה."}']), 429, media_type="application/json")
        q.append(now)
        if len(_hits) > 5000:
            _hits.clear()
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["X-App"] = "clean-lease"                      # כך הדפדפן מבדיל בין האתר לבין מסך ההמתנה של שרת שמתעורר
    r.headers.setdefault("Cache-Control", "no-cache")
    if not request.url.path.startswith("/api/docs"):
        r.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'self'"
    return r


class Contract(BaseModel):
    text: str = Field(min_length=20, max_length=60_000)


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    contract: str = Field("", max_length=60_000)


@app.get("/api/health")
def health():
    b = llm.from_env()
    return {"ok": True, "brain": b.name if b else None, "version": VERSION}


@app.post("/api/extract")
async def extract(file: UploadFile):
    data = await file.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise HTTPException(413, "הקובץ גדול מ־8MB.")
    try:
        text = (await run_in_threadpool(read_file, file.filename or "", data)).strip()
    except ValueError as e:
        raise HTTPException(415, str(e)) from e
    except Exception as e:                                        # קובץ פגום, מוצפן או OCR שנכשל
        raise HTTPException(422, "לא הצלחתי לקרוא את הקובץ. נסו קובץ אחר או תמונה ברורה יותר.") from e
    if len(text) < 60:
        raise HTTPException(422, "כמעט לא נמצא טקסט בקובץ. נסו לצלם מקרוב, ישר ובאור טוב.")
    lost = len(re.findall(r"(?m)^0+ (?=[א-ת])", text))
    return {"text": text[:60_000], "warning": f"ב־{lost} שורות נראה שמספר לא נקרא במלואו (מופיע 0). תקנו לפני הבדיקה." if lost else ""}


@app.post("/api/analyze")
async def analyze(c: Contract):
    async def stream():
        try:
            async for e in agent.analyze(c.text):
                yield json.dumps(e, ensure_ascii=False, default=str) + "\n"
        except Exception:
            app.state.last_error = True
            yield json.dumps({"type": "error", "message": "הבדיקה נכשלה באמצע. נסו שוב."}, ensure_ascii=False) + "\n"
            raise
    return StreamingResponse(stream(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.post("/api/ask")
async def ask(q: Question):
    return await agent.ask(q.question, q.contract)


@app.get("/api/lab")
def lab(q: str, k1: float = 1.4, b: float = 0.6):
    """מעבדת האחזור: אותה שאילתה בכל מודל, עם פירוט הציון. k1 ו־b הם הפרמטרים של BM25."""
    if not (0 <= k1 <= 3 and 0 <= b <= 1):
        raise HTTPException(422, "k1 בין 0 ל־3, ו־b בין 0 ל־1")
    if not 2 <= len(q) <= 300:
        raise HTTPException(422, "שאילתה של 2 עד 300 תווים")
    r = law_index()
    ix = r.index
    base = r.base_query(q)
    full, added = r.expand(q, base)
    terms = [{"term": t, "weight": round(w, 2), "df": len(ix.postings.get(t, ())), "idf": round(ix.idf(t), 2), "added": t in added,
              "postings": [[ix.chunks[i].id, f] for i, f in sorted(ix.postings.get(t, {}).items(), key=lambda x: -x[1])[:8]]} for t, w in full.items()]
    models = {}
    for m in ("tfidf", "bm25", "lsa", "ngram", "full"):
        models[m] = r.search(q, k=6, mode=m, trace=True, k1=k1, b=b)["hits"]
    _, fb = r.feedback(full, order(ix.bm25(full)))
    return {"terms": terms, "added": added, "feedback": fb, "models": models, "tokens": tokens(q), "grams": grams(q)[:12], "params": {"k1": k1, "b": b}, "index": {"chunks": ix.n, "vocab": len(ix.vocab), "avg_len": round(ix.avg, 1)}}


class Judged(BaseModel):
    ranked: list[str] = Field(max_length=60)
    relevant: list[str] = Field(min_length=1, max_length=40)


@app.post("/api/metrics")
def judge(j: Judged):
    """מדדים לשאילתה אחת, לפי מה שהמשתמש סימן כרלוונטי."""
    return metrics(section_ranking([{"sections": [s]} for s in j.ranked]), dict.fromkeys(j.relevant, 1))


@app.get("/api/eval")
def evaluation():
    out = {}
    for name in ("retrieval", "agent", "history", "external", "leases", "holdout_results"):
        p = ROOT / "eval" / f"{name}.json"
        out[name] = json.loads(p.read_text("utf-8")) if p.exists() else None
    return out


@app.get("/api/law")
def law():
    return {"url": SOURCE_URL, "sections": [s.__dict__ for s in sections()]}


@app.get("/")
def home():
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/sw.js")
def worker():
    files = json.dumps(["/", *(f"/{f}" for f in SHELL if f != "index.html")])
    js = (ROOT / "web" / "sw.js").read_text("utf-8").replace("__VERSION__", VERSION).replace('"__SHELL__"', files)
    return Response(js, media_type="text/javascript")


app.mount("/", StaticFiles(directory=ROOT / "web"), name="web")
