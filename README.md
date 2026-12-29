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

## Tableau de bord
Adresse : `/admin`, mot de passe défini par la variable `ADMIN_TOKEN` (12 caractères minimum).
Créer, modifier, supprimer, activer ou désactiver un chatbot, suivre et relancer l'indexation.

**Statistiques :** conversations, messages, temps moyen côté serveur et échecs, mesurés à partir
des requêtes réelles. Les textes ne sont pas enregistrés.

## Base de données
`DATABASE_URL` définie : PostgreSQL (chatbots, index, questions, statistiques conservés).
Absente : SQLite dans `data/aurabot.db`. Au premier démarrage, `config/sites.json` et `data/`
sont importés une seule fois. Ensuite la base fait foi : réindexez depuis `/admin`.

## Ajouter un site en ligne de commande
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
Score : X/17 sur les deux sites de démonstration, mesuré avec `python scripts/evaluate.py` contre l'API en ligne.
Les tests vérifient la présence d'un mot attendu dans la réponse. Les tests automatiques
du tableau de bord se lancent avec `python -m pytest tests`.