import os
import logging
from datetime import datetime

import numpy as np
import pandas as pd

from dotenv import load_dotenv
from groq import Groq
from supabase import create_client, Client

# --------------------------------------------------------
# Environment
# --------------------------------------------------------

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s - %(message)s"
)

# --------------------------------------------------------
# Supabase
# --------------------------------------------------------

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_ANON_KEY")

if not SUPABASE_URL:
    raise ValueError("SUPABASE_URL not found.")

if not SUPABASE_KEY:
    raise ValueError("SUPABASE_ANON_KEY not found.")

supabase: Client = create_client(
    SUPABASE_URL,
    SUPABASE_KEY
)

# --------------------------------------------------------
# Groq
# --------------------------------------------------------

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY not found.")

client = Groq(
    api_key=GROQ_API_KEY
)

# --------------------------------------------------------
# Helper Functions (unchanged)
# --------------------------------------------------------

def safe_float(value):
    if value is None:
        return np.nan
    if isinstance(value, (int, float)):
        return float(value)
    try:
        value = str(value)
        value = value.replace(",", "")
        value = value.replace("%", "")
        value = value.strip()
        if value == "":
            return np.nan
        return float(value)
    except:
        return np.nan

def safe_div(a, b):
    a = safe_float(a)
    b = safe_float(b)
    if pd.isna(a) or pd.isna(b) or b == 0:
        return np.nan
    return a / b

def percentage(value):
    if pd.isna(value):
        return "N/A"
    return f"{value:.2f}%"

def ratio(value):
    if pd.isna(value):
        return "N/A"
    return f"{value:.2f}x"

def money(value):
    if pd.isna(value):
        return "N/A"
    return f"{value:,.2f}"

# --------------------------------------------------------
# Validation – only income statement fields
# --------------------------------------------------------

def validate_cleaned_data(cleaned_data):
    required = [
        "revenue",
        "cogs",
        "gross_profit",
        "operating_expenses",
        "operating_income",
        "interest_expense",
        "tax",
        "net_profit"
    ]
    missing = []
    for field in required:
        value = cleaned_data.get(field)
        if value is None:
            missing.append(field)
            continue
        if isinstance(value, str) and value.strip() == "":
            missing.append(field)
            continue
        if pd.isna(safe_float(value)):
            missing.append(field)
    return missing

# --------------------------------------------------------
# Ratio Helper (still used for extracted margins)
# --------------------------------------------------------

def choose_ratio(extracted_ratio, calculated_ratio):
    extracted_ratio = safe_float(extracted_ratio)
    if not pd.isna(extracted_ratio):
        return extracted_ratio
    return calculated_ratio

# --------------------------------------------------------
# Logging
# --------------------------------------------------------

def log_dataset(cleaned_data):
    logging.info("")
    logging.info("=" * 70)
    logging.info("PROFITABILITY DATA RECEIVED")
    logging.info("=" * 70)
    for key in sorted(cleaned_data.keys()):
        logging.info(f"{key:<30} : {cleaned_data[key]}")
    logging.info("=" * 70)
    logging.info("")

# --------------------------------------------------------
# Main Analysis Function – PROFITABILITY ONLY
# --------------------------------------------------------

def run_analysis(cleaned_data: dict) -> str:
    log_dataset(cleaned_data)

    missing_fields = validate_cleaned_data(cleaned_data)
    if missing_fields:
        logging.warning(f"Missing fields detected: {', '.join(missing_fields)}")

    data = pd.Series(cleaned_data)

    # ----------------------------------------------------
    # Income Statement Values
    # ----------------------------------------------------
    revenue = safe_float(data.get("revenue"))
    cogs = safe_float(data.get("cogs"))
    gross_profit = safe_float(data.get("gross_profit"))
    operating_expenses = safe_float(data.get("operating_expenses"))
    operating_income = safe_float(data.get("operating_income"))
    interest_expense = safe_float(data.get("interest_expense"))
    tax = safe_float(data.get("tax"))
    net_profit = safe_float(data.get("net_profit"))

    # Derive any missing values
    if pd.isna(gross_profit) and not pd.isna(revenue) and not pd.isna(cogs):
        gross_profit = revenue - cogs
    if pd.isna(operating_income) and not pd.isna(gross_profit) and not pd.isna(operating_expenses):
        operating_income = gross_profit - operating_expenses
    profit_before_tax = operating_income - interest_expense if not pd.isna(operating_income) and not pd.isna(interest_expense) else np.nan
    if pd.isna(net_profit) and not pd.isna(profit_before_tax) and not pd.isna(tax):
        net_profit = profit_before_tax - tax

    # ----------------------------------------------------
    # Extracted Margins (if available)
    # ----------------------------------------------------
    extracted_gross_margin = safe_float(data.get("gross_margin"))
    extracted_operating_margin = safe_float(data.get("operating_margin"))
    extracted_net_margin = safe_float(data.get("net_margin"))

    # ----------------------------------------------------
    # Calculated Profitability Ratios
    # ----------------------------------------------------
    calc_gross_margin = safe_div(gross_profit, revenue) * 100
    calc_operating_margin = safe_div(operating_income, revenue) * 100
    calc_net_margin = safe_div(net_profit, revenue) * 100

    # Use extracted if available, otherwise calculated
    gross_margin = choose_ratio(extracted_gross_margin, calc_gross_margin)
    operating_margin = choose_ratio(extracted_operating_margin, calc_operating_margin)
    net_margin = choose_ratio(extracted_net_margin, calc_net_margin)

    # ----------------------------------------------------
    # Cost Structure Analysis
    # ----------------------------------------------------
    cogs_ratio = safe_div(cogs, revenue) * 100
    opex_ratio = safe_div(operating_expenses, revenue) * 100
    interest_burden = safe_div(interest_expense, operating_income) * 100
    effective_tax_rate = safe_div(tax, profit_before_tax) * 100

    # ----------------------------------------------------
    # Build Report (Profitability Only)
    # ----------------------------------------------------
    report = []
    report.append("=" * 80)
    report.append("PROFITABILITY ANALYSIS REPORT")
    report.append("=" * 80)
    report.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append("")

    report.append("--- INCOME STATEMENT SUMMARY ---")
    report.append(f"Revenue:               {money(revenue)}")
    report.append(f"Cost of Goods Sold:    {money(cogs)}")
    report.append(f"Gross Profit:          {money(gross_profit)}")
    report.append(f"Operating Expenses:    {money(operating_expenses)}")
    report.append(f"Operating Income (EBIT): {money(operating_income)}")
    report.append(f"Interest Expense:      {money(interest_expense)}")
    report.append(f"Profit Before Tax:     {money(profit_before_tax)}")
    report.append(f"Income Tax Expense:    {money(tax)}")
    report.append(f"Net Income:            {money(net_profit)}")
    report.append("")

    report.append("--- PROFITABILITY RATIOS ---")
    report.append(f"Gross Profit Margin:   {percentage(gross_margin)}")
    report.append(f"Operating Margin:      {percentage(operating_margin)}")
    report.append(f"Net Profit Margin:     {percentage(net_margin)}")
    report.append("")

    report.append("--- COST STRUCTURE ANALYSIS ---")
    report.append(f"COGS Ratio:            {percentage(cogs_ratio)}")
    report.append(f"Operating Expense Ratio: {percentage(opex_ratio)}")
    report.append(f"Interest Burden:       {percentage(interest_burden)}")
    report.append(f"Effective Tax Rate:    {percentage(effective_tax_rate)}")
    report.append("")

    # ----------------------------------------------------
    # AI Commentary (profitability focused)
    # ----------------------------------------------------
    commentary = generate_narrative(cleaned_data)
    report.append("--- ANALYST COMMENTARY ---")
    report.append(commentary)
    report.append("")

    report_text = "\n".join(report)

    # ----------------------------------------------------
    # Upload Report (unchanged)
    # ----------------------------------------------------
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"profitability_report_{timestamp}.txt"
    try:
        supabase.storage.from_("probaility-analysis-report").upload(
            filename,
            report_text.encode("utf-8"),
            {"content-type": "text/plain"}
        )
        logging.info("Report uploaded successfully.")
    except Exception as e:
        logging.warning(f"Upload failed: {e}")

    return report_text

# --------------------------------------------------------
# AI Commentary – profitability only
# --------------------------------------------------------
def generate_narrative(cleaned_data):
    prompt = f"""
You are a senior Chartered Financial Analyst. Focus exclusively on profitability.

Below is structured financial data extracted from a company's income statement.

{cleaned_data}

Write a professional analysis covering:
1. Gross Profit Margin – what it indicates about pricing power and production efficiency.
2. Operating Margin – effectiveness of cost control after operating expenses.
3. Net Profit Margin – final bottom‑line profitability.
4. Cost structure insights (COGS ratio, operating expense ratio, interest burden, effective tax rate).
5. Strengths and weaknesses of the current profitability profile.
6. A brief forward‑looking observation.

Limit the response to about 250 words.
"""
    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            temperature=0.2,
            messages=[{"role": "user", "content": prompt}]
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logging.warning(f"Groq Error: {e}")
        return "AI commentary unavailable."