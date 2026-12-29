"""Base de données : PostgreSQL si DATABASE_URL est définie, sinon SQLite (usage local)."""
import json
import os
import threading
from pathlib import Path

from sqlalchemy import (JSON, Column, Float, Integer, LargeBinary, MetaData, String, Table,
                        create_engine, insert, select)

CONFIG = Path("config/sites.json")
DATA = Path("data")

tables = MetaData()
chatbots = Table("chatbots", tables,
                 Column("site_id", String(32), primary_key=True),
                 Column("position", Integer, nullable=False),
                 Column("config", JSON, nullable=False))
connaissances = Table("connaissances", tables,
                      Column("site_id", String(32), primary_key=True),
                      Column("version", String(32)),
                      Column("vecteurs", LargeBinary),
                      Column("passages", JSON),
                      Column("profil", JSON),
                      Column("etat", JSON))
messages = Table("messages", tables,
                 Column("id", Integer, primary_key=True),
                 Column("date", Float, nullable=False),
                 Column("site_id", String(32), nullable=False, index=True),
                 Column("conversation", String(32)),
                 Column("duree", Float, nullable=False),
                 Column("reussi", Integer, nullable=False))
meta = Table("meta", tables, Column("cle", String(32), primary_key=True))

_moteurs = {}
_verrou = threading.Lock()


def adresse():
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        DATA.mkdir(exist_ok=True)
        return f"sqlite:///{(DATA / 'aurabot.db').resolve().as_posix()}"
    for prefixe in ("postgres://", "postgresql://"):
        if url.startswith(prefixe):
            return "postgresql+psycopg://" + url[len(prefixe):]
    return url


def moteur():
    """Crée les tables à la première utilisation et importe les fichiers existants."""
    url = adresse()
    with _verrou:
        if url not in _moteurs:
            nouveau = create_engine(url, pool_pre_ping=True)  # reconnexion après une mise en veille
            tables.create_all(nouveau)
            _importer(nouveau)
            _moteurs[url] = nouveau
        return _moteurs[url]


def _lire(chemin):
    return json.loads(chemin.read_text(encoding="utf-8-sig")) if chemin.exists() else None


def _importer(cible):
    """Une seule fois : reprend config/sites.json et data/ pour ne rien perdre."""
    with cible.begin() as cnx:
        if cnx.execute(select(meta.c.cle).where(meta.c.cle == "import")).first():
            return
        sites = (_lire(CONFIG) or {"sites": []})["sites"]
        for position, site in enumerate(sites):
            site_id = site["site_id"]
            dossier = DATA / site_id
            index = dossier / "index.faiss"
            cnx.execute(insert(chatbots).values(site_id=site_id, position=position,
                                                config={"active": True, **site}))
            cnx.execute(insert(connaissances).values(
                site_id=site_id,
                version="import",
                vecteurs=index.read_bytes() if index.exists() else None,
                passages=_lire(dossier / "metadata.json"),
                profil=_lire(dossier / "profile.json"),
                etat=_lire(dossier / "status.json")))
        cnx.execute(insert(meta).values(cle="import"))
