"""Liste des chatbots (config/sites.json) et état d'indexation de chacun."""
import json
import os
import re
import secrets
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

CONFIG = Path("config/sites.json")
DATA = Path("data")
ID_VALIDE = re.compile(r"^site_[a-z0-9]{1,16}$")
_verrou = threading.RLock()


def _ecrire(chemin, contenu):
    """Écriture atomique : le fichier n'est jamais à moitié écrit."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_name(chemin.name + ".tmp")
    temporaire.write_text(json.dumps(contenu, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporaire, chemin)


def _lire(chemin, defaut):
    try:
        return json.loads(chemin.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return defaut


def lister():
    with _verrou:
        sites = _lire(CONFIG, {"sites": []})["sites"]
    return [{"active": True, **s} for s in sites]


def trouver(site_id):
    return next((s for s in lister() if s["site_id"] == site_id), None)


def origine(url):
    morceaux = urlparse(url)
    return f"{morceaux.scheme}://{morceaux.netloc}".lower()


def creer(champs):
    with _verrou:
        sites = lister()
        # identifiant aléatoire : un site supprimé n'est jamais « recyclé »
        site_id = "site_" + secrets.token_hex(4)
        site = {"site_id": site_id, **champs, "origin": origine(champs["url"])}
        _ecrire(CONFIG, {"sites": sites + [site]})
    return site


def modifier(site_id, champs):
    with _verrou:
        sites = lister()
        site = next((s for s in sites if s["site_id"] == site_id), None)
        if site is None:
            return None
        site.update(champs)
        site["origin"] = origine(site["url"])
        _ecrire(CONFIG, {"sites": sites})
    return site


def supprimer(site_id):
    with _verrou:
        _ecrire(CONFIG, {"sites": [s for s in lister() if s["site_id"] != site_id]})
        vider(site_id)


def vider(site_id):
    """Efface les connaissances d'un site (et seulement les siennes)."""
    if not ID_VALIDE.match(site_id):
        raise ValueError("Identifiant invalide")
    shutil.rmtree(DATA / site_id, ignore_errors=True)


def noter_etat(site_id, etat, **infos):
    with _verrou:
        ancien = lire_etat(site_id)
        ancien.pop("erreur", None)
        _ecrire(DATA / site_id / "status.json", {**ancien, "etat": etat, **infos})


def lire_etat(site_id):
    etat = _lire(DATA / site_id / "status.json", None)
    if etat is not None:
        return etat
    passages = _lire(DATA / site_id / "metadata.json", None)
    if passages is None:
        return {"etat": "en_attente", "pages": 0, "passages": 0, "date": None}
    # index créé avant le tableau de bord : la date n'est pas connue
    return {"etat": "termine", "pages": len({p["url"] for p in passages}),
            "passages": len(passages), "date": None}


def maintenant():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
