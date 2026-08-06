"""
config.py — Configuration centralisée AfriAI Solutions.
LLM : Mistral Large via API officielle Mistral AI.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ── Clé API ───────────────────────────────────────
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY")
if not MISTRAL_API_KEY:
    raise EnvironmentError(
        "MISTRAL_API_KEY manquante.\n"
        "1. Créez un compte sur console.mistral.ai\n"
        "2. Générez une clé API\n"
        "3. Ajoutez dans .env : MISTRAL_API_KEY=..."
    )

# ── Modèle LLM ────────────────────────────────────
MODEL_NAME  = os.getenv("MODEL_NAME", "mistral-large-latest")
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.1"))

# ── Chemins ───────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Le logo peut être :
#   - à la racine du projet (logo_afriai.jpg / .png)
#   - ou dans assets/ (legacy)
def get_logo_path() -> str | None:
    candidates = [
        os.path.join(BASE_DIR, "logo_afriai.png"),
        os.path.join(BASE_DIR, "logo_afriai.jpg"),
        os.path.join(BASE_DIR, "logo_afriai.jpeg"),
        os.path.join(BASE_DIR, "assets", "logo_afriai.png"),
        os.path.join(BASE_DIR, "assets", "logo_afriai.jpg"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None

# ── Charte graphique AfriAI ───────────────────────
# Bleu primaire AfriAI : #372CB8
# Bleu accent (dégradé "Solutions" du logo) : #5A4FD4
BRAND = {
    # Hex (pour les fonds Word)
    "blue_hex":        "372CB8",   # Bleu primaire — fond des en-têtes de tableaux
    "blue_light_hex":  "EBEDFC",   # Bleu très clair — fond des étiquettes
    "zebra_hex":       "F5F6FC",   # Gris-bleu très clair — lignes alternées tableaux
    "border_hex":      "D5D8E8",   # Bordures fines — style consulting

    # RGB (pour python-docx via RGBColor)
    "blue_rgb":        (55, 44, 184),     # #372CB8
    "blue_dark_rgb":   (28, 22, 100),     # Pour les titres de section
    "accent_rgb":      (90, 79, 212),     # #5A4FD4 — accent secondaire
    "white":           (255, 255, 255),
    "dark":            (30, 30, 40),      # Texte principal
    "gray":            (110, 115, 130),   # Texte secondaire / footer
    "border":          (213, 216, 232),   # #D5D8E8 en RGB
}

# ── Police ────────────────────────────────────────
FONT_FAMILY = "Calibri"  # Universellement disponible Windows/Mac/LibreOffice
