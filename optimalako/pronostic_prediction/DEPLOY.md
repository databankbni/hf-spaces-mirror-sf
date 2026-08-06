# Déploiement — Pronostics (gratuit, modèle SAE)

Architecture : **un seul service** sur **Hugging Face Spaces** (Express + front
statique + cron interne, même URL) et **base Postgres sur Neon**.

```
  Navigateur ─────► Hugging Face Space (Docker, port 7860)
                      ├─ Express : /api/board, /api/health
                      ├─ front statique (public/index.html)
                      └─ cron interne 15 min : sync → predict → lock → verify
                              │                        │
                              │                        └──► Gemini Flash (analyses + synthèse)
                              └────► Neon (Postgres) : teams, matches, scorers, predictions
```

## 1. Base de données — Neon

1. https://neon.tech → **New Project** → région **Europe (Frankfurt)**.
2. Copier la **connection string** (bouton *Connect*), au format :
   ```
   postgresql://USER:PASSWORD@ep-xxxx.eu-central-1.aws.neon.tech/neondb?sslmode=require
   ```
   (garder `postgresql://` tel quel — on utilise node-postgres, pas psycopg)

### Reprendre l'historique local (verdicts déjà jugés)

```bash
export DATABASE_URL="postgresql://...neon.tech/neondb?sslmode=require"
node scripts/migrate-sqlite.js        # copie les prédictions depuis data/pronostics.db
```

## 2. Application — Hugging Face Space

1. https://huggingface.co/new-space → SDK **Docker** (template *Blank*), Public.
2. Dans **Settings → Variables and secrets** du Space, ajouter en **Secrets** :
   - `DATABASE_URL` — la connection string Neon
   - `FOOTBALL_DATA_TOKEN` — token football-data.org
   - `GEMINI_API_KEY` — clé Gemini
3. Pousser le dossier `pipeline/` dans le repo du Space :
   ```bash
   git clone https://huggingface.co/spaces/TON_COMPTE/pronostics
   cp -r pipeline/* pronostics/ && cd pronostics
   git add -A && git commit -m "Pronostics v1" && git push
   ```
4. Le Space build l'image et démarre : le front est sur
   `https://TON_COMPTE-pronostics.hf.space`, le cron interne tourne tout seul.

## 3. Maintien en éveil

Un Space gratuit s'endort après ~48 h sans visite HTTP (le cron interne s'arrête
avec lui). Parade gratuite : https://uptimerobot.com (ou cron-job.org) → monitor
HTTP sur `https://TON_COMPTE-pronostics.hf.space/api/health` toutes les 30 min.

## Développement local

```bash
docker start pronostics-pg-test        # Postgres local (docker, port 5433)
DISABLE_CRON=1 npm start               # serveur sans cron sur :7860
node src/cli.js auto                   # un passage complet à la main
```
