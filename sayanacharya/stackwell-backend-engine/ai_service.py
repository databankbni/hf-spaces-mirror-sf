import os
import json
import base64
import logging
import httpx
import io
import tempfile
import csv

logger = logging.getLogger("stackwell-backend.ai_service")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

# ── Supported file formats ──

ALLOWED_EXTENSIONS = {
    # Documents
    ".pdf", ".docx", ".pptx", ".xlsx",
    # Images
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".tiff", ".tif", ".bmp",
    # Data
    ".csv", ".json", ".xml",
    # Web
    ".html", ".htm",
    # Archives
    ".zip",
}


def get_format_category(filename: str) -> str:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    return {
        "pdf": "document", "docx": "document", "pptx": "document", "xlsx": "document",
        "png": "image", "jpg": "image", "jpeg": "image", "gif": "image",
        "webp": "image", "tiff": "image", "tif": "image", "bmp": "image",
        "csv": "data", "json": "data", "xml": "data",
        "html": "web", "htm": "web",
        "zip": "archive",
    }.get(ext, "unknown")


def _get_mime_type(filename: str) -> str:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    return {
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "gif": "image/gif",
        "webp": "image/webp",
        "tiff": "image/tiff",
        "tif": "image/tiff",
        "bmp": "image/bmp",
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv",
        "json": "application/json",
        "xml": "application/xml",
        "html": "text/html",
        "htm": "text/html",
        "zip": "application/zip",
    }.get(ext, "application/octet-stream")


def _file_to_base64_data_uri(file_bytes: bytes, filename: str) -> str:
    mime = _get_mime_type(filename)
    b64 = base64.b64encode(file_bytes).decode("utf-8")
    return f"data:{mime};base64,{b64}"


# ── MarkItDown Preprocessing ──

def _convert_to_markdown(file_bytes: bytes, filename: str) -> str:
    """
    Convert any supported file format to Markdown using MarkItDown.
    Falls back to format-specific extractors if MarkItDown fails.
    """
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    # Try MarkItDown first for all formats
    try:
        from markitdown import MarkItDown
        md = MarkItDown()
        file_obj = io.BytesIO(file_bytes)
        result = md.convert(file_obj, file_extension=ext)
        if result and result.text_content:
            return result.text_content.strip()
    except Exception as e:
        logger.warning(f"MarkItDown conversion failed for {filename}: {e}")

    # Fallback for PDFs
    if ext == "pdf":
        try:
            from PyPDF2 import PdfReader
            reader = PdfReader(io.BytesIO(file_bytes))
            text = ""
            for page in reader.pages[:5]:
                text += page.extract_text() or ""
            return text[:5000]
        except Exception as e:
            logger.warning(f"PDF fallback extraction failed: {e}")

    # Fallback for CSV
    if ext == "csv":
        try:
            text = file_bytes.decode("utf-8-sig", errors="replace")
            reader = csv.DictReader(io.StringIO(text))
            rows = []
            for i, row in enumerate(reader):
                if i >= 50:
                    break
                rows.append(" | ".join(f"{k}: {v}" for k, v in row.items() if v))
            return "\n".join(rows) if rows else text[:5000]
        except Exception as e:
            logger.warning(f"CSV fallback extraction failed: {e}")

    # Fallback for JSON/XML - return raw text
    if ext in ("json", "xml"):
        try:
            return file_bytes.decode("utf-8", errors="replace")[:5000]
        except Exception:
            pass

    # Fallback for HTML
    if ext in ("html", "htm"):
        try:
            import re
            text = file_bytes.decode("utf-8", errors="replace")
            text = re.sub(r"<[^>]+>", " ", text)
            text = re.sub(r"\s+", " ", text).strip()
            return text[:5000]
        except Exception as e:
            logger.warning(f"HTML fallback extraction failed: {e}")

    # Fallback for ZIP archives - extract and convert each file
    if ext == "zip":
        try:
            import zipfile
            parts = []
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                for name in zf.namelist():
                    if name.startswith("__") or name.startswith("."):
                        continue
                    data = zf.read(name)
                    inner_text = _convert_to_markdown(data, name)
                    if inner_text:
                        parts.append(f"--- {name} ---\n{inner_text}")
            return "\n\n".join(parts)
        except Exception as e:
            logger.warning(f"ZIP fallback extraction failed: {e}")

    # Fallback for DOCX
    if ext == "docx":
        try:
            from docx import Document
            doc = Document(io.BytesIO(file_bytes))
            text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
            return text[:5000]
        except Exception as e:
            logger.warning(f"DOCX fallback extraction failed: {e}")

    # Fallback for PPTX
    if ext == "pptx":
        try:
            from pptx import Presentation
            prs = Presentation(io.BytesIO(file_bytes))
            text = ""
            for slide in prs.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        text += shape.text + "\n"
            return text[:5000]
        except Exception as e:
            logger.warning(f"PPTX fallback extraction failed: {e}")

    # Fallback for XLSX
    if ext == "xlsx":
        try:
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
            text = ""
            for sheet in wb.worksheets:
                for row in sheet.iter_rows(values_only=True):
                    cells = [str(c) for c in row if c is not None]
                    if cells:
                        text += " | ".join(cells) + "\n"
            return text[:5000]
        except Exception as e:
            logger.warning(f"XLSX fallback extraction failed: {e}")

    return ""


INVOICE_PROMPT = (
    "Extract the invoice number (document_id), vendor/supplier name "
    "(counterparty), and total amount from this document. "
    "Return ONLY valid JSON with keys: document_id, counterparty, amount."
)
RECEIPT_PROMPT = (
    "Extract the vendor name, total amount, date, and expense category "
    "from this document. "
    "Return ONLY valid JSON with keys: vendor, amount, date, category."
)


def _parse_json_response(content: str) -> dict:
    if not isinstance(content, str):
        return content
    content = content.strip()
    if content.startswith("```"):
        content = content.split("\n", 1)[1] if "\n" in content else content[3:]
        if content.endswith("```"):
            content = content[:-3]
        content = content.strip()
    parsed = json.loads(content)
    # If response is a list (e.g. [{...}]), take first element
    if isinstance(parsed, list):
        return parsed[0] if parsed else {}
    return parsed


async def _call_openai_compatible(url: str, api_key: str, model: str, messages: list, json_mode: bool = False) -> dict:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json=payload, headers=headers, timeout=30.0)
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        return _parse_json_response(content)


# ── INVOICE EXTRACTION (Markdown input) ──

async def _nvidia_invoice(markdown: str, filename: str) -> dict:
    messages = [
        {"role": "system", "content": "You are an accounting automation AI. Extract invoice fields. Return ONLY valid JSON."},
        {"role": "user", "content": f"{INVOICE_PROMPT}\n\nDocument content (Markdown):\n{markdown}"},
    ]
    return await _call_openai_compatible(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        NVIDIA_API_KEY, "meta/llama-3.2-11b-vision-instruct", messages
    )


async def _groq_invoice(markdown: str, filename: str) -> dict:
    messages = [
        {"role": "system", "content": "You are an accounting automation AI. Extract invoice fields."},
        {"role": "user", "content": f"{INVOICE_PROMPT}\n\nDocument content (Markdown):\n{markdown}"},
    ]
    return await _call_openai_compatible(
        "https://api.groq.com/openai/v1/chat/completions",
        GROQ_API_KEY, "qwen/qwen3.6-27b", messages, json_mode=True
    )


async def _openrouter_invoice(markdown: str, filename: str) -> dict:
    messages = [
        {"role": "system", "content": "You are an accounting automation AI. Extract invoice fields. Return ONLY valid JSON."},
        {"role": "user", "content": f"{INVOICE_PROMPT}\n\nDocument content (Markdown):\n{markdown}"},
    ]
    return await _call_openai_compatible(
        "https://openrouter.ai/api/v1/chat/completions",
        OPENROUTER_API_KEY, "nvidia/nemotron-nano-12b-v2-vl:free", messages
    )


async def _gemini_invoice(markdown: str, filename: str) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": f"{INVOICE_PROMPT}\n\nDocument content (Markdown):\n{markdown}"}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json=payload, timeout=30.0)
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text) if isinstance(text, str) else text


# ── RECEIPT EXTRACTION (Markdown input) ──

async def _nvidia_receipt(markdown: str, filename: str) -> dict:
    messages = [
        {"role": "system", "content": "You are an expense management AI. Extract receipt fields. Return ONLY valid JSON."},
        {"role": "user", "content": f"{RECEIPT_PROMPT}\n\nDocument content (Markdown):\n{markdown}"},
    ]
    return await _call_openai_compatible(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        NVIDIA_API_KEY, "meta/llama-3.2-11b-vision-instruct", messages
    )


async def _groq_receipt(markdown: str, filename: str) -> dict:
    messages = [
        {"role": "system", "content": "You are an expense management AI. Extract receipt fields."},
        {"role": "user", "content": f"{RECEIPT_PROMPT}\n\nDocument content (Markdown):\n{markdown}"},
    ]
    return await _call_openai_compatible(
        "https://api.groq.com/openai/v1/chat/completions",
        GROQ_API_KEY, "qwen/qwen3.6-27b", messages, json_mode=True
    )


async def _openrouter_receipt(markdown: str, filename: str) -> dict:
    messages = [
        {"role": "system", "content": "You are an expense management AI. Extract receipt fields. Return ONLY valid JSON."},
        {"role": "user", "content": f"{RECEIPT_PROMPT}\n\nDocument content (Markdown):\n{markdown}"},
    ]
    return await _call_openai_compatible(
        "https://openrouter.ai/api/v1/chat/completions",
        OPENROUTER_API_KEY, "nvidia/nemotron-nano-12b-v2-vl:free", messages
    )


async def _gemini_receipt(markdown: str, filename: str) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": f"{RECEIPT_PROMPT}\n\nDocument content (Markdown):\n{markdown}"}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json=payload, timeout=30.0)
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text) if isinstance(text, str) else text


# ── RUNNER ──

async def _run_chain(chain: list, markdown: str, filename: str, fallback_data: dict) -> dict:
    for name, extractor in chain:
        try:
            logger.info(f"[AI] Trying {name} for: {filename}")
            result = await extractor(markdown, filename)
            if isinstance(result, str):
                result = json.loads(result)
            logger.info(f"[AI] {name} succeeded: {result}")
            return result
        except httpx.HTTPStatusError as e:
            logger.warning(f"[AI] {name} HTTP {e.response.status_code}: {e.response.text[:200]}")
            continue
        except Exception as e:
            logger.warning(f"[AI] {name} failed: {e}")
            continue

    logger.error("[AI] All providers exhausted")
    return fallback_data


# ── PUBLIC API ──

async def extract_invoice_metadata(file_bytes: bytes, filename: str) -> dict:
    # Convert to Markdown first (token reduction)
    markdown = _convert_to_markdown(file_bytes, filename)
    
    # If Markdown is empty (e.g., image without OCR), fall back to vision
    # But our chain expects markdown, so we'll send what we have
    if not markdown:
        markdown = "[Image content - no text extracted]"
    
    chain = []
    if GROQ_API_KEY:
        chain.append(("Groq", _groq_invoice))
    if GEMINI_API_KEY:
        chain.append(("Gemini", _gemini_invoice))
    if OPENROUTER_API_KEY:
        chain.append(("OpenRouter", _openrouter_invoice))
    if NVIDIA_API_KEY:
        chain.append(("Nvidia", _nvidia_invoice))

    if not chain:
        logger.warning("[AI] No API keys configured — returning mock")
        return {"document_id": "INV-2026-MOCK", "counterparty": "UNKNOWN VENDOR", "amount": 0.0}

    result = await _run_chain(chain, markdown, filename, {
        "document_id": "INV-2026-EXHAUSTED",
        "counterparty": "ALL PROVIDERS EXHAUSTED",
        "amount": 0.0,
    })

    return {
        "document_id": result.get("document_id", "INV-UNKNOWN"),
        "counterparty": result.get("counterparty", result.get("vendor", "UNKNOWN")),
        "amount": float(result.get("amount") if result.get("amount") is not None else 0),
    }


async def extract_receipt_metadata(file_bytes: bytes, filename: str) -> dict:
    # Convert to Markdown first (token reduction)
    markdown = _convert_to_markdown(file_bytes, filename)
    
    if not markdown:
        markdown = "[Image content - no text extracted]"
    
    chain = []
    if GROQ_API_KEY:
        chain.append(("Groq", _groq_receipt))
    if GEMINI_API_KEY:
        chain.append(("Gemini", _gemini_receipt))
    if OPENROUTER_API_KEY:
        chain.append(("OpenRouter", _openrouter_receipt))
    if NVIDIA_API_KEY:
        chain.append(("Nvidia", _nvidia_receipt))

    if not chain:
        logger.warning("[AI] No API keys configured — returning mock")
        return {"vendor": "UNKNOWN", "amount": 0.0, "date": "", "category": "uncategorized"}

    result = await _run_chain(chain, markdown, filename, {
        "vendor": "ALL PROVIDERS EXHAUSTED",
        "amount": 0.0,
        "date": "",
        "category": "error",
    })

    return {
        "vendor": result.get("vendor", "Unknown"),
        "amount": float(result.get("amount", 0)),
        "date": result.get("date", ""),
        "category": result.get("category", "uncategorized"),
    }