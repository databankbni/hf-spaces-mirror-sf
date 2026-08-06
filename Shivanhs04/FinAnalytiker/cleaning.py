import os
import json
import re
import time
import logging
import PyPDF2

from typing import Dict
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s - %(message)s"
)

# --------------------------------------------------------
# Groq Client
# --------------------------------------------------------

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY not found.")

client = Groq(api_key=GROQ_API_KEY)

# --------------------------------------------------------
# PDF Extraction
# --------------------------------------------------------

def extract_text_from_pdf(file_path: str) -> str:
    """
    Extracts text from a PDF while preserving
    the reading order as much as possible.
    """

    text = ""

    with open(file_path, "rb") as file:

        reader = PyPDF2.PdfReader(file)

        for page in reader.pages:

            page_text = page.extract_text()

            if page_text:
                text += page_text + "\n"

    return text.strip()


# --------------------------------------------------------
# Number Cleaning
# --------------------------------------------------------

def clean_number(value):

    if value is None:
        return None

    if isinstance(value, (int, float)):
        return value

    value = str(value).strip()

    if value == "":
        return None

    value = value.replace(",", "")
    value = value.replace("₹", "")
    value = value.replace("$", "")
    value = value.replace("£", "")
    value = value.replace("€", "")
    value = value.replace("(", "-")
    value = value.replace(")", "")

    try:
        if "." in value:
            return float(value)

        return int(value)

    except:
        return value


# --------------------------------------------------------
# Normalize Keys
# --------------------------------------------------------

KEY_ALIASES = {

    "revenue": [
        "revenue",
        "sales",
        "total_revenue",
        "net_sales"
    ],

    "cogs": [
        "cogs",
        "cost_of_goods_sold",
        "cost of goods sold"
    ],

    "gross_profit": [
        "gross_profit",
        "gross profit"
    ],

    "operating_expenses": [
        "operating_expenses",
        "operating expenses"
    ],

    "operating_income": [
        "operating_income",
        "ebit",
        "operating profit"
    ],

    "interest_expense": [
        "interest_expense",
        "interest expense"
    ],

    "tax": [
        "tax",
        "income_tax",
        "income tax expense"
    ],

    "net_profit": [
        "net_profit",
        "net_income",
        "profit_after_tax"
    ],

    "ebitda": [
        "ebitda"
    ],

    "total_assets": [
        "total_assets",
        "assets"
    ],

    "current_assets": [
        "current_assets"
    ],

    "inventory": [
        "inventory"
    ],

    "total_liabilities": [
        "total_liabilities",
        "liabilities"
    ],

    "current_liabilities": [
        "current_liabilities"
    ],

    "equity": [
        "equity",
        "shareholders_equity",
        "shareholder_equity",
        "owners_equity"
    ],

    "gross_margin": [
        "gross_margin"
    ],

    "operating_margin": [
        "operating_margin"
    ],

    "net_margin": [
        "net_margin"
    ],

    "current_ratio": [
        "current_ratio"
    ],

    "quick_ratio": [
        "quick_ratio"
    ],

    "cash_ratio": [
        "cash_ratio"
    ],

    "debt_to_equity": [
        "debt_to_equity"
    ],

    "debt_ratio": [
        "debt_ratio"
    ],

    "asset_turnover": [
        "asset_turnover"
    ],

    "inventory_turnover": [
        "inventory_turnover"
    ],

    "receivables_turnover": [
        "receivables_turnover"
    ]
}


def normalize_keys(data: dict):

    normalized = {}

    lower_data = {}

    for k, v in data.items():
        lower_data[k.lower().strip()] = v

    for standard_key, aliases in KEY_ALIASES.items():

        for alias in aliases:

            alias = alias.lower()

            if alias in lower_data:

                normalized[standard_key] = clean_number(lower_data[alias])

                break

    return normalized


# --------------------------------------------------------
# Parse JSON safely
# --------------------------------------------------------

def parse_json(text):

    try:
        return json.loads(text)

    except:

        pass

    match = re.search(
        r"\{.*\}",
        text,
        re.DOTALL
    )

    if match:

        try:

            return json.loads(match.group())

        except:

            pass

    return {}
# --------------------------------------------------------
# Groq Extraction
# --------------------------------------------------------

def clean_with_llama(raw_text: str, analysis_type: str) -> dict:
    """
    Uses Groq to extract structured financial data.
    Automatically retries if extraction fails.
    """

    prompt = f"""
You are a senior Chartered Accountant and financial statement parser.

Your ONLY task is to extract financial values from the supplied document.

Rules:

1. Return ONLY valid JSON.
2. Never explain anything.
3. Never include markdown.
4. If a value is not present, use null.
5. Convert percentages into numbers only.
   Example:
   40% -> 40
6. Convert numbers like:
   2,500,000
   into
   2500000

Extract EVERY financial value you can find.

Return JSON with these keys exactly:

{{
"revenue":null,
"cogs":null,
"gross_profit":null,
"operating_expenses":null,
"operating_income":null,
"interest_expense":null,
"tax":null,
"net_profit":null,
"ebitda":null,

"total_assets":null,
"current_assets":null,
"inventory":null,
"total_liabilities":null,
"current_liabilities":null,
"equity":null,

"gross_margin":null,
"operating_margin":null,
"net_margin":null,

"current_ratio":null,
"quick_ratio":null,
"cash_ratio":null,

"debt_to_equity":null,
"debt_ratio":null,

"asset_turnover":null,
"inventory_turnover":null,
"receivables_turnover":null
}}

Financial Statement

{raw_text}
"""

    for attempt in range(3):

        try:

            response = client.chat.completions.create(

                model="llama-3.3-70b-versatile",

                temperature=0,

                response_format={
                    "type": "json_object"
                },

                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            )

            response_text = response.choices[0].message.content

            logging.info(f"\nGroq Raw Response\n{response_text}\n")

            data = parse_json(response_text)

            data = normalize_keys(data)

            if len(data) > 0:

                return data

        except Exception as e:

            logging.warning(
                f"Attempt {attempt+1} failed : {e}"
            )

            time.sleep(1)

    logging.warning("Groq returned no usable financial data.")

    return {}


# --------------------------------------------------------
# Safe Merge
# --------------------------------------------------------

def merge_financial_data(existing: dict, new: dict):

    """
    Prevents good values from being overwritten by
    None or empty values.
    """

    for key, value in new.items():

        if value is None:
            continue

        if isinstance(value, str):

            if value.strip() == "":
                continue

        existing[key] = value

    return existing


# --------------------------------------------------------
# Main Cleaning Function
# --------------------------------------------------------

def clean_data(file_paths: Dict[str, str], analysis_type: str):

    """
    Extract every uploaded PDF and merge them into one
    normalized financial dataset.
    """

    merged_data = {}

    for tag, path in file_paths.items():

        logging.info(f"\nProcessing : {tag}")

        text = extract_text_from_pdf(path)

        logging.info(f"Characters extracted : {len(text)}")

        if len(text.strip()) == 0:

            logging.warning(
                f"{tag} produced no readable text."
            )

            continue

        structured = clean_with_llama(
            text,
            analysis_type
        )

        logging.info(
            f"Extracted fields : {list(structured.keys())}"
        )

        merged_data = merge_financial_data(
            merged_data,
            structured
        )

    logging.info("\n==============================")
    logging.info("FINAL CLEANED DATA")
    logging.info("==============================")

    for k, v in merged_data.items():
        logging.info(f"{k:<30}: {v}")

    return merged_data