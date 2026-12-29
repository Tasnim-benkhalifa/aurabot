"""Chatbots, connaissances et état d'indexation, enregistrés dans la base."""
import re
import secrets
import threading
from datetime import datetime, timezone
from urllib.parse import urlparse

from sqlalchemy import delete, func, insert, select, update

from app.db import chatbots, connaissances, moteur

ID_VALIDE = re.compile(r"^site_[a-z0-9]{1,16}$")
_verrou = threading.RLock()


def lister():
    with moteur().connect() as cnx:
        return cnx.execute(select(chatbots.c.config).order_by(chatbots.c.position)).scalars().all()


def trouver(site_id):
    with moteur().connect() as cnx:
        return cnx.execute(select(chatbots.c.config).where(chatbots.c.site_id == site_id)).scalar()


def origine(url):
    morceaux = urlparse(url)
    return f"{morceaux.scheme}://{morceaux.netloc}".lower()


def creer(champs):
    # identifiant aléatoire : un site supprimé n'est jamais « recyclé »
    site_id = "site_" + secrets.token_hex(4)
    site = {"site_id": site_id, **champs, "origin": origine(champs["url"])}
    with _verrou, moteur().begin() as cnx:
        position = cnx.execute(select(func.coalesce(func.max(chatbots.c.position), -1))).scalar() + 1
        cnx.execute(insert(chatbots).values(site_id=site_id, position=position, config=site))
        cnx.execute(insert(connaissances).values(site_id=site_id))
    return site


def modifier(site_id, champs):
    with _verrou:
        site = trouver(site_id)
        if site is None:
            return None
        site.update(champs)
        site["origin"] = origine(site["url"])
        with moteur().begin() as cnx:
            cnx.execute(update(chatbots).where(chatbots.c.site_id == site_id).values(config=site))
    return site


def supprimer(site_id):
    with _verrou, moteur().begin() as cnx:
        cnx.execute(delete(chatbots).where(chatbots.c.site_id == site_id))
        cnx.execute(delete(connaissances).where(connaissances.c.site_id == site_id))


def lire(site_id, champ):
    """Lit un champ des connaissances d'un site (passages, profil, etat, vecteurs, version)."""
    with moteur().connect() as cnx:
        return cnx.execute(select(connaissances.c[champ])
                           .where(connaissances.c.site_id == site_id)).scalar()


def ecrire(site_id, **champs):
    """Met à jour les connaissances d'un site, et seulement les siennes."""
    if not ID_VALIDE.match(site_id):
        raise ValueError("Identifiant invalide")
    with moteur().begin() as cnx:
        resultat = cnx.execute(update(connaissances)
                               .where(connaissances.c.site_id == site_id).values(**champs))
        if resultat.rowcount == 0:
            raise ValueError("Chatbot inconnu")


def vider(site_id):
    ecrire(site_id, version=None, vecteurs=None, passages=None, profil=None, etat=None)


def noter_etat(site_id, etat, **infos):
    with _verrou:
        ancien = lire_etat(site_id)
        ancien.pop("erreur", None)
        ecrire(site_id, etat={**ancien, "etat": etat, **infos})


def lire_etat(site_id):
    etat = lire(site_id, "etat")
    if etat is not None:
        return dict(etat)
    passages = lire(site_id, "passages")
    if passages is None:
        return {"etat": "en_attente", "pages": 0, "passages": 0, "date": None}
    # index créé avant le tableau de bord : la date n'est pas connue
    return {"etat": "termine", "pages": len({p["url"] for p in passages}),
            "passages": len(passages), "date": None}


def maintenant():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
