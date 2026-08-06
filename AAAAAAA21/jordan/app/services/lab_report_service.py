from __future__ import annotations

import base64
import io
import logging
import re
from pathlib import Path

from pypdf import PdfReader

from app.services.llm_client import llm_client
from app.services.phi_service import phi_service

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
MIME_BY_EXT = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
MAX_EXTRACT_CHARS = 8000
MAX_SUMMARY_INPUT_CHARS = 6000

LAB_EXTRACTION_PROMPT = (
    "Extract all readable text from this lab report image. "
    "Preserve test names, values, units, and reference ranges. "
    "Return plain text only."
)

LAB_SUMMARY_PROMPT = (
    "You are a wellness coach assistant helping a user understand lab results. "
    "Summarize the key findings in plain English. List notable values that are "
    "high, low, or flagged. Do NOT diagnose or prescribe. "
    "Remind the user that only a licensed physician can interpret labs for treatment decisions. "
    "Keep the summary under 250 words."
)


class LabReportService:
    def validate_file(self, filename: str, size_bytes: int, max_bytes: int) -> str:
        ext = Path(filename or "").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
            raise ValueError(f"Unsupported file type. Allowed: {allowed}")
        if size_bytes <= 0:
            raise ValueError("Empty file uploaded.")
        if size_bytes > max_bytes:
            raise ValueError(f"File too large. Maximum size is {max_bytes // (1024 * 1024)} MB.")
        return ext

    @staticmethod
    def _normalize_text(text: str) -> str:
        cleaned = re.sub(r"\s+\n", "\n", text or "")
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned.strip()

    def extract_pdf_text(self, file_bytes: bytes) -> str:
        reader = PdfReader(io.BytesIO(file_bytes))
        parts: list[str] = []
        for page in reader.pages[:20]:
            parts.append(page.extract_text() or "")
        text = self._normalize_text("\n".join(parts))
        if not text:
            raise ValueError(
                "Could not extract text from this PDF. Try a photo/screenshot of the report instead."
            )
        return text[:MAX_EXTRACT_CHARS]

    async def extract_image_text(self, file_bytes: bytes, mime_type: str) -> str:
        if not llm_client.is_available:
            raise ValueError("Lab image processing requires OpenAI API configuration.")

        from app.services.openai_client import openai_client

        encoded = base64.b64encode(file_bytes).decode("ascii")
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": LAB_EXTRACTION_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{encoded}"},
                    },
                ],
            }
        ]
        response = await openai_client.chat_completion(messages, max_tokens=1200)
        text = self._normalize_text(response["choices"][0]["message"].get("content") or "")
        if not text:
            raise ValueError("Could not read text from this image.")
        return text[:MAX_EXTRACT_CHARS]

    async def summarize_labs(self, extracted_text: str, filename: str) -> str:
        if not llm_client.is_available:
            preview = extracted_text[:400].rstrip()
            if len(extracted_text) > 400:
                preview += "…"
            return (
                f"I extracted text from {filename}, but AI summarization is offline. "
                f"Preview: {preview}"
            )

        trimmed = extracted_text[:MAX_SUMMARY_INPUT_CHARS]
        messages = [
            {"role": "system", "content": LAB_SUMMARY_PROMPT},
            {
                "role": "user",
                "content": f"Lab report filename: {filename}\n\nExtracted content:\n{trimmed}",
            },
        ]
        response = await llm_client.chat_completion(messages, max_tokens=400)
        summary = self._normalize_text(response["choices"][0]["message"].get("content") or "")
        return summary or "Lab report received, but no summary could be generated."

    async def process(self, file_bytes: bytes, filename: str, max_bytes: int) -> dict[str, str | int]:
        ext = self.validate_file(filename, len(file_bytes), max_bytes)
        mime_type = MIME_BY_EXT[ext]

        if ext == ".pdf":
            extracted = self.extract_pdf_text(file_bytes)
        else:
            extracted = await self.extract_image_text(file_bytes, mime_type)

        phi_extracted = await phi_service.anonymize_text_async(extracted)
        phi_filename = await phi_service.anonymize_text_async(filename)
        extracted = phi_extracted.anonymized_text
        safe_filename = phi_filename.anonymized_text

        summary = await self.summarize_labs(extracted, safe_filename)
        phi_summary = await phi_service.anonymize_text_async(summary)
        summary = phi_summary.anonymized_text

        lab_context = (
            f"## Uploaded lab report ({safe_filename})\n"
            f"{extracted}\n\n"
            f"## Extracted summary\n{summary}\n\n"
            "Use this lab context to answer the user's question. "
            "Do not diagnose. Encourage physician review for clinical decisions."
        )

        return {
            "filename": safe_filename,
            "summary": summary,
            "lab_context": lab_context,
            "chars_extracted": len(extracted),
            "contains_phi": any(
                r.contains_phi for r in (phi_extracted, phi_filename, phi_summary)
            ),
        }


lab_report_service = LabReportService()
