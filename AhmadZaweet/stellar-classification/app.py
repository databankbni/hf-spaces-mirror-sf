import gradio as gr
import pandas as pd

from src.inference import StellarPredictor
from src.ui_assets import (
    CITATION_MD,
    CLASS_CARDS_HTML,
    CLASS_META,
    CLASSIFIER_INTRO_MD,
    DATASET_MD,
    ETHICS_MD,
    EXPORT_FORMATS_HTML,
    HEADER_MD,
    LIMITATIONS_MD,
    OVERVIEW_INTRO_MD,
    PERFORMANCE_MD,
    PIPELINE_HTML,
    RESULTS_DATA,
    RESULTS_HEADERS,
    STAT_CARDS_HTML,
    TECH_STACK_HTML,
    WHY_IT_MATTERS_HTML,
    WORKFLOW_HTML,
)
from src.utils import load_config, setup_logging

logger = setup_logging()
config = load_config()
predictor = StellarPredictor(config)

_CLASS_COLORS = {"GALAXY": "#9b6bdf", "STAR": "#d4931a", "QSO": "#e05c3a"}

_df_results = pd.DataFrame(RESULTS_DATA, columns=RESULTS_HEADERS)
_df_class_dist = pd.DataFrame({"Class": ["GALAXY", "STAR", "QSO"], "Count": [59000, 22000, 19000]})
_df_f1 = pd.DataFrame({"Class": ["GALAXY", "STAR", "QSO"], "F1 Score": [0.99, 0.99, 0.97]})


def predict_stellar_object(
    g: float, r: float, i: float, z: float, redshift: float
) -> tuple[dict[str, float], str]:
    """Run ONNX inference and return class probabilities + description."""
    sample = {"g": g, "r": r, "i": i, "z": z, "redshift": redshift}
    labels, probas = predictor.predict_with_proba(sample)
    prediction = labels[0]
    proba_dict = probas[0]
    meta = CLASS_META.get(prediction, {"icon": "●", "desc": ""})
    description = f"{meta['icon']}  **{prediction}** — {meta['desc']}"
    return proba_dict, description


with gr.Blocks(
    analytics_enabled=False,
    title="Stellar Object Classifier",
    fill_width=True,
) as demo:
    gr.Markdown(HEADER_MD)

    with gr.Tab("🗂️ Classifier"):
        gr.Markdown(CLASSIFIER_INTRO_MD)

        with gr.Row():
            with gr.Column():
                g_slider = gr.Slider(
                    minimum=9.0,
                    maximum=20.0,
                    step=0.1,
                    value=14.5,
                    label="g-band (Green · 551 nm)",
                )
                r_slider = gr.Slider(
                    minimum=8.5,
                    maximum=22.0,
                    step=0.1,
                    value=14.0,
                    label="r-band (Red · 658 nm)",
                )
                i_slider = gr.Slider(
                    minimum=7.5,
                    maximum=22.0,
                    step=0.1,
                    value=13.8,
                    label="i-band (Near-IR · 806 nm)",
                )
                z_slider = gr.Slider(
                    minimum=7.5,
                    maximum=22.0,
                    step=0.1,
                    value=13.6,
                    label="z-band (Infrared · 900 nm)",
                )
                redshift_slider = gr.Slider(
                    minimum=0.0,
                    maximum=6.0,
                    step=0.01,
                    value=0.5,
                    label="Redshift (z) · Higher = more distant",
                )
                classify_btn = gr.Button(
                    "Classify Object",
                    variant="primary",
                    size="lg",
                )

            with gr.Column():
                result_label = gr.Label(label="Prediction Confidence")
                result_desc = gr.Markdown("*🔭 Awaiting classification…*")

        inputs = [g_slider, r_slider, i_slider, z_slider, redshift_slider]

        classify_btn.click(
            fn=predict_stellar_object,
            inputs=inputs,
            outputs=[result_label, result_desc],
            show_progress="full",
        )

        gr.Examples(
            examples=[
                [14.0, 13.8, 13.6, 13.4, 0.0],
                [17.2, 16.1, 15.5, 15.0, 0.08],
                [19.1, 18.8, 18.3, 17.9, 1.5],
            ],
            inputs=inputs,
            label="Quick Examples  ·  Star / Galaxy / QSO",
        )

    with gr.Tab("📋 Project Overview"):
        gr.Markdown(OVERVIEW_INTRO_MD)
        gr.HTML(CLASS_CARDS_HTML)
        gr.HTML(WHY_IT_MATTERS_HTML)
        gr.Markdown("### End-to-End ML Engineering")
        gr.HTML(WORKFLOW_HTML)

        with gr.Accordion("Dataset Details", open=False):
            gr.Markdown(DATASET_MD)
            gr.BarPlot(
                value=_df_class_dist,
                x="Class",
                y="Count",
                color="Class",
                color_map=_CLASS_COLORS,
                title="Raw Dataset Distribution (100 000 observations)",
                y_lim=[0, 68000],
            )

        with gr.Accordion("Preprocessing Pipeline", open=False):
            gr.HTML(PIPELINE_HTML)

        with gr.Accordion("Tech Stack", open=False):
            gr.HTML(TECH_STACK_HTML)

    with gr.Tab("🏆 Results"):
        gr.HTML(STAT_CARDS_HTML)
        gr.Markdown(PERFORMANCE_MD)

        with gr.Row():
            gr.BarPlot(
                value=_df_results,
                x="Model",
                y="Test Acc %",
                color="Model",
                color_map={
                    "Random Forest": "#9b6bdf",
                    "LightGBM": "#3ecfa0",
                    "Finetuned LightGBM": "#3d8ef0",
                    "Decision Tree": "#d4931a",
                    "Logistic Regression": "#e05c3a",
                    "Linear SVC": "#7ecfaa",
                },
                title="Test Accuracy by Model Family",
                y_lim=[96, 100.5],
                x_label_angle=-20,
                caption="All results on 40% stratified held-out test split.",
            )
            gr.BarPlot(
                value=_df_f1,
                x="Class",
                y="F1 Score",
                color="Class",
                color_map=_CLASS_COLORS,
                title="Per-Class F1 Score — Deployed LightGBM",
                y_lim=[0.95, 1.0],
                caption="Full confusion matrix available in the project notebook.",
            )

        gr.Dataframe(
            value=RESULTS_DATA,
            headers=RESULTS_HEADERS,
            label="Full Comparison Table — Best Result Per Model Family",
            interactive=False,
        )

    with gr.Tab("📑 Model Card"):
        with gr.Accordion("📦 Export Formats", open=True):
            gr.HTML(EXPORT_FORMATS_HTML)
        with gr.Accordion("⚠️ Known Limitations", open=False):
            gr.Markdown(LIMITATIONS_MD)
        with gr.Accordion("🤝 Ethical Considerations", open=False):
            gr.Markdown(ETHICS_MD)
        with gr.Accordion("📄 Citation", open=False):
            gr.Markdown(CITATION_MD)

    gr.HTML(
        """
        <footer style="width:100%;
                       background:var(--background-fill-primary);
                       border-top:1px solid var(--block-border-color);
                       display:flex;align-items:center;justify-content:center;gap:16px;
                       padding:10px 16px;
                       color:var(--body-text-color-subdued);font-size:12px;">
            <span>
                Stellar Object Classifier &nbsp;·&nbsp;
                <a href="https://www.sdss.org/dr18/" target="_blank"
                   style="color:var(--body-text-color-subdued)">SDSS DR18</a>
                &nbsp;·&nbsp; Built with Gradio &amp; ONNX Runtime
            </span>
            <span style="display:flex;align-items:center;gap:12px;">
                <a href="https://gitlab.com/AhmadZaweet/stellar-classification" target="_blank" rel="noopener noreferrer"
                   title="GitLab"
                   style="color:var(--body-text-color-subdued);display:flex;align-items:center;gap:4px;text-decoration:none;">
                    <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
                        <path d="m21.705 9.184-1.814-5.498a.76.76 0 0 0-.74-.536.76.76 0 0 0-.74.536L16.8 8.25H7.2L5.589 3.686a.76.76 0 0 0-.74-.536.76.76 0 0 0-.74.536L2.295 9.184a1.533 1.533 0 0 0 .555 1.713L12 17.75l9.15-6.853a1.533 1.533 0 0 0 .555-1.713"/>
                    </svg>
                    GitLab
                </a>
                <a href="https://linkedin.com/in/ahmad-zaweet" target="_blank" rel="noopener noreferrer"
                   title="LinkedIn"
                   style="color:var(--body-text-color-subdued);display:flex;align-items:center;gap:4px;text-decoration:none;">
                    <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
                        <path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6zM2 9h4v12H2z"/>
                        <circle cx="4" cy="4" r="2"/>
                    </svg>
                    LinkedIn
                </a>
            </span>
        </footer>
    """
    )
demo.queue()

if __name__ == "__main__":
    logger.info("Starting Gradio demo...")
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        theme="ParityError/Interstellar",
        enable_monitoring=False,
        footer_links=[],
        favicon_path="images/favicon.png",
    )
