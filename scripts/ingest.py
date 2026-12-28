import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from app import indexation, registre

site_id = sys.argv[1]
site = registre.trouver(site_id)
if site is None:
    sys.exit(f"Site inconnu : {site_id}")

etat = indexation.indexer(site_id)
if etat["etat"] != "termine":
    sys.exit(f"Échec : {etat.get('erreur')}")
print(f"{site['name']} : {etat['pages']} pages, {etat['passages']} passages indexés")
