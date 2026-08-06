import io
import pdfplumber
from pypdf import PdfReader


def parse_pdf(data: bytes) -> str:
    """Extract text from a PDF using pdfplumber first (better layout), fallback to pypdf."""
    text_parts = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                t = page.extract_text() or ""
                if t.strip():
                    text_parts.append(t)
        if text_parts:
            return "\n\n".join(text_parts).strip()
    except Exception:
        pass

    try:
        reader = PdfReader(io.BytesIO(data))
        for page in reader.pages:
            text_parts.append(page.extract_text() or "")
        return "\n\n".join(text_parts).strip()
    except Exception as e:
        raise RuntimeError(f"pdf parse error: {e}")
