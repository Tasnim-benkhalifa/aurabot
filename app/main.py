import json
from pathlib import Path
import os

import faiss
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.llm import FALLBACK, repondre
from app.rag import DATA, embed
from fastapi.responses import FileResponse, HTMLResponse


config = json.loads(Path("config/sites.json").read_text(encoding="utf-8-sig"))
SITES = {s["site_id"]: s for s in config["sites"]}
LOCAL = ["http://127.0.0.1:8000", "http://localhost:8000"]
if os.getenv("RENDER_EXTERNAL_URL"):
    LOCAL.append(os.getenv("RENDER_EXTERNAL_URL"))

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[s["origin"] for s in SITES.values()] + LOCAL,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
import time
from collections import defaultdict
from fastapi.responses import JSONResponse

historique = defaultdict(list)


@app.middleware("http")
async def limiter(request: Request, call_next):
    if request.url.path == "/api/chat" and request.method == "POST":
        ip = request.headers.get("x-forwarded-for", request.client.host).split(",")[0]
        now = time.time()
        historique[ip] = [t for t in historique[ip] if now - t < 60]
        if len(historique[ip]) >= 10:
            return JSONResponse({"detail": "Trop de requêtes"}, status_code=429)
        historique[ip].append(now)
    return await call_next(request)


class Question(BaseModel):
    site_id: str
    message: str = Field(min_length=1, max_length=500)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/chat")
def chat(q: Question, request: Request):
    site = SITES.get(q.site_id)
    if site is None:
        raise HTTPException(404, "Site inconnu")
    origin = request.headers.get("origin")
    if origin and origin not in [site["origin"], *LOCAL]:
        raise HTTPException(403, "Origine non autorisée")

    try:
        dossier = DATA / q.site_id
        index = faiss.read_index(str(dossier / "index.faiss"))
        passages = json.loads((dossier / "metadata.json").read_text(encoding="utf-8"))
        _, ids = index.search(embed(q.message).reshape(1, -1), min(4, index.ntotal))
        trouves = [passages[i] for i in ids[0]]
        reponse = repondre(q.message, trouves)
    except Exception as e:
        print("Erreur chat :", e)
        raise HTTPException(503, "Service momentanément indisponible")

    sources = [] if FALLBACK in reponse else list(
        {p["url"]: {"title": p["title"], "url": p["url"]} for p in trouves}.values())
    return {"answer": reponse, "sources": sources}



@app.get("/widget.js")
def widget():
    return FileResponse("widget/widget.js", media_type="text/javascript")


@app.get("/test/{site_id}", response_class=HTMLResponse)
def test_page(site_id: str):
    if site_id not in SITES:
        raise HTTPException(404, "Site inconnu")
    return f'<h1>Test</h1><script src="/widget.js" data-site-id="{site_id}"></script>'