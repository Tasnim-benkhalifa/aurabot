"""Statistiques d'utilisation réelles (SQLite). Aucun texte de conversation n'est enregistré."""
import hashlib
import sqlite3
import time
from contextlib import closing

from app import registre


def _base():
    registre.DATA.mkdir(exist_ok=True)
    base = sqlite3.connect(registre.DATA / "stats.db", timeout=5)
    base.execute("""CREATE TABLE IF NOT EXISTS messages (
        date REAL, site_id TEXT, conversation TEXT, duree REAL, reussi INTEGER)""")
    return base


def enregistrer(site_id, session_id, duree, reussi):
    """Une panne des statistiques ne doit jamais bloquer le chatbot."""
    try:
        conversation = hashlib.sha256(session_id.encode()).hexdigest()[:16] if session_id else None
        with closing(_base()) as base, base:
            base.execute("INSERT INTO messages VALUES (?, ?, ?, ?, ?)",
                         (time.time(), site_id, conversation, duree, int(reussi)))
    except Exception as e:
        print("Erreur statistiques :", e)


def resumer():
    """Totaux par site : conversations, messages, temps moyen des réussites, échecs."""
    with closing(_base()) as base:
        lignes = base.execute("""
            SELECT site_id, COUNT(DISTINCT conversation), COUNT(*),
                   AVG(CASE WHEN reussi = 1 THEN duree END), SUM(reussi = 0)
            FROM messages GROUP BY site_id""").fetchall()
    return {site_id: {"conversations": c, "messages": m, "temps_moyen": t, "echecs": e}
            for site_id, c, m, t, e in lignes}


def effacer(site_id):
    with closing(_base()) as base, base:
        base.execute("DELETE FROM messages WHERE site_id = ?", (site_id,))
