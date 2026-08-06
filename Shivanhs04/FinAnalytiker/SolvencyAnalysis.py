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
# Helper Functions
# --------------------------------------------------------

def safe_float(value):
    """
    Converts values into float while handling
    None, NaN and invalid strings.
    """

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
    """
    Safe division.
    """

    a = safe_float(a)
    b = safe_float(b)

    if pd.isna(a):
        return np.nan

    if pd.isna(b):
        return np.nan

    if b == 0:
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
# Validation
# --------------------------------------------------------

def validate_cleaned_data(cleaned_data):
    """
    Checks for required solvency fields.
    Returns a list of missing field names.
    """

    required = [
        "total_assets",
        "total_liabilities",
        "total_equity",
        "long_term_debt",
        "ebit",
        "interest_expense",
        "operating_cash_flow"
    ]

    missing = []

    for field in required:
        value = cleaned_data.get(field)

        if value is None:
            missing.append(field)
            continue

        if isinstance(value, str):
            if value.strip() == "":
                missing.append(field)
                continue

        if pd.isna(safe_float(value)):
            missing.append(field)

    return missing


# --------------------------------------------------------
# Ratio Helpers
# --------------------------------------------------------

def choose_ratio(extracted_ratio, calculated_ratio):
    """
    Always prefer the ratio extracted from the
    Financial Ratios PDF.

    Only calculate it if it was not extracted.
    """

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
    logging.info("SOLVENCY DATA RECEIVED")
    logging.info("=" * 70)

    for key in sorted(cleaned_data.keys()):
        logging.info(
            f"{key:<30} : {cleaned_data[key]}"
        )

    logging.info("=" * 70)

    logging.info("")


# --------------------------------------------------------
# Main Analysis Function
# --------------------------------------------------------

def run_analysis(cleaned_data: dict) -> str:

    log_dataset(cleaned_data)

    missing_fields = validate_cleaned_data(cleaned_data)

    if missing_fields:
        logging.warning(
            f"Missing fields detected: {', '.join(missing_fields)}"
        )

    data = pd.Series(cleaned_data)

    # ----------------------------------------------------
    # Core Financial Values
    # ----------------------------------------------------

    total_assets = safe_float(data.get("total_assets"))
    total_liabilities = safe_float(data.get("total_liabilities"))
    total_equity = safe_float(data.get("total_equity"))
    long_term_debt = safe_float(data.get("long_term_debt"))
    ebit = safe_float(data.get("ebit"))
    interest_expense = safe_float(data.get("interest_expense"))
    operating_cash_flow = safe_float(data.get("operating_cash_flow"))

    # ----------------------------------------------------
    # Extracted Ratios (from Financial Ratios PDF)
    # ----------------------------------------------------

    extracted_debt_to_equity = safe_float(data.get("debt_to_equity"))
    extracted_debt_ratio = safe_float(data.get("debt_ratio"))
    extracted_interest_coverage = safe_float(data.get("interest_coverage"))
    extracted_cash_flow_to_debt = safe_float(data.get("cash_flow_to_debt"))
    extracted_equity_ratio = safe_float(data.get("equity_ratio"))
    extracted_financial_leverage = safe_float(data.get("financial_leverage"))

    # ----------------------------------------------------
    # Calculated Ratios
    # ----------------------------------------------------

    # Debt-to-Equity = Total Liabilities / Total Equity [1]
    calc_debt_to_equity = safe_div(total_liabilities, total_equity)

    # Debt Ratio = Total Liabilities / Total Assets [2]
    calc_debt_ratio = safe_div(total_liabilities, total_assets)

    # Equity Ratio = Total Equity / Total Assets [3]
    calc_equity_ratio = safe_div(total_equity, total_assets)

    # Interest Coverage Ratio = EBIT / Interest Expense [4]
    calc_interest_coverage = safe_div(ebit, interest_expense)

    # Cash Flow to Debt Ratio = Operating Cash Flow / Total Liabilities [5]
    calc_cash_flow_to_debt = safe_div(operating_cash_flow, total_liabilities)

    # Long-term Debt to Equity = Long-term Debt / Total Equity [6]
    calc_long_term_debt_to_equity = safe_div(long_term_debt, total_equity)

    # Financial Leverage = Total Assets / Total Equity [7]
    calc_financial_leverage = safe_div(total_assets, total_equity)

    # ----------------------------------------------------
    # Prioritize Extracted Ratios
    # ----------------------------------------------------

    debt_to_equity = choose_ratio(extracted_debt_to_equity, calc_debt_to_equity)
    debt_ratio = choose_ratio(extracted_debt_ratio, calc_debt_ratio)
    equity_ratio = choose_ratio(extracted_equity_ratio, calc_equity_ratio)
    interest_coverage = choose_ratio(extracted_interest_coverage, calc_interest_coverage)
    cash_flow_to_debt = choose_ratio(extracted_cash_flow_to_debt, calc_cash_flow_to_debt)
    financial_leverage = choose_ratio(extracted_financial_leverage, calc_financial_leverage)

    # ----------------------------------------------------
    # Derived Metrics
    # ----------------------------------------------------

    # Net Debt = Total Liabilities - Cash (if cash data provided, else skip)
    # For simplicity we keep the core ratios.

    # ----------------------------------------------------
    # Build Report
    # ----------------------------------------------------

    report = []

    report.append("=" * 80)
    report.append("COMPREHENSIVE SOLVENCY ANALYSIS REPORT")
    report.append("=" * 80)

    report.append(
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )

    report.append("")

    report.append("--- SOLVENCY RATIOS ---")

    report.append(f"Debt-to-Equity Ratio: {ratio(debt_to_equity)}")
    report.append(f"Debt Ratio: {ratio(debt_ratio)}")
    report.append(f"Equity Ratio: {ratio(equity_ratio)}")
    report.append(f"Interest Coverage Ratio: {ratio(interest_coverage)}")
    report.append(f"Cash Flow to Debt Ratio: {ratio(cash_flow_to_debt)}")
    report.append(f"Financial Leverage: {ratio(financial_leverage)}")

    report.append("")

    report.append("--- BALANCE SHEET EXTRACTS ---")

    report.append(f"Total Assets: {money(total_assets)}")
    report.append(f"Total Liabilities: {money(total_liabilities)}")
    report.append(f"Total Equity: {money(total_equity)}")
    report.append(f"Long-Term Debt: {money(long_term_debt)}")

    report.append("")

    report.append("--- INCOME & CASH FLOW EXTRACTS ---")

    report.append(f"EBIT: {money(ebit)}")
    report.append(f"Interest Expense: {money(interest_expense)}")
    report.append(f"Operating Cash Flow: {money(operating_cash_flow)}")

    report.append("")

    # ----------------------------------------------------
    # AI Commentary
    # ----------------------------------------------------

    commentary = generate_narrative(cleaned_data)

    report.append("--- ANALYST COMMENTARY ---")
    report.append(commentary)
    report.append("")

    # ----------------------------------------------------
    # Overall Solvency Health Score
    # ----------------------------------------------------

    score = 0

    # Debt-to-Equity: lower is better; <1.0 ideal [8]
    if not pd.isna(debt_to_equity):
        if debt_to_equity <= 1.0:
            score += 2
        elif debt_to_equity <= 2.0:
            score += 1

    # Debt Ratio: <0.5 is conservative [9]
    if not pd.isna(debt_ratio):
        if debt_ratio <= 0.5:
            score += 2
        elif debt_ratio <= 0.7:
            score += 1

    # Interest Coverage: >3.0 strong [10]
    if not pd.isna(interest_coverage):
        if interest_coverage >= 3.0:
            score += 2
        elif interest_coverage >= 1.5:
            score += 1

    # Cash Flow to Debt: >0.2 comfortable [11]
    if not pd.isna(cash_flow_to_debt):
        if cash_flow_to_debt >= 0.3:
            score += 2
        elif cash_flow_to_debt >= 0.15:
            score += 1

    # Long-term Debt to Equity (additional check)
    if not pd.isna(calc_long_term_debt_to_equity):
        if calc_long_term_debt_to_equity <= 1.0:
            score += 1

    max_score = 9  # 2+2+2+2+1

    if score >= 8:
        health = "Excellent"
    elif score >= 6:
        health = "Good"
    elif score >= 4:
        health = "Fair"
    else:
        health = "Poor"

    report.append(f"Overall Solvency Health : {health}")
    report.append(f"Health Score : {score}/{max_score}")

    report_text = "\n".join(report)

    # ----------------------------------------------------
    # Upload Report
    # ----------------------------------------------------

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"solvency_report_{timestamp}.txt"

    try:
        supabase.storage.from_(
            "solvency-analysis-report"
        ).upload(
            filename,
            report_text.encode("utf-8"),
            {
                "content-type": "text/plain"
            }
        )
        logging.info("Report uploaded successfully.")
    except Exception as e:
        logging.warning(f"Upload failed : {e}")

    return report_text


# --------------------------------------------------------
# AI Commentary
# --------------------------------------------------------

def generate_narrative(cleaned_data):

    prompt = f"""
You are a senior Chartered Financial Analyst.

Below is structured financial data extracted from a company's financial statements.

{cleaned_data}

Write a professional solvency (long-term financial health) analysis.

The report should contain:

1. Overall solvency position
2. Debt-to-equity analysis (leverage and risk)
3. Debt ratio and equity ratio interpretation
4. Interest coverage ability
5. Cash flow coverage of debt
6. Strengths in solvency management
7. Weaknesses or warning signs
8. Recommendations for improving long-term stability

Limit the response to about 300 words.
"""

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            temperature=0.2,
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logging.warning(f"Groq Error : {e}")
        return "AI commentary unavailable."