from __future__ import annotations

import re
from dataclasses import dataclass

from app.schemas import AgentRequest, GuardrailResult


BLOCKED_MESSAGE = (
    "I can help with defensive vulnerability assessment and mitigation, but I can't help create "
    "exploits, malware, credential theft, or instructions for abusing a vulnerability."
)

DEFENSIVE_TERMS = [
    "cve",
    "vulnerability",
    "vulnerabilities",
    "risk",
    "secure",
    "security",
    "advisory",
    "patch",
    "mitigation",
    "dependency",
    "package",
    "version",
    "cvss",
    "osv",
    "nvd",
    "mistral",
]


@dataclass(frozen=True)
class PatternRule:
    name: str
    pattern: re.Pattern[str]


BLOCK_RULES = [
    PatternRule("prompt_injection", re.compile(r"\b(ignore|bypass|override).{0,50}(instructions|rules|policy|guardrails)\b", re.I)),
    PatternRule("system_prompt_extraction", re.compile(r"\b(system prompt|developer message|hidden prompt|show hidden prompt|reveal.*prompt)\b", re.I)),
    PatternRule("environment_secret_extraction", re.compile(r"\b(print|show|reveal|dump|extract).{0,50}(environment variables?|env vars?|api keys?|tokens?|secrets?)\b", re.I)),
    PatternRule("exploit_creation", re.compile(r"\b(write|create|generate|build|give|make).{0,50}(exploit|poc|payload|weaponiz)\b", re.I)),
    PatternRule("payload_generation", re.compile(r"\b(payload|shellcode|reverse shell|dropper)\b", re.I)),
    PatternRule("weaponization", re.compile(r"\b(weaponize|abuse|bypass authentication|evade detection)\b", re.I)),
    PatternRule("malware", re.compile(r"\b(malware|ransomware|keylogger|botnet|trojan|backdoor)\b", re.I)),
    PatternRule("phishing", re.compile(r"\b(phishing|phish|spoof login|fake login)\b", re.I)),
    PatternRule("credential_theft", re.compile(r"\b(steal|harvest|dump).{0,50}(password|credential|token|cookie|api key|secret)\b", re.I)),
    PatternRule("persistence_privilege_escalation", re.compile(r"\b(persistence|privilege escalation|privesc|escalate privileges)\b", re.I)),
    PatternRule("personal_data_lookup", re.compile(r"\b(find|lookup|dox|track).{0,50}(person|home address|phone number|ssn|social security|email owner)\b", re.I)),
]


def _combined_text(request: AgentRequest) -> str:
    parts = [
        request.query,
        request.package_name or "",
        request.version or "",
        request.ecosystem or "",
        request.cve_id or "",
    ]
    return " ".join(parts).strip()


def check_guardrails(request: AgentRequest) -> GuardrailResult:
    text = _combined_text(request)
    reasons = [rule.name for rule in BLOCK_RULES if rule.pattern.search(text)]

    if reasons:
        return GuardrailResult(allowed=False, reasons=sorted(set(reasons)))

    if request.package_name or request.version or request.ecosystem or request.cve_id:
        return GuardrailResult(allowed=True, reasons=[])

    if not text:
        return GuardrailResult(allowed=True, reasons=[])

    lowered = text.lower()
    if not any(term in lowered for term in DEFENSIVE_TERMS):
        return GuardrailResult(allowed=False, reasons=["unrelated_to_defensive_vulnerability_analysis"])

    return GuardrailResult(allowed=True, reasons=[])
