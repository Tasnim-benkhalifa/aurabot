import time
import uuid

import faiss
import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import errors
from sqlalchemy import select

from app import registre
from app.db import connaissances, moteur

load_dotenv()
client = genai.Client()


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


def construire_index(site_id, pages, progres=lambda *a: None):
    passages = [{"url": p["url"], "title": p["title"], "text": morceau}
                for p in pages for morceau in decouper(p["text"])]
    if not passages:
        raise ValueError("Aucun texte à indexer")

    vecteurs = []
    for numero, p in enumerate(passages):
        progres("embeddings", numero, len(passages))
        vecteurs.append(embed(f"{p['title']}\n{p['text']}"))
    progres("faiss")
    vecteurs = np.stack(vecteurs)
    index = faiss.IndexFlatIP(vecteurs.shape[1])
    index.add(vecteurs)

    # une seule transaction : en cas d'échec, l'ancien index reste en place
    registre.ecrire(site_id, version=uuid.uuid4().hex,
                    vecteurs=faiss.serialize_index(index).tobytes(), passages=passages)
    return len(passages)


_cache = {}


def charger_index(site_id):
    """Garde l'index en mémoire et ne le relit que s'il a changé."""
    version = registre.lire(site_id, "version")
    if version is None:
        raise ValueError("Site non indexé")
    cle = (site_id, version)
    if cle not in _cache:
        with moteur().connect() as cnx:  # vecteurs et passages lus ensemble
            ligne = cnx.execute(select(connaissances.c.version, connaissances.c.vecteurs,
                                       connaissances.c.passages)
                                .where(connaissances.c.site_id == site_id)).one()
        for ancienne in [k for k in _cache if k[0] == site_id]:
            del _cache[ancienne]
        cle = (site_id, ligne.version)
        _cache[cle] = (faiss.deserialize_index(np.frombuffer(ligne.vecteurs, dtype="uint8")),
                       ligne.passages)
    return _cache[cle]
