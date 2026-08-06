# =====================================================================
# IBM HR Attrition — Employee Segmentation & Retention Intelligence
# K-Means clustering app for Dr. Sarah Chen's HR Analytics division
# Deployed as a public Hugging Face Space using Gradio
# =====================================================================
import os
# --- Pyodide / WebAssembly compatibility shim (harmless on a normal server) ---
# When this app runs inside gradio-lite (Pyodide), the sandbox's os.link stub
# does not accept the `follow_symlinks` keyword that newer `filelock` probes
# with at import time, which otherwise raises TypeError and aborts startup.
# Wrapping os.link lets that probe fail cleanly (as an OSError) instead.
try:
    _orig_os_link = os.link
    def _compat_os_link(*args, **kwargs):
        kwargs.pop("follow_symlinks", None)
        return _orig_os_link(*args, **kwargs)
    os.link = _compat_os_link
except Exception:
    pass
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
import gradio as gr

# ---------------------------------------------------------------------
# 1. LOAD DATA
# ---------------------------------------------------------------------
DATA_PATH = "IBM_Dataset.csv"
df = pd.read_csv(DATA_PATH)
df.columns = [c.strip() for c in df.columns]
df["AttritionFlag"] = (df["Attrition"] == "Yes").astype(int)

NOMINAL = ["Department", "Gender"]                                   # one-hot
ORDINAL = ["Education", "JobLevel", "JobSatisfaction", "WorkLifeBalance"]  # numeric-ordinal
CONTINUOUS = ["Age", "MonthlyIncome", "TotalWorkingYears",
              "YearsAtCompany", "YearsInCurrentRole", "YearsWithCurrManager"]
NUMERIC = ORDINAL + CONTINUOUS

DEPARTMENTS = sorted(df["Department"].unique().tolist())
GENDERS = sorted(df["Gender"].unique().tolist())

# ---------------------------------------------------------------------
# 2. PREPROCESSING
#    - Nominal (Department, Gender) -> one-hot encoding (kept on 0/1 scale)
#    - Ordinal (Education, JobLevel, JobSatisfaction, WorkLifeBalance)
#      treated as numeric and standardized
#    - Continuous features standardized (StandardScaler, mean 0 / var 1)
#    - Attrition is the OUTCOME we characterize -> excluded from features
# ---------------------------------------------------------------------
def build_feature_frame(frame):
    dummies = pd.get_dummies(frame[NOMINAL], columns=NOMINAL).astype(float)
    return frame[NUMERIC].astype(float), dummies

num_raw, dummies = build_feature_frame(df)
SCALER = StandardScaler().fit(num_raw)
num_scaled = pd.DataFrame(SCALER.transform(num_raw), columns=NUMERIC, index=df.index)

# canonical dummy column layout so the simulator aligns exactly
DUMMY_COLS = dummies.columns.tolist()
X = pd.concat([num_scaled, dummies], axis=1)
FEATURE_COLS = X.columns.tolist()
X_MATRIX = X.values

# ---------------------------------------------------------------------
# 3. MODEL EVALUATION — Elbow (WCSS) & Silhouette for k = 2..10
# ---------------------------------------------------------------------
K_RANGE = list(range(2, 11))
_inertia, _sil = [], []
for _k in K_RANGE:
    _km = KMeans(n_clusters=_k, n_init=10, random_state=42).fit(X_MATRIX)
    _inertia.append(_km.inertia_)
    _sil.append(silhouette_score(X_MATRIX, _km.labels_))

OPTIMAL_K = 4   # elbow bend + local silhouette maximum, balanced with interpretability

# ---------------------------------------------------------------------
# 4. FIT FINAL MODEL AND BUILD CLUSTER PROFILES
# ---------------------------------------------------------------------
FINAL_KM = KMeans(n_clusters=OPTIMAL_K, n_init=10, random_state=42).fit(X_MATRIX)
df["Cluster"] = FINAL_KM.labels_

PROFILE_NUM = ["Age", "MonthlyIncome", "JobLevel", "Education", "TotalWorkingYears",
               "YearsAtCompany", "YearsInCurrentRole", "YearsWithCurrManager",
               "JobSatisfaction", "WorkLifeBalance"]

def cluster_profile_table():
    agg = df.groupby("Cluster").agg(
        Employees=("AttritionFlag", "size"),
        Attrition_Rate=("AttritionFlag", "mean"),
        **{c: (c, "mean") for c in PROFILE_NUM}
    )
    agg["Attrition_Rate"] = (agg["Attrition_Rate"] * 100).round(1)
    agg["Female_%"] = df.groupby("Cluster")["Gender"].apply(
        lambda s: round((s == "Female").mean() * 100, 1))
    agg["Top_Dept"] = df.groupby("Cluster")["Department"].agg(
        lambda s: s.value_counts().idxmax())
    for c in PROFILE_NUM:
        agg[c] = agg[c].round(1)
    agg = agg.reset_index().sort_values("Attrition_Rate", ascending=False)
    return agg

PROFILE = cluster_profile_table()

# Business labels assigned from the discovered profiles (attrition high -> low)
def label_for(row):
    if 1.6 >= row["JobLevel"] and 5 >= row["YearsAtCompany"]:
        return "High-Risk Early Career"
    if row["YearsAtCompany"] >= 15:
        return "Senior Loyalty Anchor"
    if row["TotalWorkingYears"] >= 18 and 8 >= row["YearsAtCompany"]:
        return "Seasoned New Hire (Low Risk)"
    return "Mid-Career Stable Core"

CLUSTER_LABELS = {int(r["Cluster"]): label_for(r) for _, r in PROFILE.iterrows()}
OVERALL_ATTR = round(df["AttritionFlag"].mean() * 100, 1)

# ---------------------------------------------------------------------
# 5. PLOTTING HELPERS
# ---------------------------------------------------------------------
BLUE, GREEN, RED, GREY = "#2563eb", "#059669", "#dc2626", "#64748b"
PALETTE = ["#dc2626", "#f59e0b", "#2563eb", "#059669", "#7c3aed", "#0891b2", "#db2777"]

def fig_eval():
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    ax[0].plot(K_RANGE, _inertia, "o-", color=BLUE, lw=2)
    ax[0].axvline(OPTIMAL_K, ls="--", color=RED, alpha=.7)
    ax[0].set_title("Elbow Method (WCSS)", fontweight="bold")
    ax[0].set_xlabel("Number of clusters (k)"); ax[0].set_ylabel("Inertia / WCSS")
    ax[0].grid(alpha=.25)
    ax[1].plot(K_RANGE, _sil, "o-", color=GREEN, lw=2)
    ax[1].axvline(OPTIMAL_K, ls="--", color=RED, alpha=.7)
    ax[1].set_title("Silhouette Score", fontweight="bold")
    ax[1].set_xlabel("Number of clusters (k)"); ax[1].set_ylabel("Silhouette")
    ax[1].grid(alpha=.25)
    ax[1].annotate(f"chosen k={OPTIMAL_K}", xy=(OPTIMAL_K, _sil[OPTIMAL_K-2]),
                   xytext=(OPTIMAL_K+1.3, _sil[OPTIMAL_K-2]+0.02),
                   arrowprops=dict(arrowstyle="->", color=RED), color=RED)
    fig.tight_layout()
    return fig

def fig_attrition_by_cluster():
    p = PROFILE.copy()
    labels = [f"C{int(r.Cluster)}\n{CLUSTER_LABELS[int(r.Cluster)]}" for _, r in p.iterrows()]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    colors = [PALETTE[i % len(PALETTE)] for i in range(len(p))]
    bars = ax.bar(labels, p["Attrition_Rate"], color=colors)
    ax.axhline(OVERALL_ATTR, ls="--", color=GREY, label=f"Company avg {OVERALL_ATTR}%")
    for b, v in zip(bars, p["Attrition_Rate"]):
        ax.text(b.get_x()+b.get_width()/2, v+0.4, f"{v}%", ha="center", fontweight="bold")
    ax.set_ylabel("Attrition rate (%)")
    ax.set_title("Attrition Rate by Employee Segment", fontweight="bold")
    ax.legend(); ax.set_ylim(0, max(p["Attrition_Rate"])*1.2)
    plt.xticks(fontsize=8)
    fig.tight_layout()
    return fig

def fig_size_by_cluster():
    p = PROFILE.copy()
    labels = [f"C{int(r.Cluster)}: {CLUSTER_LABELS[int(r.Cluster)]}" for _, r in p.iterrows()]
    fig, ax = plt.subplots(figsize=(7, 4.6))
    colors = [PALETTE[i % len(PALETTE)] for i in range(len(p))]
    ax.pie(p["Employees"], labels=labels, autopct="%1.0f%%", colors=colors,
           textprops={"fontsize": 8}, startangle=90)
    ax.set_title("Workforce Composition by Segment", fontweight="bold")
    fig.tight_layout()
    return fig

def fig_profile_heatmap():
    p = PROFILE.set_index("Cluster")
    feats = ["Age", "MonthlyIncome", "JobLevel", "TotalWorkingYears",
             "YearsAtCompany", "YearsInCurrentRole", "JobSatisfaction", "WorkLifeBalance"]
    mat = p[feats].copy()
    # normalize each feature 0..1 across clusters for comparability
    norm = (mat - mat.min()) / (mat.max() - mat.min() + 1e-9)
    fig, ax = plt.subplots(figsize=(10, 4.4))
    im = ax.imshow(norm.values, cmap="RdYlGn_r", aspect="auto")
    ax.set_xticks(range(len(feats))); ax.set_xticklabels(feats, rotation=35, ha="right", fontsize=8)
    ylab = [f"C{int(i)}: {CLUSTER_LABELS[int(i)]}" for i in norm.index]
    ax.set_yticks(range(len(ylab))); ax.set_yticklabels(ylab, fontsize=8)
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            ax.text(j, i, f"{mat.values[i,j]:.0f}", ha="center", va="center", fontsize=7)
    ax.set_title("Segment Profile Comparison (raw means; colour = relative level)", fontweight="bold")
    fig.colorbar(im, ax=ax, shrink=.7, label="low → high (relative)")
    fig.tight_layout()
    return fig

# ---------------------------------------------------------------------
# 6. KPI + PROFILE TEXT
# ---------------------------------------------------------------------
def kpi_markdown():
    p = PROFILE
    hi = p.iloc[0]; lo = p.iloc[-1]
    return (
        f"### Key Performance Indicators\n"
        f"- **Total employees analysed:** {len(df):,}\n"
        f"- **Company-wide attrition:** {OVERALL_ATTR}%\n"
        f"- **Number of segments (k):** {OPTIMAL_K}  ·  Silhouette = {_sil[OPTIMAL_K-2]:.3f}\n"
        f"- **Highest-risk segment:** C{int(hi.Cluster)} — {CLUSTER_LABELS[int(hi.Cluster)]} "
        f"({hi.Attrition_Rate}% attrition, {int(hi.Employees)} employees)\n"
        f"- **Lowest-risk segment:** C{int(lo.Cluster)} — {CLUSTER_LABELS[int(lo.Cluster)]} "
        f"({lo.Attrition_Rate}% attrition, {int(lo.Employees)} employees)\n"
    )

def profile_display_table():
    p = PROFILE.copy()
    p.insert(1, "Segment", p["Cluster"].apply(lambda c: CLUSTER_LABELS[int(c)]))
    p = p.rename(columns={"Attrition_Rate": "Attrition_%", "MonthlyIncome": "MonthlyIncome_$"})
    show = ["Cluster", "Segment", "Employees", "Attrition_%", "Age", "MonthlyIncome_$",
            "JobLevel", "Education", "TotalWorkingYears", "YearsAtCompany",
            "YearsInCurrentRole", "YearsWithCurrManager", "JobSatisfaction",
            "WorkLifeBalance", "Female_%", "Top_Dept"]
    return p[show]

# ---------------------------------------------------------------------
# 7. SIMULATOR — assign a hypothetical employee to nearest cluster
# ---------------------------------------------------------------------
def simulate(age, department, education, gender, job_level, job_satisfaction,
             monthly_income, total_working_years, work_life_balance,
             years_at_company, years_in_role, years_with_manager):
    # assemble numeric vector in NUMERIC order
    num_vals = {
        "Education": education, "JobLevel": job_level,
        "JobSatisfaction": job_satisfaction, "WorkLifeBalance": work_life_balance,
        "Age": age, "MonthlyIncome": monthly_income,
        "TotalWorkingYears": total_working_years, "YearsAtCompany": years_at_company,
        "YearsInCurrentRole": years_in_role, "YearsWithCurrManager": years_with_manager,
    }
    num_row = pd.DataFrame([[num_vals[c] for c in NUMERIC]], columns=NUMERIC)
    num_row_scaled = SCALER.transform(num_row.astype(float))[0]
    # dummies aligned to DUMMY_COLS
    dvec = []
    for col in DUMMY_COLS:
        if col.startswith("Department_"):
            dvec.append(1.0 if col == f"Department_{department}" else 0.0)
        elif col.startswith("Gender_"):
            dvec.append(1.0 if col == f"Gender_{gender}" else 0.0)
        else:
            dvec.append(0.0)
    vec = np.concatenate([num_row_scaled, np.array(dvec)]).reshape(1, -1)
    cluster = int(FINAL_KM.predict(vec)[0])

    row = PROFILE[PROFILE["Cluster"] == cluster].iloc[0]
    label = CLUSTER_LABELS[cluster]
    rate = row["Attrition_Rate"]
    if rate >= 18:
        risk, emoji = "HIGH", "🔴"
    elif rate >= 10:
        risk, emoji = "MODERATE", "🟠"
    else:
        risk, emoji = "LOW", "🟢"

    delta = round(rate - OVERALL_ATTR, 1)
    dsign = "above" if delta >= 0 else "below"
    md = (
        f"## {emoji} Assigned Segment: Cluster {cluster} — {label}\n\n"
        f"**Segment attrition rate: {rate}%**  ·  Risk level: **{risk}**  "
        f"({abs(delta)} pts {dsign} the {OVERALL_ATTR}% company average)\n\n"
        f"This employee most closely matches **{int(row['Employees'])}** current "
        f"employees in this segment.\n\n"
        f"### Typical profile of this segment\n"
        f"| Attribute | Segment average |\n|---|---|\n"
        f"| Age | {row['Age']} yrs |\n"
        f"| Monthly income | ${int(row['MonthlyIncome']):,} |\n"
        f"| Job level | {row['JobLevel']} |\n"
        f"| Total working years | {row['TotalWorkingYears']} |\n"
        f"| Years at IBM | {row['YearsAtCompany']} |\n"
        f"| Years in current role | {row['YearsInCurrentRole']} |\n"
        f"| Years with manager | {row['YearsWithCurrManager']} |\n"
        f"| Job satisfaction (1-4) | {row['JobSatisfaction']} |\n"
        f"| Work-life balance (1-4) | {row['WorkLifeBalance']} |\n\n"
        f"> _Note: the simulator infers which existing employee segment this case "
        f"belongs to — it does not predict an individual outcome. Use the segment "
        f"attrition rate to prioritise retention attention._"
    )
    return md

# ---------------------------------------------------------------------
# 8. INTERPRETATION TEXT
# ---------------------------------------------------------------------
def segment_narratives():
    p = PROFILE
    out = ["## Discovered Employee Segments\n"]
    for _, r in p.iterrows():
        c = int(r["Cluster"])
        out.append(
            f"### Cluster {c} — {CLUSTER_LABELS[c]}  ·  Attrition {r['Attrition_Rate']}%  "
            f"({int(r['Employees'])} employees)\n"
            f"Average age **{r['Age']}**, job level **{r['JobLevel']}**, monthly income "
            f"**${int(r['MonthlyIncome']):,}**, **{r['YearsAtCompany']}** years at IBM "
            f"(**{r['TotalWorkingYears']}** total working years), job satisfaction "
            f"**{r['JobSatisfaction']}/4**, work-life balance **{r['WorkLifeBalance']}/4**, "
            f"**{r['Female_%']}%** female, mostly **{r['Top_Dept']}**.\n"
        )
    return "\n".join(out)

# ---------------------------------------------------------------------
# 9. GRADIO INTERFACE
# ---------------------------------------------------------------------
INTRO = f"""
# IBM HR Attrition — Employee Segmentation & Retention Intelligence
**Prepared for Dr. Sarah Chen, CHRO — HR Analytics Division**

This application uses **K-Means clustering** to discover natural employee segments
from {len(df):,} IBM employee records and characterises each segment by its
demographic, job, seniority, satisfaction and **attrition** profile. It moves HR
from a reactive *"who left?"* view to a proactive *"what kinds of employees are at
risk?"* strategy. Attrition is **not** used to build the clusters — it is measured
afterwards to profile each segment.
"""

with gr.Blocks(title="IBM HR Attrition Segmentation", theme=gr.themes.Soft()) as demo:
    gr.Markdown(INTRO)

    with gr.Tab("① Overview & KPIs"):
        gr.Markdown(kpi_markdown())
        with gr.Row():
            gr.Plot(fig_attrition_by_cluster())
            gr.Plot(fig_size_by_cluster())
        gr.Markdown("### Segment profile table")
        gr.Dataframe(profile_display_table(), wrap=True)

    with gr.Tab("② Model Evaluation (Elbow & Silhouette)"):
        gr.Markdown(
            f"K-Means was evaluated for **k = 2…10**. The **Elbow** curve bends at "
            f"**k = {OPTIMAL_K}** (diminishing WCSS reduction beyond it) and this k is a "
            f"local **Silhouette** maximum (**{_sil[OPTIMAL_K-2]:.3f}**). k = 2 scores "
            f"marginally higher on silhouette but only separates senior vs. junior staff, "
            f"which is too coarse for targeted retention action. **k = {OPTIMAL_K}** balances "
            f"cluster separation with four business-actionable, well-differentiated segments."
        )
        gr.Plot(fig_eval())
        eval_tbl = pd.DataFrame({"k": K_RANGE,
                                 "Inertia (WCSS)": [round(v, 1) for v in _inertia],
                                 "Silhouette": [round(v, 3) for v in _sil]})
        gr.Dataframe(eval_tbl, wrap=True)

    with gr.Tab("③ Segment Profiles"):
        gr.Markdown(segment_narratives())
        gr.Plot(fig_profile_heatmap())

    with gr.Tab("④ Scenario Simulator"):
        gr.Markdown(
            "Enter a hypothetical employee's characteristics to identify which "
            "**segment** they most resemble and that segment's observed attrition rate. "
            "_Example: a recently-promoted junior analyst working long hours with low "
            "satisfaction._ This infers segment membership; it does not predict an "
            "individual outcome."
        )
        with gr.Row():
            with gr.Column():
                age = gr.Slider(18, 60, value=29, step=1, label="Age")
                department = gr.Dropdown(DEPARTMENTS, value="Sales", label="Department")
                gender = gr.Dropdown(GENDERS, value="Male", label="Gender")
                education = gr.Slider(1, 5, value=3, step=1,
                                      label="Education (1=Below College … 5=Doctor)")
                job_level = gr.Slider(1, 5, value=1, step=1,
                                      label="Job Level (1=Entry … 5=Executive)")
                job_satisfaction = gr.Slider(1, 4, value=1, step=1,
                                             label="Job Satisfaction (1=Low … 4=Very High)")
            with gr.Column():
                monthly_income = gr.Slider(1000, 20000, value=3200, step=100,
                                           label="Monthly Income (USD)")
                total_working_years = gr.Slider(0, 40, value=4, step=1, label="Total Working Years")
                work_life_balance = gr.Slider(1, 4, value=1, step=1,
                                              label="Work-Life Balance (1=Bad … 4=Best)")
                years_at_company = gr.Slider(0, 40, value=2, step=1, label="Years at IBM")
                years_in_role = gr.Slider(0, 18, value=1, step=1, label="Years in Current Role")
                years_with_manager = gr.Slider(0, 17, value=1, step=1, label="Years with Current Manager")
        btn = gr.Button("Assign to segment", variant="primary")
        result = gr.Markdown()
        btn.click(
            simulate,
            inputs=[age, department, education, gender, job_level, job_satisfaction,
                    monthly_income, total_working_years, work_life_balance,
                    years_at_company, years_in_role, years_with_manager],
            outputs=result,
        )

    with gr.Tab("⑤ About / Method"):
        gr.Markdown(f"""
### Method summary
**Problem** — IBM lacks a proactive, data-driven way to identify which kinds of
employees are most at risk of leaving. **Data** — {len(df):,} employee records, 12
feature variables plus the Attrition outcome. **Insights** — K-Means reveals
{OPTIMAL_K} segments with attrition ranging from {PROFILE['Attrition_Rate'].min()}% to
{PROFILE['Attrition_Rate'].max()}%. **Deployment** — interactive Gradio app on a public
Hugging Face Space.

### Preprocessing
- **Nominal** variables (Department, Gender) → one-hot encoded.
- **Ordinal** variables (Education, JobLevel, JobSatisfaction, WorkLifeBalance) → kept
  as ordered integers and standardized.
- **Continuous** variables (Age, MonthlyIncome, TotalWorkingYears, YearsAtCompany,
  YearsInCurrentRole, YearsWithCurrManager) → standardized to mean 0 / variance 1 with
  `StandardScaler` so no single scale dominates the Euclidean distance.
- **Attrition** is excluded from the clustering features and used only to profile
  each discovered segment.

### Model
`KMeans(n_clusters={OPTIMAL_K}, n_init=10, random_state=42)` on the standardized feature
matrix. Optimal k chosen from the Elbow Method and Silhouette Score.
""")

if __name__ == "__main__":
    demo.launch()
