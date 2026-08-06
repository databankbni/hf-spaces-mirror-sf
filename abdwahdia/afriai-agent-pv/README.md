---
title: PV Writer — AfriAI Solutions
emoji: 📝
colorFrom: indigo
colorTo: blue
sdk: gradio
sdk_version: 6.13.0
python_version: '3.11'
app_file: app.py
pinned: false
---

# PV Writer — AfriAI Solutions

Agent IA qui transforme un transcript de réunion brut (Read.ai, Teams, Zoom,
Google Meet, notes manuscrites, WhatsApp…) en Procès-Verbal professionnel
exporté en Word (.docx), conforme à la charte AfriAI (#372CB8).

## Architecture

| Étape | Composant | Rôle |
|-------|-----------|------|
| 1 | `agents.py` / `tasks.py` | Pipeline CrewAI séquentiel 2 agents (Analyste-Extracteur → Rédacteur-Contrôleur) sur Mistral Large |
| 2 | `schemas.py` | Schéma Pydantic `PV` = source unique de vérité du format ; parsing tolérant de la sortie LLM |
| 3 | `exporter.py` | Génération Word native (python-docx) : en-tête/pied de page, tableaux stylés, logo |
| 4 | `app.py` | Interface Gradio (saisie transcript → aperçu Markdown → téléchargement .docx) |

## Installation

```bash
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

Créer un fichier `.env` à la racine :

```
MISTRAL_API_KEY=votre_clé          # console.mistral.ai
MODEL_NAME=mistral-large-latest    # optionnel
TEMPERATURE=0.1                    # optionnel
```

Optionnel : placer `logo_afriai.png|jpg` à la racine ou dans `assets/`
pour qu'il apparaisse dans le document Word.

## Lancement

```bash
python app.py
```

Puis ouvrir http://127.0.0.1:7860 — un bouton « Charger un exemple »
permet de tester sans transcript réel.

## Déploiement Hugging Face Spaces

Le Space lit la clé API depuis les variables d'environnement :
dans les **Settings** du Space, ajouter le secret `MISTRAL_API_KEY`
(et optionnellement `MODEL_NAME`, `TEMPERATURE`).
