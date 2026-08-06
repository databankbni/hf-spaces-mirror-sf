"""
Shared google-genai client — imported by all agents and the RAG pipeline.
Initialised once as a module-level singleton.
"""
import os
from google import genai

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

# Full model for sales/faq/booking agents (rich, conversational responses)
GEMINI_MODEL = "gemini-2.5-flash"

# Lightweight model for the router (single-word classification only).
# gemini-2.0-flash-lite has 30 RPM / 1500 RPD on the free tier vs
# gemini-2.5-flash's 10 RPM / 500 RPD — halves quota pressure per turn.
ROUTER_MODEL = "gemini-2.0-flash"

EMBED_MODEL  = "gemini-embedding-001"
