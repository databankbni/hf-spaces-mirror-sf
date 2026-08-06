import sys
import __main__

import gradio as gr
import joblib
import pandas as pd

# --- Custom classes/functions referenced inside the pickled pipeline were
# defined in __main__ when the notebook trained it, so pickle needs them
# aliased into __main__ here before loading, or joblib.load() will raise
# AttributeError. See preprocessing.py / threshold_classifier.py for the
# real definitions. ---
from preprocessing import (
    engineer_features,
    encode_all_features,
    drop_features_lr,
    reindex_to_training_columns,
)
from threshold_classifier import ThresholdClassifier

for _name, _obj in [
    ("ThresholdClassifier", ThresholdClassifier),
    ("engineer_features", engineer_features),
    ("encode_all_features", encode_all_features),
    ("drop_features_lr", drop_features_lr),
    ("reindex_to_training_columns", reindex_to_training_columns),
]:
    setattr(__main__, _name, _obj)

MODEL = joblib.load("model.pkl")

WORK_ARRANGEMENTS = ["Fully Remote", "Hybrid (2 days)", "Hybrid (3 days)", "On-site"]
COMPANY_SIZES = ["Startup (<50)", "Small (50-200)", "Mid (200-1000)",
                  "Large (1000-5000)", "Enterprise (5000+)"]

# --- Fixed values for raw columns the preprocessing functions require to be
# present (or they raise KeyError / NaN-to-int errors), but which have NO
# effect on the prediction -- they're all dropped in drop_features_lr before
# reaching the classifier. Not exposed in the UI. ---
UNUSED_DEFAULTS = {
    "gender": "Male",
    "marital_status": "Single",
    "generation": "Millennial",
    "education_level": "Bachelor",
    "job_level": "Mid",
    "ai_tools_proficiency": "Basic",
    "ai_displacement_fear": "Moderate",
    "job_role": "Other",
    "commute_distance_km": 15.0,
}

# --- The final model only ever sees these raw numeric columns as boolean
# threshold flags (e.g. age_under_30 = age < 30). The exact raw number never
# matters, only which side of the threshold it lands on -- so the UI can ask
# a yes/no question and we substitute any representative value on each side. ---
THRESHOLD_PROXIES = {
    "age": {True: 25, False: 40},                       # age_under_30 = age < 30
    "burnout_score": {True: 80, False: 50},              # burnout_score_above_70 = burnout_score > 70
    "monthly_income_usd": {True: 4000, False: 8000},     # monthly_income_under_5k = income < 5000
    "overtime_hours_per_week": {True: 7, False: 2},      # overtime_hours_above_5 = overtime > 5
    "work_life_balance": {True: 2, False: 4},            # work_life_balance_under_3 = wlb < 3
    "job_satisfaction": {True: 4, False: 2},             # job_satisfaction_above_3 = satisfaction > 3
    "num_companies_before": {True: 1, False: 3},         # num_companies_before_less_than_2 = count < 2
}


def predict_attrition(
    age_under_30, burnout_above_70, income_under_5k, overtime_above_5,
    wlb_under_3, satisfaction_above_3, fewer_than_2_companies,
    stock_option_level, performance_rating, work_arrangement,
    rto_mandate_applied, company_size, is_marketing_department, is_healthcare_industry,
):
    raw = pd.DataFrame([{
        **UNUSED_DEFAULTS,
        "age": THRESHOLD_PROXIES["age"][age_under_30],
        "burnout_score": THRESHOLD_PROXIES["burnout_score"][burnout_above_70],
        "monthly_income_usd": THRESHOLD_PROXIES["monthly_income_usd"][income_under_5k],
        "overtime_hours_per_week": THRESHOLD_PROXIES["overtime_hours_per_week"][overtime_above_5],
        "work_life_balance": THRESHOLD_PROXIES["work_life_balance"][wlb_under_3],
        "job_satisfaction": THRESHOLD_PROXIES["job_satisfaction"][satisfaction_above_3],
        "num_companies_before": THRESHOLD_PROXIES["num_companies_before"][fewer_than_2_companies],
        "department": "Marketing" if is_marketing_department else "Other",
        "industry": "Healthcare" if is_healthcare_industry else "Other",
        "stock_option_level": stock_option_level,
        "performance_rating": performance_rating,
        "work_arrangement": work_arrangement,
        "rto_mandate_applied": rto_mandate_applied,
        "company_size": company_size,
    }])

    prediction = MODEL.predict(raw)[0]
    probability = MODEL.predict_proba(raw)[0][1]

    label = "Prediction: Likely to Leave" if prediction == 1 else "Prediction: Likely to Stay"
    detail = (
        f"**{label}**"
        f"\n\n"
        f"Predicted attrition probability: **{probability:.1%}**\n\n"
        f"Decision threshold: {MODEL.threshold:.1%} "
        f"(tuned for recall — the model is intentionally sensitive, "
        f"favoring catching at-risk employees over avoiding false alarms)"
    )
    return detail


with gr.Blocks(title="Employee Attrition Predictor") as demo:
    gr.Markdown(
        "# Employee Attrition Predictor\n"
        "Estimate an employee's likelihood of leaving. Updates instantly as "
        "you change any answer."
        "<br>"
        "Note: Model is hypertuned and regularized, so feature strength " 
        "will differ slightly from what was reported in presentation."
    )

    with gr.Row():
        with gr.Column():
            gr.Markdown("### Role & tenure")
            age_under_30 = gr.Checkbox(value=False, label="Under 30 years old")
            fewer_than_2_companies = gr.Checkbox(value=False, label="Fewer than 2 previous companies")
            is_marketing_department = gr.Checkbox(value=False, label="Works in the Marketing department")
            is_healthcare_industry = gr.Checkbox(value=False, label="Works in the Healthcare industry")
            company_size = gr.Dropdown(COMPANY_SIZES, value="Mid (200-1000)", label="Company size")

        with gr.Column():
            gr.Markdown("### Compensation & work setup")
            income_under_5k = gr.Checkbox(value=False, label="Monthly income under $5,000")
            rto_mandate_applied = gr.Checkbox(value=False, label="Return-to-office mandate applied")
            overtime_above_5 = gr.Checkbox(value=False, label="Works more than 5 hours overtime per week")
            stock_option_level = gr.Radio(
                choices=[("0", 0), ("1", 1), ("2", 2), ("3", 3)],
                value=0,
                label="Stock option level",
            )
            work_arrangement = gr.Dropdown(WORK_ARRANGEMENTS, value="Hybrid (2 days)", label="Work arrangement")
            

        with gr.Column():
            gr.Markdown("### Wellbeing & performance")
            satisfaction_above_3 = gr.Checkbox(value=False, label="Job satisfaction above 3 (out of 5)")
            burnout_above_70 = gr.Checkbox(value=False, label="Burnout score above 70 (out of 100)")
            wlb_under_3 = gr.Checkbox(value=False, label="Work-life balance below 3 (out of 5)")
            performance_rating = gr.Radio(
                choices=[("1", 1), ("2", 2), ("3", 3), ("4", 4), ("5", 5)],
                value=3,
                label="Performance Rating",
            )
            

    output = gr.Markdown()

    inputs = [age_under_30, burnout_above_70, income_under_5k, overtime_above_5,
              wlb_under_3, satisfaction_above_3, fewer_than_2_companies,
              stock_option_level, performance_rating, work_arrangement,
              rto_mandate_applied, company_size, is_marketing_department, is_healthcare_industry]

    # Live prediction: any change to any input immediately re-runs the model.
    gr.on(
        triggers=[c.change for c in inputs],
        fn=predict_attrition,
        inputs=inputs,
        outputs=output,
    )

    # Populate an initial prediction on page load too.
    demo.load(fn=predict_attrition, inputs=inputs, outputs=output)

if __name__ == "__main__":
    demo.launch(theme=gr.themes.Soft())