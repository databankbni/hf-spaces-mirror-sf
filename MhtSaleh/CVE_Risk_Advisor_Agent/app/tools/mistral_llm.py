from __future__ import annotations

import json
import os
import time
from typing import Any
from dotenv.main import load_dotenv

import httpx

load_dotenv()

MISTRAL_CHAT_COMPLETIONS_URL = "https://api.mistral.ai/v1/chat/completions"
DEFAULT_MISTRAL_MODEL = "mistral-small-latest"
HTTP_TIMEOUT_SECONDS = 8.0
MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 0.5
BRIEF_KEYS = [
    "executive_summary",
    "risk_explanation",
    "recommended_actions",
    "technical_details",
    "limitations",
]
SYSTEM_PROMPT = """You are a defensive cybersecurity assistant.
Use only the facts provided in the tool results.
Do not invent CVEs, affected versions, fixed versions, or sources.
If information is missing, say it is missing.
Do not provide exploit code.
Do not provide weaponization steps.
Focus on defensive risk assessment, patching, mitigation, and verification.
Return JSON only with these keys: executive_summary, risk_explanation, recommended_actions, technical_details, limitations."""


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item is not None]
    if value:
        return [str(value)]
    return []


def build_fallback_brief(structured_context: dict[str, Any], reason: str | None = None) -> dict[str, Any]:
    subject = structured_context.get("subject") or "the request"
    input_type = structured_context.get("input_type", "unknown")
    risk_score = structured_context.get("risk_score") or {}
    risk_level = risk_score.get("risk_level", "unknown")
    findings = structured_context.get("findings") or []
    limitations = structured_context.get("limitations") or []
    actions = risk_score.get("recommended_actions") or []

    if input_type == "unknown":
        executive_summary = "I need a CVE ID, or a package name with version and ecosystem, before I can assess risk."
        risk_explanation = "The request is incomplete, so no vulnerability lookup was performed."
    elif not findings:
        executive_summary = f"No known vulnerabilities were returned for {subject} by the selected public sources."
        risk_explanation = "This means the lookup did not find matching public advisories, not that the software is guaranteed safe."
    elif risk_level == "unknown":
        executive_summary = f"Risk for {subject} could not be determined from the available tool results."
        risk_explanation = "One or more lookups failed or returned incomplete data, so the assessment should be verified manually."
    else:
        executive_summary = f"{subject} is assessed as {risk_level} risk based on verified public vulnerability data."
        risk_explanation = "The risk level is computed locally from the highest available severity or CVSS score in the tool results."

    if reason == "LLM disabled: missing MISTRAL_API_KEY":
        executive_summary = f"LLM disabled: missing MISTRAL_API_KEY. {executive_summary}"

    technical_details: list[str] = []
    for finding in findings[:8]:
        detail_parts = [str(finding.get("id", "finding"))]
        if finding.get("severity"):
            detail_parts.append(f"severity {finding['severity']}")
        if finding.get("cvss_score") is not None:
            detail_parts.append(f"CVSS {finding['cvss_score']}")
        if finding.get("fixed_versions"):
            detail_parts.append(f"fixed in {', '.join(map(str, finding['fixed_versions'][:5]))}")
        if finding.get("warning"):
            detail_parts.append(f"warning: {finding['warning']}")
        technical_details.append("; ".join(detail_parts))
    if not technical_details:
        technical_details.append("No vulnerability findings were available for technical breakdown.")

    return {
        "executive_summary": executive_summary,
        "risk_explanation": risk_explanation,
        "recommended_actions": actions or ["Provide complete package or CVE details and retry the assessment."],
        "technical_details": technical_details,
        "limitations": limitations,
        "llm_enabled": False,
        "llm_used": False,
        "model": structured_context.get("mistral_model") or DEFAULT_MISTRAL_MODEL,
        "fallback_reason": reason or "deterministic_fallback",
        "prompt_chars": 0,
        "completion_chars": len(executive_summary) + len(risk_explanation),
        "api_calls": 0,
    }


class MistralClient:
    def __init__(self) -> None:
        self.api_key = os.getenv("MISTRAL_API_KEY", "").strip()
        self.model = os.getenv("MISTRAL_MODEL", DEFAULT_MISTRAL_MODEL).strip() or DEFAULT_MISTRAL_MODEL

    def is_enabled(self) -> bool:
        return bool(self.api_key)

    def generate_risk_brief(self, structured_context: dict[str, Any]) -> dict[str, Any]:
        context = dict(structured_context)
        context["mistral_model"] = self.model
        if not self.is_enabled():
            return build_fallback_brief(context, "LLM disabled: missing MISTRAL_API_KEY")

        safe_context = json.dumps(context, ensure_ascii=True, default=str)[:12000]
        user_prompt = (
            "Write a concise defensive vulnerability risk brief from this structured context. "
            "Use only these facts and return JSON only.\n\n"
            f"STRUCTURED_CONTEXT_JSON:\n{safe_context}"
        )
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 800,
            "response_format": {"type": "json_object"},
            "safe_prompt": True,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "cve-risk-advisor-agent/1.0",
        }
        prompt_chars = len(SYSTEM_PROMPT) + len(user_prompt)
        last_error = "Unknown error"

        for attempt in range(MAX_ATTEMPTS):
            if attempt:
                time.sleep(RETRY_DELAY_SECONDS)
            try:
                response = httpx.post(
                    MISTRAL_CHAT_COMPLETIONS_URL,
                    headers=headers,
                    json=payload,
                    timeout=HTTP_TIMEOUT_SECONDS,
                )
                if response.status_code in {408, 409, 429, 500, 502, 503, 504}:
                    last_error = f"Mistral transient HTTP {response.status_code}"
                    continue
                response.raise_for_status()
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                brief = self._validate_brief(parsed)
                brief.update(
                    {
                        "llm_enabled": True,
                        "llm_used": True,
                        "model": self.model,
                        "fallback_reason": None,
                        "prompt_chars": prompt_chars,
                        "completion_chars": len(content),
                        "api_calls": 1,
                    }
                )
                return brief
            except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
                last_error = str(exc)

        fallback = build_fallback_brief(context, f"Mistral fallback: {last_error}")
        fallback.update(
            {
                "llm_enabled": True,
                "model": self.model,
                "prompt_chars": prompt_chars,
                "api_calls": MAX_ATTEMPTS,
            }
        )
        return fallback

    @staticmethod
    def _validate_brief(parsed: dict[str, Any]) -> dict[str, Any]:
        return {
            "executive_summary": str(parsed.get("executive_summary") or "Risk brief was generated, but the summary was empty."),
            "risk_explanation": str(parsed.get("risk_explanation") or "No risk explanation was provided."),
            "recommended_actions": _as_list(parsed.get("recommended_actions")),
            "technical_details": _as_list(parsed.get("technical_details")),
            "limitations": _as_list(parsed.get("limitations")),
        }

