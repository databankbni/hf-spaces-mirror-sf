"""
LLM Use-Case Risk Radar
Scores an AI use case across governance risk dimensions.
Built by: [Your Name] | Forward Deployed Engineer Portfolio Project
"""
import gradio as gr

DIMENSIONS = {
    "data_sensitivity": "How sensitive is the data involved? (PII, financial, health = high)",
    "regulatory_impact": "Is this use case subject to regulation (finance, healthcare, hiring)?",
    "automation_level": "How much human oversight exists before an action is taken?",
    "reversibility": "How easy is it to undo a wrong decision made by the system?",
    "blast_radius": "If this fails, how many people/systems are affected?",
}

WEIGHTS = {
    "data_sensitivity": 0.25,
    "regulatory_impact": 0.25,
    "automation_level": 0.2,
    "reversibility": 0.15,
    "blast_radius": 0.15,
}

def score_use_case(data_sensitivity, regulatory_impact, automation_level, reversibility, blast_radius):
    scores = {
        "data_sensitivity": data_sensitivity,
        "regulatory_impact": regulatory_impact,
        "automation_level": automation_level,
        "reversibility": reversibility,
        "blast_radius": blast_radius,
    }
    weighted_total = sum(scores[k] * WEIGHTS[k] for k in scores)

    if weighted_total >= 7:
        tier = "HIGH RISK — requires human-in-the-loop + audit trail before launch"
    elif weighted_total >= 4:
        tier = "MEDIUM RISK — needs monitoring + periodic review"
    else:
        tier = "LOW RISK — standard logging sufficient"

    breakdown = "\n".join([f"- {k.replace('_',' ').title()}: {v}/10 (weight {WEIGHTS[k]})" for k, v in scores.items()])

    report = f"""
### Risk Score: {weighted_total:.2f}/10

**Verdict:** {tier}

**Breakdown:**
{breakdown}

**Recommendation:** {"Escalate to governance/compliance review before deployment." if weighted_total >= 7 else "Proceed with standard AI deployment checklist." if weighted_total < 4 else "Deploy with monitoring dashboard and quarterly review."}
"""
    return report

with gr.Blocks(title="LLM Use-Case Risk Radar") as demo:
    gr.Markdown("# LLM Use-Case Risk Radar")
    gr.Markdown("Score any AI/LLM use case across 5 governance risk dimensions before deployment.")
    with gr.Row():
        with gr.Column():
            ds = gr.Slider(0, 10, value=5, label="Data Sensitivity", info=DIMENSIONS["data_sensitivity"])
            ri = gr.Slider(0, 10, value=5, label="Regulatory Impact", info=DIMENSIONS["regulatory_impact"])
            al = gr.Slider(0, 10, value=5, label="Automation Level", info=DIMENSIONS["automation_level"])
            rv = gr.Slider(0, 10, value=5, label="Reversibility Risk", info=DIMENSIONS["reversibility"])
            br = gr.Slider(0, 10, value=5, label="Blast Radius", info=DIMENSIONS["blast_radius"])
            btn = gr.Button("Score Use Case", variant="primary")
        with gr.Column():
            output = gr.Markdown()
    btn.click(score_use_case, inputs=[ds, ri, al, rv, br], outputs=output)

if __name__ == "__main__":
    demo.launch()
