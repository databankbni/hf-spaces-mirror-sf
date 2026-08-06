import os
import tempfile
import json
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

supabase: Client = create_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_ANON_KEY")  # use service key for full access if needed
)

# Mapping: analysis type -> required document tags (unchanged)
REQUIRED_DOCS = {
    "profitability": ["Income Statement", "Financial Ratios"],
    "liquidity": ["Balance Sheet", "Cash Flow Statement", "Financial Ratios"],
    "solvency": ["Balance Sheet", "Cash Flow Statement", "Income Statement"],
    "efficiency": ["Balance Sheet", "Income Statement", "Financial Ratios"],
}


def load_doc_registry():
    """
    Download the documents.json from the 'doc-tag' bucket
    and return a list of {document, tag, path} entries.
    """
    try:
        # Download registry file
        response = supabase.storage.from_('doc-tag').download('documents.json')
        data = json.loads(response)
        if not isinstance(data, list):
            raise ValueError("Invalid registry format")
        return data
    except Exception as e:
        raise Exception(f"Could not load document registry: {str(e)}")


def get_documents(analysis_type: str):
    """Download required PDFs from Supabase storage using the doc-tag registry."""
    if analysis_type not in REQUIRED_DOCS:
        raise ValueError(f"Unknown analysis type: {analysis_type}")

    tags = REQUIRED_DOCS[analysis_type]
    bucket = "financial-docs"
    temp_dir = tempfile.mkdtemp()
    file_paths = {}

    # Load the full registry (array of {document, tag, path})
    registry = load_doc_registry()

    for tag in tags:
        # Find the most recent entry for this tag (last one added = latest)
        matching = [entry for entry in registry if entry.get('tag') == tag]
        if not matching:
            raise Exception(f"No document found for tag: {tag}")

        # Use the last matching entry (assuming chronological append)
        latest = matching[-1]
        file_key = latest['path']  # Full storage path (e.g., "1234567890_report.pdf")

        # Download the PDF
        file_data = supabase.storage.from_(bucket).download(file_key)
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf", dir=temp_dir) as tmp:
            tmp.write(file_data)
            file_paths[tag] = tmp.name

    return file_paths


def check_missing_documents(analysis_type: str):
    """
    Returns a list of required tags that have no matching file in the registry.
    Empty list means all documents are available.
    """
    if analysis_type not in REQUIRED_DOCS:
        raise ValueError(f"Unknown analysis type: {analysis_type}")

    required_tags = REQUIRED_DOCS[analysis_type]
    try:
        registry = load_doc_registry()
    except Exception as e:
        # If the registry itself cannot be loaded, all tags are missing
        return required_tags

    missing = []
    for tag in required_tags:
        # Check if at least one entry has this tag
        if not any(entry.get('tag') == tag for entry in registry):
            missing.append(tag)
    return missing