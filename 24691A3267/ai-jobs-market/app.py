import gradio as gr
import pandas as pd
import joblib

# Load trained model
model = joblib.load("model.pkl")

# Load dataset
df = pd.read_excel("ai_jobs_market_2025_2026.csv.xlsx")

# Dropdown values
job_titles = sorted(df["job_title"].dropna().unique().tolist())
job_categories = sorted(df["job_category"].dropna().unique().tolist())
experience_levels = sorted(df["experience_level"].dropna().unique().tolist())
education_levels = sorted(df["education_required"].dropna().unique().tolist())
cities = sorted(df["city"].dropna().unique().tolist())
countries = sorted(df["country"].dropna().unique().tolist())
remote_options = sorted(df["remote_work"].dropna().unique().tolist())
company_sizes = sorted(df["company_size"].dropna().unique().tolist())
industries = sorted(df["industry"].dropna().unique().tolist())
salary_tiers = sorted(df["salary_tier"].dropna().unique().tolist())


def predict_salary(
    job_title,
    job_category,
    experience_level,
    years_of_experience,
    education_required,
    city,
    country,
    remote_work,
    company_size,
    industry,
    required_skills,
    salary_min_usd,
    salary_max_usd,
    ai_salary_premium_pct,
    demand_score,
    demand_growth_yoy_pct,
    benefits_score_10,
    posting_year,
    posting_month,
    is_senior,
    is_remote_friendly,
    is_llm_role,
    salary_tier,
):

    data = pd.DataFrame({
        "job_title":[job_title],
        "job_category":[job_category],
        "experience_level":[experience_level],
        "years_of_experience":[years_of_experience],
        "education_required":[education_required],
        "city":[city],
        "country":[country],
        "remote_work":[remote_work],
        "company_size":[company_size],
        "industry":[industry],
        "required_skills":[required_skills],
        "salary_min_usd":[salary_min_usd],
        "salary_max_usd":[salary_max_usd],
        "ai_salary_premium_pct":[ai_salary_premium_pct],
        "demand_score":[demand_score],
        "demand_growth_yoy_pct":[demand_growth_yoy_pct],
        "benefits_score_10":[benefits_score_10],
        "posting_year":[posting_year],
        "posting_month":[posting_month],
        "is_senior":[is_senior],
        "is_remote_friendly":[is_remote_friendly],
        "is_llm_role":[is_llm_role],
        "salary_tier":[salary_tier]
    })

    prediction = model.predict(data)[0]

    return f"Predicted Annual Salary: ${prediction:,.2f}"

interface = gr.Interface(
    fn=predict_salary,
    inputs=[
        gr.Dropdown(job_titles, label="Job Title"),
        gr.Dropdown(job_categories, label="Job Category"),
        gr.Dropdown(experience_levels, label="Experience Level"),
        gr.Number(label="Years of Experience", value=3),
        gr.Dropdown(education_levels, label="Education Required"),
        gr.Dropdown(cities, label="City"),
        gr.Dropdown(countries, label="Country"),
        gr.Dropdown(remote_options, label="Remote Work"),
        gr.Dropdown(company_sizes, label="Company Size"),
        gr.Dropdown(industries, label="Industry"),
        gr.Textbox(label="Required Skills"),
        gr.Number(label="Minimum Salary", value=50000),
        gr.Number(label="Maximum Salary", value=100000),
        gr.Number(label="AI Salary Premium %", value=20),
        gr.Number(label="Demand Score", value=80),
        gr.Number(label="Demand Growth %", value=15),
        gr.Number(label="Benefits Score", value=8),
        gr.Number(label="Posting Year", value=2025),
        gr.Number(label="Posting Month", value=1),
        gr.Checkbox(label="Senior Role"),
        gr.Checkbox(label="Remote Friendly"),
        gr.Checkbox(label="LLM Role"),
        gr.Dropdown(salary_tiers, label="Salary Tier")
    ],
    outputs=gr.Textbox(label="Predicted Annual Salary"),
    title="AI Jobs Market Salary Predictor",
    description="Predict annual salary using the trained machine learning model."
)

if __name__ == "__main__":
    interface.launch()