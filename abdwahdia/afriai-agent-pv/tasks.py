"""
tasks.py — Tâches du pipeline CrewAI (architecture 2 agents).

Pipeline :
  1. Extraction → note d'analyse factuelle
  2. Rédaction-Contrôle → JSON validé conforme au schéma PV AfriAI
"""
from crewai import Task
from schemas import JSON_SCHEMA_SPEC


def create_extraction_task(transcript: str, extractor) -> Task:
    return Task(
        description=f"""\
Analyse le transcript de réunion ci-dessous et produis une note factuelle
structurée. N'invente RIEN. Si une information manque, écris « Non précisé ».

CORRECTION ORTHOGRAPHIQUE OBLIGATOIRE :
Le transcript provient d'une retranscription automatique (Read.ai) et
contient des erreurs d'orthographe, d'accents, d'accords et des mots
retranscrits phonétiquement. Dans ta note :
- corrige toutes les fautes d'orthographe et de grammaire ;
- rétablis les accents français manquants ou erronés ;
- rétablis la graphie correcte des noms propres et des termes projet
  (ex. « Édu Connect » / « Educonect » → « EduConnect ») ;
- remplace un mot manifestement mal retranscrit par le terme voulu
  lorsque le contexte le rend évident ; sinon, garde-le tel quel.
Cette correction porte uniquement sur la FORME : ne reformule pas,
ne résume pas, ne change jamais le sens factuel de ce qui a été dit.

TRANSCRIPT BRUT :
\"\"\"
{transcript}
\"\"\"

Ta note doit couvrir, dans cet ordre, les 11 points suivants :

1. Numéro de réunion (chiffre)
2. Date et heure (format JJ/MM/AAAA - HHhMM)
3. Ordre du jour : la liste des points effectivement abordés, dans l'ordre
4. Participants présents : nom complet + rôle si mentionné
5. Participants absents : nom complet + rôle si mentionné
6. Responsable de la rédaction du PV
7. Bilan des activités : pour chaque activité discutée, indique
   - intitulé court de l'activité
   - responsable nominatif
   - statut explicite : « Réalisé », « En cours » ou « Non réalisé »
   - commentaires factuels rapportés en réunion
8. Difficultés rencontrées : pour chacune
   - problème exact
   - impact rapporté
   - solution proposée et son responsable
9. Activités prévues pour la période à venir : pour chacune
   - intitulé
   - responsable
   - deadline
   - remarques
10. Décisions prises : pour chacune
    - libellé de la décision
    - responsable
    - date de mise en œuvre
11. Prochaine réunion : date, heure, lien (URL Google Meet)

Présente le résultat en sections numérotées claires.
""",
        expected_output=(
            "Note d'analyse factuelle en 11 sections numérotées, sans invention, "
            "couvrant exhaustivement les éléments du transcript, rédigée dans "
            "un français sans faute (erreurs de retranscription Read.ai "
            "corrigées). Pour chaque section, présente les données sous forme "
            "de liste lisible. Les informations absentes sont marquées "
            "« Non précisé »."
        ),
        agent=extractor,
    )


def create_writing_task(writer, extraction_task: Task) -> Task:
    return Task(
        description=f"""\
À partir de la note d'analyse fournie en contexte, produis le PV final
au format JSON STRICT conforme au schéma officiel AfriAI Solutions.

═══════════════════════════════════════════════════════════════════════
SCHÉMA JSON OBLIGATOIRE (chaque clé doit être présente)
═══════════════════════════════════════════════════════════════════════
{JSON_SCHEMA_SPEC}

═══════════════════════════════════════════════════════════════════════
RÈGLES DE PRODUCTION (respect absolu)
═══════════════════════════════════════════════════════════════════════
1. Sortie = UN SEUL objet JSON, rien d'autre.
   ❌ Pas de bloc ```json ... ```
   ❌ Pas de commentaire avant
   ❌ Pas d'explication après
   ✅ Le premier caractère est `{{`, le dernier est `}}`.

2. Toute valeur scalaire vide doit être remplacée par « — » (tiret cadratin).
   ❌ "responsable": ""
   ❌ "responsable": "Non précisé"  ← uniquement dans la note d'analyse, PAS ici
   ✅ "responsable": "—"

3. Listes vides interdites : si aucune difficulté/décision/etc. n'est
   mentionnée, retourne UN objet avec tous les champs à « — ».
   Exemple :
     "difficultes": [
       {{ "probleme": "—", "impact": "—", "solution": "—" }}
     ]

4. Statuts normalisés UNIQUEMENT en :
   « Réalisé »  |  « En cours »  |  « Non réalisé »
   Toute autre formulation doit être convertie au plus proche.

5. Noms de participants : nettoie tout artefact Markdown.
   ❌ "**Abdoul Wahab DIALLO**"
   ✅ "Abdoul Wahab DIALLO (CEO)"

6. Dates : format JJ/MM/AAAA dans la mesure du possible.

7. Ordre du jour : tableau de chaînes courtes, une par point.

8. Orthographe irréprochable : le transcript d'origine (Read.ai) contient
   des fautes de retranscription. Aucune ne doit subsister dans le PV.
   - Corrige orthographe, accords, conjugaisons et accents français.
   - Rétablis la graphie officielle des noms propres et termes projet.
     ❌ "Educonect", "Édu Connect"
     ✅ "EduConnect"
   - Ne modifie JAMAIS le sens factuel : seule la forme est corrigée.

═══════════════════════════════════════════════════════════════════════
AUTO-CONTRÔLE AVANT DE RENDRE
═══════════════════════════════════════════════════════════════════════
Avant de produire ta sortie finale, vérifie mentalement :
□ Le JSON est syntaxiquement valide (parsable par json.loads)
□ Les 11 clés du schéma racine sont toutes présentes
□ Aucune valeur scalaire vide (toutes « — » au minimum)
□ Aucune liste vide
□ Aucun caractère hors JSON (pas de ```, pas de texte parasite)
□ Aucune faute d'orthographe, d'accent ou d'accord dans les valeurs
  (relis chaque champ texte comme un correcteur professionnel)

Si l'un de ces points n'est pas respecté : corrige avant de rendre.
""",
        expected_output=(
            "Un objet JSON unique, syntaxiquement valide, conforme au schéma PV "
            "AfriAI, sans texte avant ni après, sans bloc Markdown. Premier "
            "caractère `{`, dernier caractère `}`. Toutes les clés du schéma "
            "présentes, aucune valeur scalaire vide, aucune liste vide, et "
            "toutes les valeurs textuelles dans un français sans faute "
            "d'orthographe (erreurs de retranscription Read.ai corrigées)."
        ),
        agent=writer,
        context=[extraction_task],
    )
