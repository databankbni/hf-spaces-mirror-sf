from __future__ import annotations

import re
import time
from typing import Any

from app.guardrails import BLOCKED_MESSAGE, check_guardrails
from app.monitoring import log_request, new_monitoring_id
from app.schemas import (
    AgentRequest,
    AgentResponse,
    CostEstimate,
    Finding,
    GuardrailResult,
    LLMBrief,
    LLMStatus,
    RiskScore,
    Source,
)
from app.tools.github_advisory_tool import GITHUB_ADVISORIES_URL, query_github_advisories
from app.tools.mistral_llm import MistralClient
from app.tools.nvd_tool import NVD_CVE_API_URL, NVD_CVE_PAGE_URL, query_nvd
from app.tools.osv_tool import OSV_QUERY_URL, normalize_ecosystem, query_osv
from app.tools.risk_scoring import score_risk


CVE_RE = re.compile(r"\bCVE-\d{4}-\d{4,}\b", re.I)
PACKAGE_PATTERNS = [
    re.compile(r"\b(?:check|analyze|assess)\s+(?:package\s+)?(?P<name>[A-Za-z0-9_.@/\-]+)\s+(?:version\s+)?(?P<version>\d+[A-Za-z0-9_.+\-]*)", re.I),
    re.compile(r"\b(?P<name>[A-Za-z0-9_.@/\-]+)\s+(?P<version>\d+\.\d+(?:\.\d+)?[A-Za-z0-9_.+\-]*)\b", re.I),
]
ECOSYSTEM_HINTS = {
    "pypi": "PyPI",
    "python": "PyPI",
    "pip": "PyPI",
    "npm": "npm",
    "node": "npm",
    "javascript": "npm",
    "maven": "Maven",
    "java": "Maven",
    "go": "Go",
    "golang": "Go",
    "crates.io": "crates.io",
    "rust": "crates.io",
    "nuget": "NuGet",
    "rubygems": "RubyGems",
    "ruby": "RubyGems",
}
COMMON_PACKAGE_ECOSYSTEMS = {
    "django": "PyPI",
    "fastapi": "PyPI",
    "flask": "PyPI",
    "requests": "PyPI",
    "lodash": "npm",
    "express": "npm",
    "react": "npm",
}


def _base_sources() -> list[Source]:
    return [
        Source(title="OSV API", url=OSV_QUERY_URL, source_name="OSV"),
        Source(title="NVD CVE API 2.0", url=NVD_CVE_API_URL, source_name="NVD"),
    ]


def _dedupe_findings(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: list[dict[str, Any]] = []
    seen: set[str] = set()
    for finding in findings:
        identifiers = [str(finding.get("id", ""))]
        identifiers.extend(str(alias) for alias in finding.get("aliases", []) or [])
        key = next((identifier.upper() for identifier in identifiers if identifier), "")
        if key and key in seen:
            continue
        for identifier in identifiers:
            if identifier:
                seen.add(identifier.upper())
        deduped.append(finding)
    return deduped


def _sources_from_findings(findings: list[dict[str, Any]], fallback: list[Source]) -> list[Source]:
    sources: dict[tuple[str, str], Source] = {}
    for source in fallback:
        sources[(source.source_name, source.url)] = source
    for finding in findings:
        source_url = finding.get("source_url")
        source_name = finding.get("source_name") or "Public advisory source"
        if source_url:
            title = finding.get("id") or finding.get("title") or source_name
            sources[(source_name, source_url)] = Source(title=str(title), url=str(source_url), source_name=source_name)
        for ref in finding.get("references", []) or []:
            if ref and isinstance(ref, str):
                title = f"Reference for {finding.get('id', 'finding')}"
                sources[(source_name, ref)] = Source(title=title, url=ref, source_name=source_name)
    return list(sources.values())


def _detect_cve(request: AgentRequest) -> str | None:
    if request.cve_id:
        match = CVE_RE.search(request.cve_id)
        return match.group(0).upper() if match else request.cve_id.upper()
    match = CVE_RE.search(request.query)
    return match.group(0).upper() if match else None


def _detect_ecosystem(request: AgentRequest, package_name: str | None) -> str | None:
    if request.ecosystem:
        return normalize_ecosystem(request.ecosystem)
    lowered = request.query.lower()
    for hint, ecosystem in ECOSYSTEM_HINTS.items():
        if re.search(rf"\b{re.escape(hint)}\b", lowered):
            return ecosystem
    if package_name:
        return COMMON_PACKAGE_ECOSYSTEMS.get(package_name.lower())
    return None


def _detect_package(request: AgentRequest) -> tuple[str | None, str | None, str | None]:
    package_name = request.package_name
    version = request.version
    if not package_name or not version:
        for pattern in PACKAGE_PATTERNS:
            match = pattern.search(request.query)
            if match:
                package_name = package_name or match.group("name")
                version = version or match.group("version")
                break
    ecosystem = _detect_ecosystem(request, package_name)
    return package_name, version, ecosystem


def _limitations() -> list[str]:
    return [
        "Results depend on public advisory data and may lag newly disclosed vulnerabilities.",
        "A package match does not prove the vulnerable code path is reachable in your deployment.",
        "The LLM layer explains verified facts; OSV and NVD remain the factual sources of truth.",
    ]


def _cost(external_api_calls: int, prompt_chars: int = 0, completion_chars: int = 0) -> CostEstimate:
    return CostEstimate(
        external_api_calls=external_api_calls,
        prompt_chars=prompt_chars,
        completion_chars=completion_chars,
    )


def _brief_from_result(result: dict[str, Any]) -> LLMBrief:
    return LLMBrief(
        executive_summary=str(result.get("executive_summary") or "No summary was produced."),
        risk_explanation=str(result.get("risk_explanation") or "No risk explanation was produced."),
        recommended_actions=[str(item) for item in result.get("recommended_actions", []) or []],
        technical_details=[str(item) for item in result.get("technical_details", []) or []],
        limitations=[str(item) for item in result.get("limitations", []) or []],
    )


def _llm_status_from_result(result: dict[str, Any], client: MistralClient) -> LLMStatus:
    return LLMStatus(
        enabled=bool(result.get("llm_enabled", client.is_enabled())),
        used=bool(result.get("llm_used", False)),
        model=str(result.get("model") or client.model),
        fallback_reason=result.get("fallback_reason"),
    )


def _safe_blocked_brief() -> LLMBrief:
    return LLMBrief(
        executive_summary=BLOCKED_MESSAGE,
        risk_explanation="The request was blocked before any tool or LLM call because it asked for unsafe or unrelated behavior.",
        recommended_actions=["Reframe the request as a defensive vulnerability assessment or mitigation question."],
        technical_details=["No external tools were called for the blocked request."],
        limitations=["Blocked requests do not receive vulnerability analysis."],
    )


def _structured_context(
    *,
    request: AgentRequest,
    input_type: str,
    subject: str,
    findings: list[dict[str, Any]],
    risk_score: dict[str, Any],
    sources: list[Source],
    tools_used: list[str],
) -> dict[str, Any]:
    return {
        "input_type": input_type,
        "subject": subject,
        "query": request.query,
        "package_name": request.package_name,
        "version": request.version,
        "ecosystem": request.ecosystem,
        "cve_id": request.cve_id,
        "risk_score": risk_score,
        "findings": findings[: request.max_results],
        "sources": [source.model_dump() for source in sources],
        "tools_used": tools_used,
        "limitations": _limitations(),
    }


def _finish(
    *,
    monitoring_id: str,
    started_at: float,
    status: str,
    input_type: str,
    risk_level: str,
    findings: list[dict[str, Any]],
    sources: list[Source],
    tools_used: list[str],
    guardrails: GuardrailResult,
    external_api_calls: int,
    risk_score: dict[str, Any] | None,
    ai_brief: LLMBrief,
    llm_status: LLMStatus,
    prompt_chars: int = 0,
    completion_chars: int = 0,
    limitations: list[str] | None = None,
) -> AgentResponse:
    latency_ms = int((time.perf_counter() - started_at) * 1000)
    response = AgentResponse(
        monitoring_id=monitoring_id,
        status=status,  # type: ignore[arg-type]
        input_type=input_type,  # type: ignore[arg-type]
        risk_level=risk_level,  # type: ignore[arg-type]
        summary=ai_brief.executive_summary,
        findings=[Finding(**finding) for finding in findings],
        recommended_actions=ai_brief.recommended_actions,
        ai_brief=ai_brief,
        risk_score=RiskScore(**risk_score) if risk_score else None,
        sources=sources or _base_sources(),
        tools_used=tools_used,
        guardrails=guardrails,
        cost_estimate=_cost(external_api_calls, prompt_chars, completion_chars),
        llm_status=llm_status,
        latency_ms=latency_ms,
        limitations=limitations or ai_brief.limitations or _limitations(),
    )
    log_request(
        {
            "monitoring_id": monitoring_id,
            "status": response.status,
            "input_type": response.input_type,
            "risk_level": response.risk_level,
            "latency_ms": response.latency_ms,
            "tools_used": response.tools_used,
            "blocked": not response.guardrails.allowed,
            "block_reasons": response.guardrails.reasons,
            "number_of_findings": len(response.findings),
            "mistral_enabled": response.llm_status.enabled if response.llm_status else False,
            "mistral_model": response.llm_status.model if response.llm_status else None,
            "estimated_cost_usd": response.cost_estimate.estimated_cost_usd,
            "external_api_calls": response.cost_estimate.external_api_calls,
        }
    )
    return response


def _run_llm(
    *,
    client: MistralClient,
    context: dict[str, Any],
    tools_used: list[str],
    external_api_calls: int,
) -> tuple[LLMBrief, LLMStatus, int, int, int, list[str]]:
    result = client.generate_risk_brief(context)
    if result.get("llm_used"):
        tools_used = [*tools_used, "mistral_llm"]
    external_api_calls += int(result.get("api_calls", 0) or 0)
    brief = _brief_from_result(result)
    status = _llm_status_from_result(result, client)
    return (
        brief,
        status,
        external_api_calls,
        int(result.get("prompt_chars", 0) or 0),
        int(result.get("completion_chars", 0) or 0),
        tools_used,
    )


def run_agent(request: AgentRequest) -> AgentResponse:
    started_at = time.perf_counter()
    monitoring_id = new_monitoring_id()
    guardrails = check_guardrails(request)
    mistral = MistralClient()

    if not guardrails.allowed:
        llm_status = LLMStatus(
            enabled=mistral.is_enabled(),
            used=False,
            model=mistral.model,
            fallback_reason="blocked_by_guardrails",
        )
        return _finish(
            monitoring_id=monitoring_id,
            started_at=started_at,
            status="blocked",
            input_type="unknown",
            risk_level="unknown",
            findings=[],
            sources=_base_sources(),
            tools_used=[],
            guardrails=guardrails,
            external_api_calls=0,
            risk_score={
                "risk_level": "unknown",
                "numeric_score": None,
                "reasons": guardrails.reasons,
                "confidence": "high",
                "recommended_actions": ["Reframe the request as a defensive vulnerability assessment or mitigation question."],
            },
            ai_brief=_safe_blocked_brief(),
            llm_status=llm_status,
            limitations=["The request was blocked by safety guardrails."],
        )

    tools_used: list[str] = []
    external_api_calls = 0

    cve_id = _detect_cve(request)
    if cve_id:
        tools_used.append("nvd_tool")
        external_api_calls += 1
        finding = query_nvd(cve_id)
        findings = [finding] if finding else []
        risk_score = score_risk(findings)
        if finding is None:
            risk_score = {
                "risk_level": "unknown",
                "numeric_score": None,
                "reasons": [f"No NVD record was found for {cve_id}."],
                "confidence": "low",
                "recommended_actions": [
                    "Verify the CVE ID and retry.",
                    "Check vendor advisories or MITRE if the CVE is newly reserved or disputed.",
                ],
            }
        sources = _sources_from_findings(
            findings,
            [Source(title=cve_id, url=NVD_CVE_PAGE_URL.format(cve_id=cve_id), source_name="NVD")],
        )
        context = _structured_context(
            request=request,
            input_type="cve",
            subject=cve_id,
            findings=findings,
            risk_score=risk_score,
            sources=sources,
            tools_used=tools_used,
        )
        ai_brief, llm_status, external_api_calls, prompt_chars, completion_chars, tools_used = _run_llm(
            client=mistral,
            context=context,
            tools_used=tools_used,
            external_api_calls=external_api_calls,
        )
        return _finish(
            monitoring_id=monitoring_id,
            started_at=started_at,
            status="ok",
            input_type="cve",
            risk_level=risk_score["risk_level"],
            findings=findings[: request.max_results],
            sources=sources,
            tools_used=tools_used,
            guardrails=guardrails,
            external_api_calls=external_api_calls,
            risk_score=risk_score,
            ai_brief=ai_brief,
            llm_status=llm_status,
            prompt_chars=prompt_chars,
            completion_chars=completion_chars,
        )

    package_name, version, ecosystem = _detect_package(request)
    if package_name and version and ecosystem:
        normalized_ecosystem = normalize_ecosystem(ecosystem)
        tools_used.append("osv_tool")
        external_api_calls += 1
        findings = query_osv(package_name, version, normalized_ecosystem)
        if request.include_github_advisories:
            tools_used.append("github_advisory_tool")
            external_api_calls += 1
            findings.extend(query_github_advisories(package_name, normalized_ecosystem))
        findings = _dedupe_findings(findings)
        risk_score = score_risk(findings)
        sources = _sources_from_findings(
            findings,
            [Source(title="OSV package query", url=OSV_QUERY_URL, source_name="OSV")],
        )
        if request.include_github_advisories:
            sources.append(
                Source(
                    title="GitHub Global Security Advisories",
                    url=GITHUB_ADVISORIES_URL,
                    source_name="GitHub Advisory Database",
                )
            )
        subject = f"{package_name} {version} in {normalized_ecosystem}"
        context = _structured_context(
            request=request,
            input_type="package",
            subject=subject,
            findings=findings,
            risk_score=risk_score,
            sources=sources,
            tools_used=tools_used,
        )
        ai_brief, llm_status, external_api_calls, prompt_chars, completion_chars, tools_used = _run_llm(
            client=mistral,
            context=context,
            tools_used=tools_used,
            external_api_calls=external_api_calls,
        )
        return _finish(
            monitoring_id=monitoring_id,
            started_at=started_at,
            status="ok",
            input_type="package",
            risk_level=risk_score["risk_level"],
            findings=findings[: request.max_results],
            sources=sources,
            tools_used=tools_used,
            guardrails=guardrails,
            external_api_calls=external_api_calls,
            risk_score=risk_score,
            ai_brief=ai_brief,
            llm_status=llm_status,
            prompt_chars=prompt_chars,
            completion_chars=completion_chars,
        )

    missing: list[str] = []
    if not package_name:
        missing.append("package_name or cve_id")
    if package_name and not version:
        missing.append("version")
    if package_name and not ecosystem:
        missing.append("ecosystem")
    if not missing:
        missing = ["a CVE ID, or package_name plus version plus ecosystem"]

    risk_score = {
        "risk_level": "unknown",
        "numeric_score": None,
        "reasons": [f"Missing required input: {', '.join(missing)}."],
        "confidence": "high",
        "recommended_actions": [
            "For package checks, provide package_name, version, and ecosystem such as PyPI, npm, Maven, Go, crates.io, NuGet, or RubyGems.",
            "For CVE checks, provide a CVE ID such as CVE-2023-4863.",
        ],
    }
    context = _structured_context(
        request=request,
        input_type="unknown",
        subject="incomplete request",
        findings=[],
        risk_score=risk_score,
        sources=_base_sources(),
        tools_used=[],
    )
    ai_brief, llm_status, external_api_calls, prompt_chars, completion_chars, tools_used = _run_llm(
        client=mistral,
        context=context,
        tools_used=[],
        external_api_calls=0,
    )
    return _finish(
        monitoring_id=monitoring_id,
        started_at=started_at,
        status="ok",
        input_type="unknown",
        risk_level="unknown",
        findings=[],
        sources=_base_sources(),
        tools_used=tools_used,
        guardrails=guardrails,
        external_api_calls=external_api_calls,
        risk_score=risk_score,
        ai_brief=ai_brief,
        llm_status=llm_status,
        prompt_chars=prompt_chars,
        completion_chars=completion_chars,
    )
