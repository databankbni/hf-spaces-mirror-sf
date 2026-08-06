import os
import re
import json
import joblib
import numpy as np
import pandas as pd
import gradio as gr

print("Loading pre-trained models and scalers...")

# Load models and configurations from the .pkl files in the space
heart_model = joblib.load("heart_model.pkl")
anemia_model = joblib.load("anemia_model.pkl")
diabetes_model = joblib.load("diabetes_model.pkl")

scaler_heart = joblib.load("scaler_heart.pkl")
scaler_diabetes = joblib.load("scaler_diabetes.pkl")

heart_columns = joblib.load("heart_columns.pkl")
diabetes_columns = joblib.load("diabetes_columns.pkl")

print("All models loaded successfully!")

# --- Prediction Functions for Gradio UI ---
def predict_heart(*inputs):
    try:
        df = pd.DataFrame([inputs], columns=heart_columns)
        df_scaled = scaler_heart.transform(df)
        prob = heart_model.predict_proba(df_scaled)[0][1]
        return f"Heart Disease Risk: {prob*100:.2f}%"
    except Exception as e:
        return str(e)

def predict_anemia(*inputs):
    try:
        data = np.array([inputs])
        prob = anemia_model.predict_proba(data)[0][1]
        return f"Anemia Risk: {prob*100:.2f}%"
    except Exception as e:
        return str(e)

def predict_diabetes(*inputs):
    try:
        df = pd.DataFrame([inputs], columns=diabetes_columns)
        df_scaled = scaler_diabetes.transform(df)
        prob = diabetes_model.predict_proba(df_scaled)[0][1]
        return f"Diabetes Risk: {prob*100:.2f}%"
    except Exception as e:
        return str(e)

# --- Clinical Insights Helper ---
def extract_pct(text):
    match = re.search(r'(\d+(?:\.\d+)?)%', text)
    return float(match.group(1)) if match else 0.0

def compute_insights(inputs, predictions):
    hemo = inputs.get('hemoglobin', 13.5)
    glucose = inputs.get('glucose', 96)
    chol = inputs.get('cholesterol', 180)
    hba1c = inputs.get('hba1c', 5.5)
    ldl = inputs.get('ldl', 100)
    
    pred_map = {p['name']: p for p in predictions}
    diab_pct = extract_pct(pred_map.get('Diabetes', {}).get('pred', '0%'))
    anem_pct = extract_pct(pred_map.get('Anemia', {}).get('pred', '0%'))
    heart_pct = extract_pct(pred_map.get('Heart', {}).get('pred', '0%'))
    
    html = []
    
    # 1. Executive Summary
    html.append('<div class="insight-block">')
    html.append('<h4 style="color:#C0392B; font-family:\'Syne\',sans-serif; margin-bottom:12px; font-size:18px;">📋 Clinical Risk Synthesis</h4>')
    concerns = []
    if diab_pct > 80: concerns.append("significant glycemic dysregulation")
    elif diab_pct > 50: concerns.append("borderline pre-diabetic glycemic response")
    if heart_pct > 80: concerns.append("elevated cardiovascular markers")
    elif heart_pct > 60: concerns.append("moderate cardiovascular risk")
    if anem_pct > 40: concerns.append("moderate-to-high probability of anemia")
    elif anem_pct > 15: concerns.append("mild borderline iron/hemoglobin insufficiency")
    
    summary_text = "Your blood markers indicate low overall risk across all screened categories. Continue with your healthy lifestyle." if not concerns else f"The analysis suggests a risk profile characterized by {', '.join(concerns)}. A targeted physiological approach is recommended below."
    html.append(f'<p style="line-height:1.6; margin-bottom:16px;">{summary_text}</p>')
    html.append('</div>')
    
    # 2. Biomarker Analysis
    html.append('<div class="insight-block" style="border-top:1px solid #ddd; padding-top:16px; margin-top:16px;">')
    html.append('<h4 style="color:#0D0D0D; font-family:\'Syne\',sans-serif; margin-bottom:12px; font-size:16px;">🔬 Critical Biomarker Analysis</h4>')
    biomarkers = []
    if glucose > 125 or hba1c >= 6.5: biomarkers.append("<strong>Elevated Glycemia:</strong> Fasting glucose/HbA1c are high, indicating insulin resistance.")
    elif glucose > 100 or hba1c >= 5.7: biomarkers.append("<strong>Impaired Fasting Glucose:</strong> Pre-diabetic range markers. Early lifestyle adjustments can prevent progression.")
    if chol > 240 or ldl > 160: biomarkers.append("<strong>Hypercholesterolemia:</strong> High cholesterol accelerates plaque formation risk.")
    elif chol > 200 or ldl > 130: biomarkers.append("<strong>Borderline Dyslipidemia:</strong> Slightly elevated LDL/cholesterol, raising long-term cardiovascular risks.")
    if hemo < 12.0: biomarkers.append(f"<strong>Hemoglobin Deficit ({hemo} g/dL):</strong> Below thresholds, indicating lower oxygen-carrying capacity.")
    elif hemo < 13.0: biomarkers.append(f"<strong>Sub-optimal Hemoglobin ({hemo} g/dL):</strong> Borderline low, may trigger fatigue.")
    
    if not biomarkers: biomarkers.append("All primary biomarkers are currently within healthy reference limits.")
    html.append('<ul style="list-style-type:none; padding-left:0; line-height:1.6;">')
    for b in biomarkers: html.append(f'<li style="margin-bottom:10px; display:flex; gap:8px;"><span style="color:#C0392B;">•</span><span>{b}</span></li>')
    html.append('</ul>')
    html.append('</div>')
    
    # 3. Synergy
    html.append('<div class="insight-block" style="border-top:1px solid #ddd; padding-top:16px; margin-top:16px;">')
    html.append('<h4 style="color:#0D0D0D; font-family:\'Syne\',sans-serif; margin-bottom:12px; font-size:16px;">🔗 Risk Multipliers & Synergy</h4>')
    synergies = []
    if (glucose > 100 or hba1c >= 5.7) and (chol > 200 or ldl > 130): synergies.append("<strong>Cardiometabolic Syndrome:</strong> Combination of elevated lipids and glycemia multiplies cardiovascular risk.")
    if hemo < 12.0 and heart_pct > 60: synergies.append("<strong>Cardiopulmonary Load:</strong> Low hemoglobin forces higher cardiac output, compounding cardiovascular strain.")
    if glucose > 125 and hemo < 12.0: synergies.append("<strong>Microvascular Risks:</strong> Hyperglycemia can compound hypoxia present due to low hemoglobin.")
    
    if not synergies: synergies.append("No adverse physiological interactions were detected.")
    html.append('<ul style="list-style-type:none; padding-left:0; line-height:1.6;">')
    for s in synergies: html.append(f'<li style="margin-bottom:10px; display:flex; gap:8px;"><span style="color:#C0392B;">•</span><span>{s}</span></li>')
    html.append('</ul>')
    html.append('</div>')
    
    # 4. Actionable Protocol
    html.append('<div class="insight-block" style="border-top:1px solid #ddd; padding-top:16px; margin-top:16px;">')
    html.append('<h4 style="color:#0D0D0D; font-family:\'Syne\',sans-serif; margin-bottom:12px; font-size:16px;">🌱 Actionable Preventive Protocol</h4>')
    protocols = []
    diet = []
    if glucose > 100 or hba1c >= 5.7: diet.append("Focus on low-glycemic complex carbohydrates.")
    if chol > 200 or ldl > 130: diet.append("Incorporate soluble fibers (oats) and healthy mono-unsaturated fats.")
    if hemo < 12.0: diet.append("Increase iron-rich foods combined with Vitamin C.")
    protocols.append(f"<strong>Dietary:</strong> {' '.join(diet)}" if diet else "<strong>Dietary:</strong> Maintain a balanced, nutrient-rich whole-food diet.")
    
    ex = []
    if heart_pct > 60 or (chol > 200 or ldl > 130): ex.append("Perform 150 minutes of moderate cardiovascular aerobic activity per week.")
    elif glucose > 100 or hba1c >= 5.7: ex.append("Incorporate resistance training to clear postprandial glucose levels.")
    else: ex.append("Maintain 3-4 sessions of cardiorespiratory exercise per week.")
    protocols.append(f"<strong>Physical Activity:</strong> {' '.join(ex)}")
    
    html.append('<ul style="list-style-type:none; padding-left:0; line-height:1.6;">')
    for p in protocols: html.append(f'<li style="margin-bottom:10px; display:flex; gap:8px;"><span style="color:#C0392B;">•</span><span>{p}</span></li>')
    html.append('</ul>')
    html.append('</div>')
    
    return "\n".join(html)

def generate_insights(inputs_json_str, predictions_json_str):
    try:
        inputs = json.loads(inputs_json_str)
        predictions = json.loads(predictions_json_str)
        return compute_insights(inputs, predictions)
    except Exception as e:
        return f"<p style='color:red;'>Error generating insights: {str(e)}</p>"

# --- Gradio UI Setup ---
heart_interface = gr.Interface(
    fn=predict_heart,
    inputs=[gr.Number(label=col) for col in heart_columns],
    outputs="text",
    title="Heart Disease Prediction"
)
anemia_interface = gr.Interface(
    fn=predict_anemia,
    inputs=[gr.Number(label=f"Feature {i+1}") for i in range(5)],
    outputs="text",
    title="Anemia Prediction"
)
diabetes_interface = gr.Interface(
    fn=predict_diabetes,
    inputs=[gr.Number(label=col) for col in diabetes_columns],
    outputs="text",
    title="Diabetes Prediction"
)
insights_interface = gr.Interface(
    fn=generate_insights,
    inputs=[gr.Textbox(label="Inputs JSON"), gr.Textbox(label="Predictions JSON")],
    outputs="text",
    title="AI Insights"
)

demo = gr.TabbedInterface(
    [heart_interface, anemia_interface, diabetes_interface, insights_interface],
    ["Heart", "Anemia", "Diabetes", "AI Insights"]
)

# --- Launch Server ---
demo.launch(server_name="0.0.0.0", server_port=7860)