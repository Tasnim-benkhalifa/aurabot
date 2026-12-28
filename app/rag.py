import json
import time
from pathlib import Path

import faiss
import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import errors

load_dotenv()
client = genai.Client()
DATA = Path("data")


def decouper(texte, taille=200, chevauchement=40):
    mots = texte.split()
    pas = taille - chevauchement
    return [" ".join(mots[i:i + taille])
            for i in range(0, max(len(mots) - chevauchement, 1), pas)]


def embed(texte):
    for essai in range(3):
        try:
            r = client.models.embed_content(model="gemini-embedding-2", contents=texte)
            v = np.array(r.embeddings[0].values, dtype="float32")
            return v / np.linalg.norm(v)
        except errors.APIError as e:
            if e.code not in (429, 500, 503) or essai == 2:
                raise
            time.sleep(10 * (essai + 1))


def construire_index(site_id, pages):
    passages = [{"url": p["url"], "title": p["title"], "text": morceau}
                for p in pages for morceau in decouper(p["text"])]
    if not passages:
        raise ValueError("Aucun texte à indexer")

    vecteurs = np.stack([embed(f"{p['title']}\n{p['text']}") for p in passages])
    index = faiss.IndexFlatIP(vecteurs.shape[1])
    index.add(vecteurs)

    dossier = DATA / site_id
    dossier.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(dossier / "index.faiss"))
    (dossier / "metadata.json").write_text(
        json.dumps(passages, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(passages)