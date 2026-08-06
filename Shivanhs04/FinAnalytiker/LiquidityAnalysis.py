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

    required = [

        "current_assets",
        "current_liabilities",
        "cash_and_cash_equivalents",
        "short_term_investments",
        "accounts_receivable",
        "inventory"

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
    logging.info("LIQUIDITY DATA RECEIVED")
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

    current_assets = safe_float(
        data.get("current_assets")
    )

    current_liabilities = safe_float(
        data.get("current_liabilities")
    )

    cash_and_cash_equivalents = safe_float(
        data.get("cash_and_cash_equivalents")
    )

    short_term_investments = safe_float(
        data.get("short_term_investments")
    )

    accounts_receivable = safe_float(
        data.get("accounts_receivable")
    )

    inventory = safe_float(
        data.get("inventory")
    )

    # ----------------------------------------------------
    # Extracted Ratios (from Financial Ratios PDF)
    # ----------------------------------------------------

    extracted_current_ratio = safe_float(
        data.get("current_ratio")
    )

    extracted_quick_ratio = safe_float(
        data.get("quick_ratio")
    )

    extracted_cash_ratio = safe_float(
        data.get("cash_ratio")
    )

    # ----------------------------------------------------
    # Calculated Ratios
    # ----------------------------------------------------

    # Current Ratio = Current Assets / Current Liabilities[reference:0][reference:1]
    calc_current_ratio = safe_div(
        current_assets,
        current_liabilities
    )

    # Quick Ratio (Acid-Test) = (Cash + Short-Term Investments + Accounts Receivable) / Current Liabilities[reference:2][reference:3]
    # Alternative: (Current Assets - Inventory) / Current Liabilities[reference:4]
    quick_assets = (
        cash_and_cash_equivalents +
        short_term_investments +
        accounts_receivable
    )

    calc_quick_ratio = safe_div(
        quick_assets,
        current_liabilities
    )

    # Cash Ratio = (Cash + Cash Equivalents + Short-Term Investments) / Current Liabilities[reference:5][reference:6]
    cash_assets = (
        cash_and_cash_equivalents +
        short_term_investments
    )

    calc_cash_ratio = safe_div(
        cash_assets,
        current_liabilities
    )

    # ----------------------------------------------------
    # Working Capital (Derived Metric)
    # ----------------------------------------------------

    working_capital = (
        current_assets - current_liabilities
    )

    # ----------------------------------------------------
    # Prioritize Extracted Ratios
    # ----------------------------------------------------

    current_ratio = choose_ratio(
        extracted_current_ratio,
        calc_current_ratio
    )

    quick_ratio = choose_ratio(
        extracted_quick_ratio,
        calc_quick_ratio
    )

    cash_ratio = choose_ratio(
        extracted_cash_ratio,
        calc_cash_ratio
    )

    # ----------------------------------------------------
    # Build Report
    # ----------------------------------------------------

    report = []

    report.append("=" * 80)
    report.append(
        "COMPREHENSIVE LIQUIDITY ANALYSIS REPORT"
    )
    report.append("=" * 80)

    report.append(
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )

    report.append("")

    report.append(
        "--- LIQUIDITY RATIOS ---"
    )

    report.append(
        f"Current Ratio: {ratio(current_ratio)}"
    )

    report.append(
        f"Quick Ratio (Acid-Test): {ratio(quick_ratio)}"
    )

    report.append(
        f"Cash Ratio: {ratio(cash_ratio)}"
    )

    report.append("")

    report.append(
        "--- WORKING CAPITAL ---"
    )

    report.append(
        f"Working Capital: {money(working_capital)}"
    )

    report.append("")

    report.append(
        "--- BALANCE SHEET EXTRACTS ---"
    )

    report.append(
        f"Current Assets: {money(current_assets)}"
    )

    report.append(
        f"Current Liabilities: {money(current_liabilities)}"
    )

    report.append(
        f"Cash & Cash Equivalents: {money(cash_and_cash_equivalents)}"
    )

    report.append(
        f"Short-Term Investments: {money(short_term_investments)}"
    )

    report.append(
        f"Accounts Receivable: {money(accounts_receivable)}"
    )

    report.append(
        f"Inventory: {money(inventory)}"
    )

    report.append("")

    # ----------------------------------------------------
    # AI Commentary
    # ----------------------------------------------------

    commentary = generate_narrative(
        cleaned_data
    )

    report.append(
        "--- ANALYST COMMENTARY ---"
    )

    report.append(commentary)

    report.append("")

    # ----------------------------------------------------
    # Overall Liquidity Health Score
    # ----------------------------------------------------

    score = 0

    # Current Ratio: healthy range is 1.5 to 2.0[reference:7]
    if not pd.isna(current_ratio):

        if current_ratio >= 2.0:
            score += 2
        elif current_ratio >= 1.5:
            score += 1

    # Quick Ratio: ideal is 1.0 or higher[reference:8]
    if not pd.isna(quick_ratio):

        if quick_ratio >= 1.5:
            score += 2
        elif quick_ratio >= 1.0:
            score += 1

    # Cash Ratio: higher is better for worst-case scenarios
    if not pd.isna(cash_ratio):

        if cash_ratio >= 0.5:
            score += 2
        elif cash_ratio >= 0.3:
            score += 1

    # Working Capital: positive is good
    if not pd.isna(working_capital):

        if working_capital > 0:
            score += 1

    # Current Ratio > Quick Ratio > Cash Ratio (proper hierarchy)
    if (
        not pd.isna(current_ratio) and
        not pd.isna(quick_ratio) and
        not pd.isna(cash_ratio)
    ):

        if current_ratio >= quick_ratio >= cash_ratio:
            score += 1

    if score >= 8:

        health = "Excellent"

    elif score >= 6:

        health = "Good"

    elif score >= 4:

        health = "Fair"

    else:

        health = "Poor"

    report.append(
        f"Overall Liquidity Health : {health}"
    )

    report.append(
        f"Health Score : {score}/8"
    )

    report_text = "\n".join(report)

    # ----------------------------------------------------
    # Upload Report
    # ----------------------------------------------------

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    filename = (
        f"liquidity_report_{timestamp}.txt"
    )

    try:

        supabase.storage.from_(
            "liquidity-analysis-report"
        ).upload(

            filename,

            report_text.encode("utf-8"),

            {
                "content-type":
                "text/plain"
            }

        )

        logging.info(
            "Report uploaded successfully."
        )

    except Exception as e:

        logging.warning(
            f"Upload failed : {e}"
        )

    return report_text


# --------------------------------------------------------
# AI Commentary
# --------------------------------------------------------

def generate_narrative(
    cleaned_data
):

    prompt = f"""
You are a senior Chartered Financial Analyst.

Below is structured financial data extracted from a company's financial statements.

{cleaned_data}

Write a professional liquidity analysis.

The report should contain:

1. Overall liquidity position
2. Current ratio analysis (ability to cover short-term obligations)
3. Quick ratio analysis (ability to cover obligations without selling inventory)
4. Cash ratio analysis (ability to cover obligations with only cash)
5. Working capital assessment
6. Strengths in liquidity management
7. Weaknesses or red flags
8. Recommendations for improvement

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

        logging.warning(
            f"Groq Error : {e}"
        )

        return (
            "AI commentary unavailable."
        )