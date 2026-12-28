import json
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.profil import generer_profil
from app.rag import construire_index
from app.scraper import crawl

site_id = sys.argv[1]
config = json.loads(Path("config/sites.json").read_text(encoding="utf-8-sig"))
site = next((s for s in config["sites"] if s["site_id"] == site_id), None)
if site is None:
    sys.exit(f"Site inconnu : {site_id}")

pages = crawl(site["url"])
total = construire_index(site_id, pages)
print(f"{site['name']} : {len(pages)} pages, {total} passages indexés")
try:
    print("Questions suggérées :", generer_profil(site_id))
except Exception as e:  # l'index reste utilisable sans les questions
    print("Questions non générées :", e)
