"""Statistiques d'utilisation réelles. Aucun texte de conversation n'est enregistré."""
import hashlib
import time

from sqlalchemy import case, delete, func, insert, select

from app.db import messages, moteur


def enregistrer(site_id, session_id, duree, reussi):
    """Une panne des statistiques ne doit jamais bloquer le chatbot."""
    try:
        conversation = hashlib.sha256(session_id.encode()).hexdigest()[:16] if session_id else None
        with moteur().begin() as cnx:
            cnx.execute(insert(messages).values(date=time.time(), site_id=site_id,
                                                conversation=conversation, duree=duree,
                                                reussi=int(reussi)))
    except Exception as e:
        print("Erreur statistiques :", type(e).__name__)


def resumer():
    """Totaux par site : conversations, messages, temps moyen des réussites, échecs."""
    m = messages.c
    requete = select(m.site_id,
                     func.count(func.distinct(m.conversation)),
                     func.count(),
                     func.avg(case((m.reussi == 1, m.duree))),
                     func.sum(1 - m.reussi)).group_by(m.site_id)
    with moteur().connect() as cnx:
        return {site_id: {"conversations": c, "messages": n, "temps_moyen": t, "echecs": e}
                for site_id, c, n, t, e in cnx.execute(requete)}


def effacer(site_id):
    with moteur().begin() as cnx:
        cnx.execute(delete(messages).where(messages.c.site_id == site_id))
