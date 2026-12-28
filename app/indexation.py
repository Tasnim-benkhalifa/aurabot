"""Indexation d'un site : utilisée par le tableau de bord et par scripts/ingest.py."""
import threading
from concurrent.futures import ThreadPoolExecutor

from app import registre
from app.profil import generer_profil
from app.rag import construire_index
from app.scraper import crawl

_file = ThreadPoolExecutor(max_workers=1)  # une indexation à la fois (quota Gemini)
_occupes = set()
_verrou = threading.Lock()


def occupe(site_id):
    return site_id in _occupes


def indexer(site_id):
    """Lance l'indexation et enregistre le résultat. Renvoie l'état final."""
    try:
        site = registre.trouver(site_id)
        def progres(etape, fait=None, total=None):
            registre.noter_etat(site_id, "en_cours", etape=etape, fait=fait, total=total)

        progres("exploration")
        pages = crawl(site["url"])
        total = construire_index(site_id, pages, progres)  # en cas d'échec, l'ancien index reste
        progres("questions")
        (registre.DATA / site_id / "profile.json").unlink(missing_ok=True)
        try:
            generer_profil(site_id)
        except Exception as e:  # l'index reste utilisable sans les questions
            print("Questions non générées :", e)
        registre.noter_etat(site_id, "termine", pages=len(pages), passages=total,
                            date=registre.maintenant(), etape="fin", fait=None, total=None)
    except Exception as e:
        print("Erreur indexation :", site_id, e)
        message = str(e) if isinstance(e, ValueError) else "Voir les journaux du serveur"
        registre.noter_etat(site_id, "echec", erreur=message)
    finally:
        _occupes.discard(site_id)
    return registre.lire_etat(site_id)


def planifier(site_id):
    """Met le site en file d'attente. Renvoie False s'il y est déjà."""
    with _verrou:
        if site_id in _occupes:
            return False
        _occupes.add(site_id)
    registre.noter_etat(site_id, "en_attente", etape=None, fait=None, total=None)
    _file.submit(indexer, site_id)
    return True


def reprendre_apres_redemarrage():
    for site in registre.lister():
        if registre.lire_etat(site["site_id"])["etat"] == "en_cours":
            registre.noter_etat(site["site_id"], "echec",
                                erreur="Interrompue par un redémarrage du serveur")
