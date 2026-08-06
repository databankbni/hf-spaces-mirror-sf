import gradio as gr
import pandas as pd
import plotly.express as px

# 1. Proyecciones temporales de prevalencia (Sección 2.2)
df_timeline = pd.DataFrame({
    "Year": ["2026", "2060 (Projection)"],
    "Prevalence (Millions)": [7.4, 13.8]
})

# 2. Inequidades y riesgo relativo (Sección 2.3)
df_equity = pd.DataFrame({
    "Priority Population": ["Black Older Adults", "Hispanic Older Adults", "White Older Adults"],
    "Relative Risk Factor": [2.0, 1.5, 1.0]
})

# Generación de figuras Plotly
fig1 = px.line(df_timeline, x="Year", y="Prevalence (Millions)", markers=True, title="U.S. Alzheimer's Projected Prevalence")
fig1.update_traces(line_color="#00adb5", marker=dict(size=10, color="#ff2e63"))

fig2 = px.bar(df_equity, x="Relative Risk Factor", y="Priority Population", orientation="h",
              color="Priority Population", color_discrete_sequence=["#ff2e63", "#ff9f43", "#10ac84"],
              title="Risk Multiplier by Racial/Ethnic Group")

# Lógica Interactiva para el Selector de Políticas
def analizar_politica(politica):
    if "Risk-Reduction" in politica:
        det = "Behavioral risk factors, cardiovascular health, and low health literacy."
        just = "Part 1 identified modifiable lifestyle factors. Aligns with CDC Healthy Brain Initiative."
        return f"📋 **Environmental & Behavioral Determinants Addressed:** {det}\n\n✅ **Evidence-Based Justification:** {just}"
    elif "Cognitive Assessment" in politica:
        gap = "Many patients with memory symptoms do not receive a structured assessment or care plan."
        feas = "Highly feasible because billing infrastructure exists (CPT 99483), but clinics need workflow training."
        return f"📋 **Specific Health System Gap Addressed:** {gap}\n\n✅ **Feasibility Assessment:** {feas}"
    elif "Dementia Care" in politica:
        target = "Supports the nearly 13 million unpaid family caregivers absorbing financial/emotional strain."
        impact = "Delays institutionalization, promotes safer home care, and reduces caregiver burnout."
        return f"📋 **Target Population (Caregiver Burden):** {target}\n\n✅ **Expected Long-term Impact:** {impact}"
    return "*Select a policy above to see target data instantly.*"

# Interfaz Visual Reordenada
with gr.Blocks() as demo:
    gr.Markdown("# 🧠 Alzheimer's Disease Epidemiology Mini-Dashboard")
    gr.Markdown("**Course:** HSC 4501 Epidemiology | **Student:** Santiago O Ramirez")
    
    with gr.Row():
        gr.Number(label="Current Prevalence (Millions of People)", value=7.4)
        gr.Number(label="Annual Mortality (CDC Number of Deaths)", value=116022)
        gr.Number(label="National Care Cost (Billion USD)", value=409)
        
    gr.Markdown("### 🕹️ Policy Simulation & Intervention Target Tool (Part 5)")
    selector = gr.Dropdown(
        choices=[
            "Community Brain Health Risk-Reduction Initiative",
            "Structured Cognitive Assessment & Care Planning (CPT 99483)",
            "Dementia Care Navigation & Caregiver Support Program"
        ],
        label="Select a Policy Recommendation to analyze:"
    )
    salida_texto = gr.Markdown(value="*Select a policy above to see target data instantly.*")
    
    # Colocamos las gráficas abajo de la simulación de políticas de forma fija
    gr.Markdown("### 📈 Visual Data & Epidemiological Trends (Part 2)")
    with gr.Row():
        gr.Plot(value=fig1, label="Timeline Growth")
        gr.Plot(value=fig2, label="Health Equity Disparities")
    
    selector.change(analizar_politica, inputs=selector, outputs=salida_texto)

demo.launch(theme=gr.themes.Soft())
