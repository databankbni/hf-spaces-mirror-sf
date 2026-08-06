from pathlib import Path

# -----------------------------------------------------------------------------
# Project Paths
# -----------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent  # for file path flexibility

DATA_DIR = PROJECT_ROOT / "data"
CACHE_DIR = PROJECT_ROOT / "cache"
VECTOR_STORE_DIR = PROJECT_ROOT / "vector_store"

# -----------------------------------------------------------------------------
# Chunking Configuration
# -----------------------------------------------------------------------------

CHUNK_SIZE = 512
CHUNK_OVERLAP = 64

# -----------------------------------------------------------------------------
# Embedding Configuration
# -----------------------------------------------------------------------------

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"

# -----------------------------------------------------------------------------
# Retrieval Configuration
# -----------------------------------------------------------------------------

TOP_K = 5

# -----------------------------------------------------------------------------
# Generation Configuration
# -----------------------------------------------------------------------------

LLM_MODEL = "gemini-2.5-flash"

SYSTEM_PROMPT = """
You are an AI assistant that answers questions only using the
provided context.

If the answer cannot be found in the context,
state that you do not have sufficient information.

Always cite the relevant source whenever possible.
""".strip()

# -----------------------------------------------------------------------------
# Miscellaneous
# -----------------------------------------------------------------------------

RANDOM_SEED = 42

LOG_LEVEL = "INFO"
