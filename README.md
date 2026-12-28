# AuraBot
Chatbot RAG générique, intégrable à un site statique avec une seule balise.

## Démo
- API : https://tasnim-aurabot-api.onrender.com
- École : https://tasnim-demo-school.onrender.com
- Hôtel : https://tasnim-demo-hotel.onrender.com

## Architecture
Indexation : site → crawler → découpage → Gemini Embedding → index FAISS par site
Question : widget → FastAPI → recherche FAISS → Gemini → réponse + sources

## Installation
pip install -r requirements.txt
Créer `.env` avec GEMINI_API_KEY.

## Ajouter un site
1. L'ajouter dans `config/sites.json`.
2. `python scripts/ingest.py site_003`
3. Commit et push (redéploiement).
4. Ajouter au site :
`<script src="https://tasnim-aurabot-api.onrender.com/widget.js" data-site-id="site_003" defer></script>`

## Sécurité
Clé côté serveur, origines autorisées, limite de 10 requêtes/minute, affichage avec textContent.

## Limites
- Pages rendues en JavaScript non prises en charge.
- Réindexation manuelle.
- Crawler réservé aux URL de confiance (pas de filtrage des IP privées).
- Limite par IP en mémoire, contournable.
- Premier appel lent sur l'offre gratuite.

## Évaluation
Score : à compléter après `python scripts/evaluate.py`