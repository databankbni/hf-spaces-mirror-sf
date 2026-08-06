"""
Configuration module for Fraud Detection AI.

This module centralizes all application settings, model paths,
dataset configuration, logging, and Gemini client initialization.
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from google import genai

# -------------------------------------------------------------------
# Load Environment Variables
# -------------------------------------------------------------------

load_dotenv()

# -------------------------------------------------------------------
# Project Paths
# -------------------------------------------------------------------

ROOT_DIR = Path(__file__).parent

MODEL_PATH = ROOT_DIR / "fraud_model.pkl"
FEATURE_PATH = ROOT_DIR / "feature_columns.pkl"
ENCODER_PATH = ROOT_DIR / "label_encoders.pkl"

LOG_DIR = ROOT_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOG_FILE = LOG_DIR / "fraud.log"

# -------------------------------------------------------------------
# Hugging Face Dataset
# -------------------------------------------------------------------

DATASET_NAME = (
    "electricsheepafrica/"
    "Nigerian-Financial-Transactions-and-Fraud-Detection-Dataset"
)
DATASET_FILE = "V2-nigerian-financial-transactions-and-fraud-detection-dataset-for-model-training.csv"
TARGET_COLUMN = "is_fraud"

# Sample size for training on 8GB RAM
SAMPLE_SIZE = 50000

TEST_SIZE = 0.20
RANDOM_STATE = 42

# -------------------------------------------------------------------
# Gemini
# -------------------------------------------------------------------

GEMINI_MODEL = "gemini-2.5-flash-lite"

# -------------------------------------------------------------------
# Logging
# -------------------------------------------------------------------

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

LOGGER = logging.getLogger("FraudAI")

# -------------------------------------------------------------------
# Cached Gemini Client
# -------------------------------------------------------------------

@lru_cache(maxsize=1)
def get_gemini_client() -> genai.Client:
    """
    Create a cached Gemini client.

    Returns
    -------
    genai.Client
        Initialized Gemini client.

    Raises
    ------
    ValueError
        If GEMINI_API_KEY is not found.
    """
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY not found in environment variables."
        )

    return genai.Client(api_key=api_key)