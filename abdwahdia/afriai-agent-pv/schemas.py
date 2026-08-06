"""
schemas.py — Schéma de données Pydantic du PV.

C'est la source unique de vérité du format PV AfriAI.
Le LLM produit du JSON conforme à ce schéma → plus aucun parsing par regex.
"""
from typing import List
from pydantic import BaseModel, Field


class BilanItem(BaseModel):
    activite:      str = Field(default="—", description="Intitulé de l'activité")
    responsable:   str = Field(default="—")
    statut:        str = Field(default="—", description="Réalisé / En cours / Non réalisé")
    commentaires:  str = Field(default="—")


class DifficulteItem(BaseModel):
    probleme: str = Field(default="—")
    impact:   str = Field(default="—")
    solution: str = Field(default="—")


class ActivitePrevue(BaseModel):
    activite:    str = Field(default="—")
    responsable: str = Field(default="—")
    deadline:    str = Field(default="—")
    remarques:   str = Field(default="—")


class DecisionItem(BaseModel):
    decision:    str = Field(default="—")
    responsable: str = Field(default="—")
    date_mise_en_oeuvre: str = Field(default="—")


class ProchaineReunion(BaseModel):
    date:  str = Field(default="—")
    heure: str = Field(default="—")
    lien:  str = Field(default="—")


class PV(BaseModel):
    """Modèle complet du Procès-Verbal AfriAI."""
    numero_reunion:   str = Field(default="—")
    date_heure:       str = Field(default="—")
    ordre_du_jour:    List[str] = Field(default_factory=list)
    participants_presents: List[str] = Field(default_factory=list)
    participants_absents:  List[str] = Field(default_factory=list)
    responsable_pv:   str = Field(default="—")

    bilan:        List[BilanItem]      = Field(default_factory=list)
    difficultes:  List[DifficulteItem] = Field(default_factory=list)
    activites_prevues: List[ActivitePrevue] = Field(default_factory=list)
    decisions:    List[DecisionItem]   = Field(default_factory=list)
    prochaine_reunion: ProchaineReunion = Field(default_factory=ProchaineReunion)

    def normalize(self) -> "PV":
        """Garantit qu'aucune cellule n'est vide : '' → '—'."""
        def fix(v: str) -> str:
            v = (v or "").strip()
            return v if v else "—"

        self.numero_reunion = fix(self.numero_reunion)
        self.date_heure     = fix(self.date_heure)
        self.responsable_pv = fix(self.responsable_pv)

        self.ordre_du_jour = [s.strip() for s in self.ordre_du_jour if s.strip()]
        self.participants_presents = [s.strip() for s in self.participants_presents if s.strip()]
        self.participants_absents  = [s.strip() for s in self.participants_absents  if s.strip()]

        for b in self.bilan:
            b.activite, b.responsable, b.statut, b.commentaires = (
                fix(b.activite), fix(b.responsable), fix(b.statut), fix(b.commentaires)
            )
        for d in self.difficultes:
            d.probleme, d.impact, d.solution = fix(d.probleme), fix(d.impact), fix(d.solution)
        for a in self.activites_prevues:
            a.activite, a.responsable, a.deadline, a.remarques = (
                fix(a.activite), fix(a.responsable), fix(a.deadline), fix(a.remarques)
            )
        for de in self.decisions:
            de.decision, de.responsable, de.date_mise_en_oeuvre = (
                fix(de.decision), fix(de.responsable), fix(de.date_mise_en_oeuvre)
            )
        self.prochaine_reunion.date  = fix(self.prochaine_reunion.date)
        self.prochaine_reunion.heure = fix(self.prochaine_reunion.heure)
        self.prochaine_reunion.lien  = fix(self.prochaine_reunion.lien)
        return self


# ══════════════════════════════════════════════════════════════════
# Schéma JSON exposé aux agents (sert de spec dans les prompts)
# ══════════════════════════════════════════════════════════════════
JSON_SCHEMA_SPEC = """{
  "numero_reunion": "string",
  "date_heure": "string (ex: 31/01/2026 - 17H30)",
  "ordre_du_jour": ["string", "string", ...],
  "participants_presents": ["Nom Prénom (Rôle)", ...],
  "participants_absents":  ["Nom Prénom (Rôle)", ...],
  "responsable_pv": "string",

  "bilan": [
    {
      "activite":     "string — intitulé court de l'activité",
      "responsable":  "string",
      "statut":       "Réalisé | En cours | Non réalisé",
      "commentaires": "string"
    }
  ],

  "difficultes": [
    { "probleme": "string", "impact": "string", "solution": "string" }
  ],

  "activites_prevues": [
    {
      "activite":    "string",
      "responsable": "string",
      "deadline":    "string (date)",
      "remarques":   "string"
    }
  ],

  "decisions": [
    {
      "decision":            "string",
      "responsable":         "string",
      "date_mise_en_oeuvre": "string"
    }
  ],

  "prochaine_reunion": {
    "date":  "string",
    "heure": "string",
    "lien":  "string (URL Google Meet)"
  }
}"""


def parse_json_to_pv(raw: str) -> PV:
    """
    Parse la réponse brute du LLM en objet PV validé.
    Tolère les variantes : ```json ... ```, texte parasite avant/après.
    """
    import json
    import re

    if not raw:
        return PV().normalize()

    s = raw.strip()
    # Retire les fences ```json ... ```
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*```\s*$", "", s)

    # Extrait le premier objet JSON {...} équilibré
    start = s.find("{")
    if start == -1:
        return PV().normalize()
    depth = 0
    end = -1
    in_str = False
    esc = False
    for i, ch in enumerate(s[start:], start):
        if esc:
            esc = False
            continue
        if ch == "\\":
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end == -1:
        return PV().normalize()

    payload = s[start:end]
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return PV().normalize()

    try:
        pv = PV.model_validate(data)
    except Exception:
        # Tolérant : on garde chaque champ qui valide individuellement,
        # on ignore les champs mal typés (jamais de setattr brut, qui
        # laisserait des dicts/chaînes non validés et ferait planter
        # normalize()).
        clean: dict = {}
        for k, v in data.items():
            if k not in PV.model_fields:
                continue
            try:
                PV.model_validate({k: v})
                clean[k] = v
            except Exception:
                continue
        try:
            pv = PV.model_validate(clean)
        except Exception:
            pv = PV()
    return pv.normalize()
