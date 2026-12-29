"""Tests du tableau de bord. Gemini et le réseau sont simulés.
Lancement : pip install pytest httpx  puis  python -m pytest tests"""
import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
os.environ.setdefault("GEMINI_API_KEY", "cle-de-test")
# Les tests n'utilisent jamais la base de votre .env
os.environ["DATABASE_URL"] = "sqlite://"

from fastapi.testclient import TestClient

from app import admin, db, indexation, main, rag, registre, scraper, stats

AUTH = {"Authorization": "Bearer mot-de-passe-test"}


class Immediat:
    """Exécute l'indexation tout de suite au lieu de la mettre en arrière-plan."""
    def submit(self, fonction, *args):
        fonction(*args)


@pytest.fixture
def client(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    shutil.copy(RACINE / "config" / "sites.json", tmp_path / "config")
    # les tests ne dépendent pas de l'utilisation locale (dates, statistiques, interrupteurs)
    shutil.copytree(RACINE / "data", tmp_path / "data",
                    ignore=shutil.ignore_patterns("status.json", "stats.db"))
    config = tmp_path / "config" / "sites.json"
    reglages = json.loads(config.read_text(encoding="utf-8-sig"))
    for site in reglages["sites"]:
        site["active"] = True
    config.write_text(json.dumps(reglages), encoding="utf-8")
    shutil.copytree(RACINE / "admin", tmp_path / "admin")
    monkeypatch.chdir(tmp_path)
    base = os.getenv("TEST_DATABASE_URL")  # facultatif : base PostgreSQL JETABLE, vidée à chaque test
    monkeypatch.setenv("DATABASE_URL", base or f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    db._moteurs.clear()
    rag._cache.clear()
    if base:
        from sqlalchemy import create_engine
        nettoyage = create_engine(db.adresse())
        db.tables.drop_all(nettoyage)
        nettoyage.dispose()
    monkeypatch.setenv("ADMIN_TOKEN", "mot-de-passe-test")
    dimension = rag.charger_index("site_001")[0].d
    vecteur = np.ones(dimension, dtype="float32") / np.sqrt(dimension)
    monkeypatch.setattr(rag, "embed", lambda t: vecteur)
    monkeypatch.setattr(main, "embed", lambda t: vecteur)
    monkeypatch.setattr(main, "repondre", lambda q, p: "Réponse : " + p[0]["url"])
    monkeypatch.setattr(main, "reformuler", lambda q, h: q)
    monkeypatch.setattr(indexation, "generer_profil", lambda s: [])
    monkeypatch.setattr(indexation, "crawl", lambda url: [{"url": url, "title": "T", "text": "bonjour " * 10}])
    monkeypatch.setattr(indexation, "_file", Immediat())
    monkeypatch.setattr(admin, "url_publique", lambda u: u.startswith("https://"))
    admin._echecs.clear()
    main.requetes.clear()
    return TestClient(main.app)


def question(client, site_id, **options):
    return client.post("/api/chat", json={"site_id": site_id, "message": "Quels sont les tarifs ?"}, **options)


def creer(client, url="https://nouveau.example"):
    return client.post("/api/admin/sites", headers=AUTH, json={"name": "Nouveau", "url": url})


def test_acces_protege(client, monkeypatch):
    assert client.get("/api/admin/sites").status_code == 401
    assert client.get("/api/admin/sites", headers={"Authorization": "Bearer faux"}).status_code == 401
    assert client.get("/api/admin/sites", headers=AUTH).status_code == 200
    monkeypatch.setenv("ADMIN_TOKEN", "")
    assert client.get("/api/admin/sites", headers=AUTH).status_code == 503


def test_essais_repetes_bloques(client):
    for _ in range(5):
        client.get("/api/admin/sites", headers={"Authorization": "Bearer faux"})
    assert client.get("/api/admin/sites", headers=AUTH).status_code == 429


def test_etat_des_sites_existants(client):
    sites = client.get("/api/admin/sites", headers=AUTH).json()
    assert sites[0]["indexation"] == {"etat": "termine", "pages": 3, "passages": 3, "date": None}


def test_cycle_complet(client):
    reponse = creer(client)
    assert reponse.status_code == 201
    site = reponse.json()
    sid = site["site_id"]
    assert site["indexation"]["etat"] == "termine" and site["indexation"]["date"]
    assert question(client, sid).status_code == 200
    modif = client.put(f"/api/admin/sites/{sid}", headers=AUTH,
                       json={"name": "Renommé", "url": "https://autre.example", "color": "#112233"})
    assert modif.json()["origin"] == "https://autre.example"
    assert client.get(f"/api/config/{sid}").json()["title"] == "Assistant Renommé"
    assert client.delete(f"/api/admin/sites/{sid}", headers=AUTH).status_code == 204
    assert question(client, sid).status_code == 404
    assert registre.lire(sid, "passages") is None


def test_desactivation_verifiee_par_le_serveur(client):
    client.patch("/api/admin/sites/site_001/activation", headers=AUTH, json={"active": False})
    assert question(client, "site_001").status_code == 403
    assert client.post("/api/chat", json={"site_id": "site_001", "message": "slt"}).status_code == 403
    assert client.get("/api/config/site_001").json()["active"] is False
    assert question(client, "site_002").status_code == 200
    client.patch("/api/admin/sites/site_001/activation", headers=AUTH, json={"active": True})
    assert question(client, "site_001").status_code == 200


def test_les_sites_ne_se_melangent_pas(client):
    assert "demo-school" in question(client, "site_001").json()["answer"]
    assert "demo-hotel" in question(client, "site_002").json()["answer"]


def test_origine_d_un_autre_site_refusee(client):
    origine = {"Origin": "https://tasnim-demo-hotel.onrender.com"}
    assert question(client, "site_001", headers=origine).status_code == 403


def test_echec_conserve_l_ancien_index(client, monkeypatch):
    monkeypatch.setattr(indexation, "crawl", lambda url: [])
    client.post("/api/admin/sites/site_001/reindexer", headers=AUTH)
    etat = registre.lire_etat("site_001")
    assert etat["etat"] == "echec" and etat["passages"] == 3
    assert question(client, "site_001").status_code == 200


def test_saisies_refusees(client):
    assert creer(client, "ftp://exemple.com").status_code == 422
    assert client.post("/api/admin/sites", headers=AUTH,
                       json={"name": " ", "url": "https://a.example"}).status_code == 422
    with pytest.raises(ValueError):
        registre.vider("../config")


@pytest.mark.parametrize("url", ["http://127.0.0.1", "http://localhost:8000", "http://10.0.0.1",
                                 "http://192.168.1.1", "http://169.254.169.254", "file:///etc/passwd"])
def test_adresses_internes_refusees(url):
    assert not scraper.url_publique(url)


def test_statistiques_reelles(client, monkeypatch):
    def statistiques():
        return client.get("/api/admin/statistiques", headers=AUTH).json()

    assert statistiques() == {}
    corps = {"site_id": "site_001", "message": "Tarifs ?", "session_id": "abc"}
    client.post("/api/chat", json=corps)
    client.post("/api/chat", json=corps)

    def panne(*a):
        raise RuntimeError("Gemini indisponible")

    monkeypatch.setattr(main, "repondre", panne)
    assert client.post("/api/chat", json={**corps, "session_id": "def"}).status_code == 503
    s = statistiques()["site_001"]
    assert (s["conversations"], s["messages"], s["echecs"]) == (2, 3, 1)
    assert s["temps_moyen"] >= 0


def test_progression(client, monkeypatch):
    etapes = []
    noter = registre.noter_etat
    monkeypatch.setattr(registre, "noter_etat",
                        lambda s, etat, **i: (etapes.append(i.get("etape")), noter(s, etat, **i)))
    client.post("/api/admin/sites/site_001/reindexer", headers=AUTH)
    assert etapes == [None, "exploration", "embeddings", "faiss", "questions", "fin"]


def test_les_donnees_survivent_au_redemarrage(client):
    sid = creer(client).json()["site_id"]
    client.delete("/api/admin/sites/site_002", headers=AUTH)
    client.post("/api/chat", json={"site_id": sid, "message": "Tarifs ?", "session_id": "a"})
    db._moteurs.clear()  # comme un redémarrage : seuls les enregistrements de la base restent
    rag._cache.clear()
    ids = [s["site_id"] for s in registre.lister()]
    assert sid in ids and "site_002" not in ids  # pas de réimport des fichiers
    assert question(client, sid).status_code == 200
    assert stats.resumer()[sid]["messages"] == 2
