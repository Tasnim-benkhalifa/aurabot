import json
import os
import time
from collections import defaultdict
from pathlib import Path

import faiss
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from app import memory
from app.llm import FALLBACKS, reformuler, repondre
from app.rag import DATA, embed
import re
from difflib import get_close_matches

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

requetes = defaultdict(list)


@app.middleware("http")
async def limiter(request: Request, call_next):
    if request.url.path == "/api/chat" and request.method == "POST":
        ip = request.headers.get("x-forwarded-for", request.client.host).split(",")[0]
        now = time.time()
        requetes[ip] = [t for t in requetes[ip] if now - t < 60]
        if len(requetes[ip]) >= 10:
            return JSONResponse({"detail": "Trop de requêtes"}, status_code=429)
        requetes[ip].append(now)
    return await call_next(request)


def simplifier(texte):
    lettres = re.sub(r"[^\w\s]", "", texte.lower()).strip()
    return re.sub(r"(.)\1+", r"\1", lettres)  # saluuut -> salut


SALUTATIONS = {simplifier(mot) for mot in (
    "salut", "slt", "bonjour", "bjr", "bnjr", "bonsoir", "bsr", "coucou", "cc",
    "hello", "hey", "hi", "salam", "slm", "aslema", "ahla")}


def est_salutation(message):
    return bool(get_close_matches(simplifier(message), SALUTATIONS, n=1, cutoff=0.8))


class Question(BaseModel):
    site_id: str
    message: str = Field(min_length=1, max_length=500)
    session_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9-]+$")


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

    if est_salutation(q.message):
        anglais = simplifier(q.message) in {simplifier(m) for m in ("hello", "hey", "hi")}
        accueil = ("Hello! What would you like to know about this website?" if anglais
                   else "Bonjour ! Que souhaitez-vous savoir sur ce site ?")
        return {"answer": accueil, "sources": []}

    
    try:
        historique = memory.historique(q.site_id, q.session_id) if q.session_id else []
        question = reformuler(q.message, historique)

        dossier = DATA / q.site_id
        index = faiss.read_index(str(dossier / "index.faiss"))
        passages = json.loads((dossier / "metadata.json").read_text(encoding="utf-8"))
        _, ids = index.search(embed(question).reshape(1, -1), min(4, index.ntotal))
        trouves = [passages[i] for i in ids[0]]
        # la page d'accueil donne la vue d'ensemble (totaux, catégories)
        contexte = trouves if passages[0] in trouves else [passages[0], *trouves]
        reponse = repondre(question, contexte)
    except Exception as e:
        print("Erreur chat :", e)
        raise HTTPException(503, "Service momentanément indisponible")

    if q.session_id:
        memory.ajouter(q.site_id, q.session_id, q.message, reponse)

    sources = [] if any(f in reponse for f in FALLBACKS.values()) else list(
        {p["url"]: {"title": " ".join(p["title"].split()), "url": p["url"]}
         for p in trouves}.values())[:3]
    return {"answer": reponse, "sources": sources}


@app.get("/api/config/{site_id}")
def configuration(site_id: str):
    site = SITES.get(site_id)
    if site is None:
        raise HTTPException(404, "Site inconnu")
    fichier = DATA / site_id / "profile.json"
    profil = json.loads(fichier.read_text(encoding="utf-8")) if fichier.exists() else {}
    return {"title": f"Assistant {site['name']}", "questions": profil.get("questions", [])}


@app.get("/widget.js")
def widget():
    return FileResponse("widget/widget.js", media_type="text/javascript")


@app.get("/test/{site_id}", response_class=HTMLResponse)
def test_page(site_id: str):
    if site_id not in SITES:
        raise HTTPException(404, "Site inconnu")
    return f'<h1>Test</h1><script src="/widget.js" data-site-id="{site_id}"></script>'