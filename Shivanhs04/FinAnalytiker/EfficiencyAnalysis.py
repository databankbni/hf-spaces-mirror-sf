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
# Helper Functions (Reused from LiquidityAnalysis)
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


def ratio(value):
    """
    Format a ratio as a string with 'x' suffix.
    """
    if pd.isna(value):
        return "N/A"
    return f"{value:.2f}x"


def money(value):
    """
    Format a number as currency.
    """
    if pd.isna(value):
        return "N/A"
    return f"{value:,.2f}"


# --------------------------------------------------------
# Validation
# --------------------------------------------------------

def validate_cleaned_data(cleaned_data):
    """
    Validates that all necessary fields for efficiency analysis are present.
    """
    required = [
        # From Income Statement
        "revenue",  # 营业收入
        "cost_of_goods_sold",  # 营业成本

        # From Balance Sheet
        "total_assets",  # 总资产
        "fixed_assets",  # 固定资产 (Net Fixed Assets)
        "current_assets",  # 流动资产
        "current_liabilities",  # 流动负债
        "accounts_receivable",  # 应收账款
        "inventory",  # 存货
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
    Always prefer the ratio extracted from the Financial Ratios PDF.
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
    logging.info("EFFICIENCY DATA RECEIVED")
    logging.info("=" * 70)
    for key in sorted(cleaned_data.keys()):
        logging.info(f"{key:<30} : {cleaned_data[key]}")
    logging.info("=" * 70)
    logging.info("")


# --------------------------------------------------------
# Main Analysis Function
# --------------------------------------------------------

def run_analysis(cleaned_data: dict) -> str:
    """
    Main function to run the efficiency analysis.
    """
    log_dataset(cleaned_data)

    missing_fields = validate_cleaned_data(cleaned_data)
    if missing_fields:
        logging.warning(f"Missing fields detected: {', '.join(missing_fields)}")

    data = pd.Series(cleaned_data)

    # ----------------------------------------------------
    # Core Financial Values
    # ----------------------------------------------------

    revenue = safe_float(data.get("revenue"))
    cogs = safe_float(data.get("cost_of_goods_sold"))

    total_assets = safe_float(data.get("total_assets"))
    fixed_assets = safe_float(data.get("fixed_assets"))
    current_assets = safe_float(data.get("current_assets"))
    current_liabilities = safe_float(data.get("current_liabilities"))
    accounts_receivable = safe_float(data.get("accounts_receivable"))
    inventory = safe_float(data.get("inventory"))

    # ----------------------------------------------------
    # Extracted Ratios (from Financial Ratios PDF)
    # ----------------------------------------------------

    extracted_total_asset_turnover = safe_float(data.get("total_asset_turnover"))
    extracted_fixed_asset_turnover = safe_float(data.get("fixed_asset_turnover"))
    extracted_working_capital_turnover = safe_float(data.get("working_capital_turnover"))
    extracted_inventory_turnover = safe_float(data.get("inventory_turnover"))
    extracted_receivable_turnover = safe_float(data.get("receivable_turnover"))

    # ----------------------------------------------------
    # Calculated Ratios
    # ----------------------------------------------------

    # Total Asset Turnover = Revenue / Average Total Assets[reference:1]
    # Note: Using period-end total assets as a proxy for average.
    calc_total_asset_turnover = safe_div(revenue, total_assets)

    # Fixed Asset Turnover = Revenue / Average Net Fixed Assets[reference:3]
    calc_fixed_asset_turnover = safe_div(revenue, fixed_assets)

    # Working Capital Turnover = Revenue / Average Working Capital[reference:4][reference:5]
    working_capital = current_assets - current_liabilities
    calc_working_capital_turnover = safe_div(revenue, working_capital)

    # Inventory Turnover = Cost of Goods Sold / Average Inventory[reference:7]
    calc_inventory_turnover = safe_div(cogs, inventory)

    # Receivables Turnover = Revenue / Average Accounts Receivable[reference:9]
    calc_receivable_turnover = safe_div(revenue, accounts_receivable)

    # ----------------------------------------------------
    # Prioritize Extracted Ratios
    # ----------------------------------------------------

    total_asset_turnover = choose_ratio(extracted_total_asset_turnover, calc_total_asset_turnover)
    fixed_asset_turnover = choose_ratio(extracted_fixed_asset_turnover, calc_fixed_asset_turnover)
    working_capital_turnover = choose_ratio(extracted_working_capital_turnover, calc_working_capital_turnover)
    inventory_turnover = choose_ratio(extracted_inventory_turnover, calc_inventory_turnover)
    receivable_turnover = choose_ratio(extracted_receivable_turnover, calc_receivable_turnover)

    # ----------------------------------------------------
    # Build Report
    # ----------------------------------------------------

    report = []
    report.append("=" * 80)
    report.append("COMPREHENSIVE EFFICIENCY ANALYSIS REPORT")
    report.append("=" * 80)
    report.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append("")

    report.append("--- EFFICIENCY (TURNOVER) RATIOS ---")
    report.append(f"Total Asset Turnover: {ratio(total_asset_turnover)}")
    report.append(f"Fixed Asset Turnover: {ratio(fixed_asset_turnover)}")
    report.append(f"Working Capital Turnover: {ratio(working_capital_turnover)}")
    report.append(f"Inventory Turnover: {ratio(inventory_turnover)}")
    report.append(f"Accounts Receivable Turnover: {ratio(receivable_turnover)}")
    report.append("")

    report.append("--- FINANCIAL STATEMENT EXTRACTS ---")
    report.append(f"Revenue: {money(revenue)}")
    report.append(f"Cost of Goods Sold: {money(cogs)}")
    report.append(f"Total Assets: {money(total_assets)}")
    report.append(f"Net Fixed Assets: {money(fixed_assets)}")
    report.append(f"Current Assets: {money(current_assets)}")
    report.append(f"Current Liabilities: {money(current_liabilities)}")
    report.append(f"Working Capital: {money(working_capital)}")
    report.append(f"Accounts Receivable: {money(accounts_receivable)}")
    report.append(f"Inventory: {money(inventory)}")
    report.append("")

    # ----------------------------------------------------
    # AI Commentary
    # ----------------------------------------------------
    commentary = generate_narrative(cleaned_data)
    report.append("--- ANALYST COMMENTARY ---")
    report.append(commentary)
    report.append("")

    # ----------------------------------------------------
    # Overall Efficiency Health Score
    # ----------------------------------------------------
    score = 0

    # Total Asset Turnover: Higher is better. Benchmark varies by industry, using >1 as a general positive indicator.
    if not pd.isna(total_asset_turnover):
        if total_asset_turnover >= 1.5:
            score += 2
        elif total_asset_turnover >= 1.0:
            score += 1

    # Fixed Asset Turnover: Higher is better, indicating efficient use of PP&E.
    if not pd.isna(fixed_asset_turnover):
        if fixed_asset_turnover >= 3.0:
            score += 2
        elif fixed_asset_turnover >= 1.5:
            score += 1

    # Working Capital Turnover: Higher is better, but extremely high may indicate low working capital.
    if not pd.isna(working_capital_turnover):
        if 2.0 <= working_capital_turnover <= 6.0:
            score += 2
        elif working_capital_turnover > 0:
            score += 1

    # Inventory Turnover: Higher is better, but depends on industry.
    if not pd.isna(inventory_turnover):
        if inventory_turnover >= 5.0:
            score += 2
        elif inventory_turnover >= 3.0:
            score += 1

    # Receivable Turnover: Higher is better, indicating fast collection.
    if not pd.isna(receivable_turnover):
        if receivable_turnover >= 8.0:
            score += 2
        elif receivable_turnover >= 5.0:
            score += 1

    if score >= 8:
        health = "Excellent"
    elif score >= 6:
        health = "Good"
    elif score >= 4:
        health = "Fair"
    else:
        health = "Poor"

    report.append(f"Overall Efficiency Health : {health}")
    report.append(f"Health Score : {score}/10")

    report_text = "\n".join(report)

    # ----------------------------------------------------
    # Upload Report
    # ----------------------------------------------------
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"efficiency_report_{timestamp}.txt"

    try:
        supabase.storage.from_("efficiency-analysis-report").upload(
            filename,
            report_text.encode("utf-8"),
            {"content-type": "text/plain"}
        )
        logging.info("Report uploaded successfully.")
    except Exception as e:
        logging.warning(f"Upload failed : {e}")

    return report_text


# --------------------------------------------------------
# AI Commentary
# --------------------------------------------------------

def generate_narrative(cleaned_data):
    """
    Generates an AI-powered narrative commentary on the efficiency analysis.
    """
    prompt = f"""
You are a senior Chartered Financial Analyst.

Below is structured financial data extracted from a company's financial statements.

{cleaned_data}

Write a professional efficiency (activity) analysis.

The report should contain:

1. Overall efficiency position
2. Total Asset Turnover analysis (how well the company uses all assets to generate revenue)
3. Fixed Asset Turnover analysis (how well the company uses its plant, property, and equipment)
4. Working Capital Turnover analysis (how efficiently working capital is used to support sales)
5. Inventory Turnover analysis (how quickly inventory is sold)
6. Accounts Receivable Turnover analysis (how quickly customers pay)
7. Strengths in operational efficiency
8. Weaknesses or red flags
9. Recommendations for improvement

Limit the response to about 300 words.
"""

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            temperature=0.2,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logging.warning(f"Groq Error : {e}")
        return "AI commentary unavailable."