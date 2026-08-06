"""
app.py — Interface Gradio AfriAI Solutions (Word uniquement).
LLM : Mistral Large · CrewAI séquentiel 2 agents · Charte AfriAI #372CB8.
"""
import threading
import time

import gradio as gr

from crew     import generate_pv
from exporter import export_word
from schemas  import PV

# ── Exemple de transcript ─────────────────────────
EXAMPLE = """\
Réunion n°25 du 31 janvier 2026, 17h30, Google Meet.
Présents : Abdoul Wahab DIALLO (CEO), Oumar KRA (Lead Dev), Fatou NDIAYE (Chef projet IA), Yaya TOURÉ (Commercial).
Absents : Tony SARRE, Yacin Elmi.
Responsable PV : Oumar KRA.

Ordre du jour : (1) Bilan formation ML (2) Projet EduConnect (3) Recrutement stagiaires (4) Prochaine réunion

Point 1 – Formation ML :
Abdoul Wahab : On est passé à 8 inscrits cette semaine, c'est bien.
Oumar : La plateforme tient la charge. Statut : En cours.
Décision : Lancer la communication pour la 2ème cohorte avant le 10 février. Responsable : Yaya.

Point 2 – Projet EduConnect :
Fatou : Le module recommandation est à 70%. Il reste l'API de scoring.
Abdoul Wahab : On a un rendez-vous client jeudi. Faut être prêt.
Décision : Fatou prépare une démo pour jeudi 5 février. Deadline : 4 février.
Difficulté : Manque d'accès aux données réelles du client. Impact : retard potentiel de 1 semaine.
Solution proposée : Relancer le client par email cette semaine. Responsable : Abdoul Wahab.

Point 3 – Recrutement :
Oumar : On a reçu 4 candidatures de stagiaires. Entretiens à planifier.
Décision : Oumar organise les entretiens la semaine du 9 février.

Point 4 – Prochaine réunion :
Date : 7 février 2026, 17h30. Lien Meet : meet.google.com/afriai-weekly
"""

# ── CSS charte AfriAI ─────────────────────────────
CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

.gradio-container {
    max-width: 1280px !important;
    margin: auto !important;
    font-family: 'Inter', 'Segoe UI', sans-serif !important;
    background: #0D0E1A !important;
}

.hero-block {
    background: linear-gradient(135deg, #0D0E1A 0%, #151628 40%, #1A1B35 100%);
    border-bottom: 2px solid #372CB8;
    padding: 32px 24px 20px;
    text-align: center;
    margin-bottom: 28px;
    border-radius: 0 0 12px 12px;
}
.hero-logo-text {
    font-size: 13px; font-weight: 700; color: #7B78C8;
    letter-spacing: 3px; text-transform: uppercase; margin-bottom: 10px;
}
.hero-title {
    font-size: 28px; font-weight: 700; color: #FFFFFF;
    letter-spacing: -0.5px; margin: 0 0 8px; line-height: 1.2;
}
.hero-title span { color: #6C63FF; }
.hero-sub { font-size: 14px; color: #7B78C8; margin: 0 0 14px; }
.badges { display: flex; gap: 8px; justify-content: center; flex-wrap: wrap; }
.badge {
    display: inline-flex; align-items: center; gap: 5px;
    font-size: 11px; font-weight: 600; padding: 4px 12px;
    border-radius: 20px; letter-spacing: 0.4px;
}
.badge-blue  { background: #372CB8; color: #fff; }
.badge-green { background: #0F4C2A; color: #4ADE80; border: 1px solid #166534; }
.badge-gray  { background: #1E1F35; color: #9CA3AF; border: 1px solid #374151; }

.panel-label {
    font-size: 11px; font-weight: 700; color: #6C63FF;
    text-transform: uppercase; letter-spacing: 1.2px;
    margin-bottom: 8px; display: flex; align-items: center; gap: 6px;
}

.btn-generate {
    background: linear-gradient(135deg, #372CB8 0%, #5A4FD4 100%) !important;
    border: none !important; color: #fff !important;
    font-weight: 700 !important; font-size: 15px !important;
    border-radius: 10px !important;
    transition: all 0.2s ease !important;
    box-shadow: 0 2px 12px rgba(55,44,184,0.3) !important;
}
.btn-generate:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 6px 24px rgba(55,44,184,0.5) !important;
}

.btn-export {
    background: #13142A !important;
    border: 1px solid #372CB8 !important;
    color: #A09BE8 !important; font-weight: 600 !important;
    border-radius: 8px !important; transition: all 0.15s !important;
}
.btn-export:hover {
    background: #372CB8 !important; color: #fff !important;
    transform: translateY(-1px) !important;
}
.btn-export:disabled {
    opacity: 0.35 !important; cursor: not-allowed !important; transform: none !important;
}

.section-divider { border: none; border-top: 1px solid #1E1F35; margin: 20px 0 14px; }

.pipeline-steps {
    display: flex; gap: 0; margin: 14px 0 0;
    border-radius: 8px; overflow: hidden; border: 1px solid #1E2040;
}
.step {
    flex: 1; padding: 10px 8px; text-align: center;
    background: #13142A; border-right: 1px solid #1E2040; font-size: 11px;
}
.step:last-child { border-right: none; }
.step-icon { font-size: 16px; display: block; margin-bottom: 4px; }
.step-label { color: #7B78C8; font-weight: 500; }

footer { display: none !important; }
"""


# ══════════════════════════════════════════════════════════════════
# BACKEND
# ══════════════════════════════════════════════════════════════════
def _pv_to_preview_markdown(pv: PV) -> str:
    """Rendu Markdown lisible du PV (pour l'aperçu Gradio)."""
    if pv is None:
        return "*(PV vide)*"

    md = []
    md.append(f"### Procès-Verbal — Réunion n° {pv.numero_reunion}\n")
    md.append(f"- **Date et heure :** {pv.date_heure}")
    if pv.ordre_du_jour:
        md.append(f"- **Ordre du jour :** {' · '.join(pv.ordre_du_jour)}")
    if pv.participants_presents:
        md.append(f"- **Présents :** {', '.join(pv.participants_presents)}")
    if pv.participants_absents:
        md.append(f"- **Absents :** {', '.join(pv.participants_absents)}")
    md.append(f"- **Responsable du PV :** {pv.responsable_pv}\n")

    md.append("#### Bilan des activités")
    md.append("| N° | Activité | Responsable | Statut | Commentaires |")
    md.append("|---|---|---|---|---|")
    for i, b in enumerate(pv.bilan, 1):
        md.append(f"| {i} | {b.activite} | {b.responsable} | {b.statut} | {b.commentaires} |")

    md.append("\n#### Difficultés rencontrées")
    md.append("| Problème | Impact | Solution |")
    md.append("|---|---|---|")
    for d in pv.difficultes:
        md.append(f"| {d.probleme} | {d.impact} | {d.solution} |")

    md.append("\n#### Activités prévues")
    md.append("| N° | Activité | Responsable | Deadline | Remarques |")
    md.append("|---|---|---|---|---|")
    for i, a in enumerate(pv.activites_prevues, 1):
        md.append(f"| {i} | {a.activite} | {a.responsable} | {a.deadline} | {a.remarques} |")

    md.append("\n#### Décisions prises")
    md.append("| Décision | Responsable | Date de mise en œuvre |")
    md.append("|---|---|---|")
    for de in pv.decisions:
        md.append(f"| {de.decision} | {de.responsable} | {de.date_mise_en_oeuvre} |")

    md.append("\n#### Prochaine réunion")
    md.append("| Date | Heure | Lien Google Meet |")
    md.append("|---|---|---|")
    pr = pv.prochaine_reunion
    md.append(f"| {pr.date} | {pr.heure} | {pr.lien} |")
    return "\n".join(md)


def run_pipeline(transcript: str, progress=gr.Progress(track_tqdm=True)):
    """Exécute la chaîne CrewAI avec retours de progression simulés."""
    if not transcript or not transcript.strip():
        return "⚠️ Veuillez coller le transcript de la réunion.", None, False

    steps = [
        (0.10, "🔍 Analyste — lecture du transcript..."),
        (0.30, "🔍 Analyste — extraction des faits..."),
        (0.50, "✍️  Rédacteur — structuration JSON..."),
        (0.75, "✍️  Rédacteur — auto-contrôle qualité..."),
        (0.92, "✅ Validation finale du schéma..."),
    ]
    holder = {"pv": None, "err": None}

    def call_crew():
        try:
            holder["pv"] = generate_pv(transcript)
        except Exception as exc:  # noqa: BLE001
            holder["err"] = str(exc)

    t = threading.Thread(target=call_crew)
    t.start()

    idx = 0
    while t.is_alive():
        if idx < len(steps):
            pct, msg = steps[idx]
            progress(pct, desc=msg)
            idx += 1
        time.sleep(4)
    t.join()

    if holder["err"]:
        return (
            f"❌ Erreur : {holder['err']}\n\nVérifiez votre clé API Mistral dans .env",
            None, False,
        )

    pv = holder["pv"]
    progress(1.0, desc="✅ PV généré avec succès !")
    return _pv_to_preview_markdown(pv), pv, True


def on_word(pv: PV):
    """Callback bouton « Télécharger Word »."""
    if pv is None:
        return gr.update(visible=False)
    path = export_word(pv)
    return gr.update(value=path, visible=True) if path else gr.update(visible=False)


# ══════════════════════════════════════════════════════════════════
# INTERFACE GRADIO
# ══════════════════════════════════════════════════════════════════
with gr.Blocks(title="AfriAI — Agent PV") as demo:

    pv_state = gr.State(value=None)

    # ── Hero ──────────────────────────────────────
    gr.HTML("""
    <div class="hero-block">
        <div class="hero-logo-text">✦ AfriAI Solutions</div>
        <div class="hero-title">Agent IA — <span>Procès-Verbal</span> de Réunion</div>
        <div class="hero-sub">
            Transformez vos notes brutes en PV professionnel · Export Word
        </div>
        <div class="badges">
            <span class="badge badge-blue">🤖 Mistral Large</span>
            <span class="badge badge-green">⚡ CrewAI Multi-Agent</span>
            <span class="badge badge-gray">📄 Export Word</span>
        </div>
        <div class="pipeline-steps">
            <div class="step"><span class="step-icon">🔍</span><span class="step-label">Analyse</span></div>
            <div class="step"><span class="step-icon">✍️</span><span class="step-label">Rédaction</span></div>
            <div class="step"><span class="step-icon">✅</span><span class="step-label">Contrôle</span></div>
            <div class="step"><span class="step-icon">💾</span><span class="step-label">Export</span></div>
        </div>
    </div>
    """)

    # ── Contenu ───────────────────────────────────
    with gr.Row(equal_height=False):

        # Colonne gauche — saisie
        with gr.Column(scale=5):
            gr.HTML('<div class="panel-label">📝 Transcript / Notes brutes</div>')
            transcript_input = gr.Textbox(
                label="",
                placeholder=(
                    "Collez ici :\n"
                    "— Transcript Read.ai / Teams / Zoom / Google Meet\n"
                    "— Notes manuscrites de réunion\n"
                    "— Résumé informel WhatsApp\n\n"
                    "L'agent extrait automatiquement participants,\n"
                    "activités, décisions et prochaine réunion."
                ),
                lines=22,
                max_lines=60,
                show_label=False,
            )
            with gr.Row():
                submit_btn = gr.Button(
                    "🚀  Générer le PV",
                    variant="primary",
                    size="lg",
                    elem_classes="btn-generate",
                )
                clear_btn = gr.Button("🗑️", size="lg", scale=0)
            example_btn = gr.Button(
                "💡  Charger un exemple de réunion AfriAI",
                variant="secondary",
                size="sm",
            )

        # Colonne droite — résultat
        with gr.Column(scale=5):
            gr.HTML('<div class="panel-label">📄 Procès-Verbal Généré</div>')
            pv_output = gr.Markdown(
                value=(
                    "*En attente de génération...*\n\n"
                    "> Collez votre transcript à gauche puis cliquez sur **Générer le PV**."
                ),
                show_label=False,
            )

            gr.HTML('<hr class="section-divider"><div class="panel-label">💾 Télécharger</div>')
            word_btn = gr.Button(
                "📝  Télécharger le PV (Word .docx)",
                variant="secondary",
                size="lg",
                interactive=False,
                elem_classes="btn-export",
            )
            word_file = gr.File(label="📥 Fichier Word prêt", visible=False)

    # ── Accordéon ─────────────────────────────────
    with gr.Accordion("ℹ️  Architecture & guide d'utilisation", open=False):
        gr.Markdown("""
**Pipeline multi-agents (CrewAI séquentiel — 2 agents) :**

| Agent | Rôle | Modèle |
|-------|------|--------|
| 🔍 Analyste-Extracteur | Extrait faits, participants, décisions | Mistral Large |
| ✍️ Rédacteur-Contrôleur | Génère le JSON conforme + auto-validation | Mistral Large |

Le pipeline produit du JSON structuré (validé par Pydantic) puis le rend
en `.docx` via un gabarit Word natif respectant la charte AfriAI.

**Infrastructure :** API Mistral AI · Fenêtre de contexte 128k tokens

**Fonctionne avec :** Notes manuscrites · Transcripts Teams/Zoom/Meet/Read.ai · Résumés WhatsApp · Tout texte en français

**Conseil :** Plus les notes sont détaillées (noms complets, dates, statuts),
meilleur sera le PV généré.
        """)

    # ── Événements ────────────────────────────────
    def on_generate(transcript, progress=gr.Progress()):
        md, pv, ok = run_pipeline(transcript, progress)
        return (
            md,
            pv,
            gr.update(interactive=ok),
            gr.update(visible=False),
        )

    submit_btn.click(
        fn=on_generate,
        inputs=[transcript_input],
        outputs=[pv_output, pv_state, word_btn, word_file],
    )
    clear_btn.click(
        fn=lambda: (
            "",
            "*En attente de génération...*",
            None,
            gr.update(interactive=False),
            gr.update(visible=False),
        ),
        outputs=[transcript_input, pv_output, pv_state, word_btn, word_file],
    )
    example_btn.click(fn=lambda: EXAMPLE, outputs=transcript_input)
    word_btn.click(fn=on_word, inputs=[pv_state], outputs=[word_file])


# ── Lancement ─────────────────────────────────────
if __name__ == "__main__":
    demo.launch(
        # server_name="0.0.0.0",
        # server_port=7860,
        # Gradio 6 : theme et css se passent à launch(), plus à gr.Blocks()
        theme=gr.themes.Base(
            primary_hue=gr.themes.colors.indigo,
            neutral_hue=gr.themes.colors.slate,
            font=gr.themes.GoogleFont("Inter"),
        ),
        css=CSS,
        show_error=True,
    )
