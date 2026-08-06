from __future__ import annotations

from typing import Any


SEVERITY_RANKS = {
    "none": 0,
    "low": 1,
    "moderate": 2,
    "medium": 2,
    "important": 3,
    "high": 3,
    "critical": 4,
}
RISK_LEVELS = ["none", "low", "medium", "high", "critical"]


def _numeric_score(finding: dict[str, Any]) -> float | None:
    score = finding.get("cvss_score")
    try:
        numeric = float(score) if score is not None else None
    except (TypeError, ValueError):
        return None
    if numeric is None or numeric < 0 or numeric > 10:
        return None
    return numeric


def _score_to_rank(score: float | None) -> int:
    if score is None:
        return 0
    if score >= 9.0:
        return 4
    if score >= 7.0:
        return 3
    if score >= 4.0:
        return 2
    if score > 0:
        return 1
    return 0


def _finding_rank(finding: dict[str, Any]) -> int:
    severity = str(finding.get("severity") or "").lower()
    severity_rank = SEVERITY_RANKS.get(severity, 0)
    return max(severity_rank, _score_to_rank(_numeric_score(finding)))


def score_risk(findings: list[dict[str, Any]]) -> dict[str, Any]:
    if not findings:
        return {
            "risk_level": "none",
            "numeric_score": None,
            "reasons": ["No known vulnerabilities were returned by the selected public data sources."],
            "confidence": "medium",
            "recommended_actions": [
                "Keep dependencies updated and continue monitoring for newly published advisories.",
                "Confirm the package name, ecosystem, and version are correct.",
            ],
        }

    warnings = [finding for finding in findings if finding.get("warning")]
    actionable = [finding for finding in findings if not finding.get("warning")]
    if warnings and not actionable:
        return {
            "risk_level": "unknown",
            "numeric_score": None,
            "reasons": ["The lookup did not complete successfully, so risk could not be determined."],
            "confidence": "low",
            "recommended_actions": [
                "Retry later or check the referenced public source manually.",
                "Use official vendor and package maintainer advisories before making a release decision.",
            ],
        }

    scores = [_numeric_score(finding) for finding in actionable]
    numeric_score = max((score for score in scores if score is not None), default=None)
    max_rank = max((_finding_rank(finding) for finding in actionable), default=0)
    if max_rank == 0 and actionable:
        max_rank = 1

    risk_level = RISK_LEVELS[max_rank]
    reasons = [f"{len(actionable)} vulnerability finding(s) were returned by public advisory sources."]
    if numeric_score is not None:
        reasons.append(f"Highest available CVSS score is {numeric_score}.")
    if risk_level in {"critical", "high"}:
        reasons.append("At least one finding has high-impact severity or CVSS score.")
    elif risk_level == "medium":
        reasons.append("At least one finding has moderate impact indicators.")
    elif risk_level == "low":
        reasons.append("Findings exist, but strong severity or CVSS data was not available.")

    confidence = "high" if numeric_score is not None else "medium"
    if warnings:
        confidence = "medium" if confidence == "high" else "low"
        reasons.append("One or more optional lookups returned a warning and were excluded from scoring.")

    recommended_actions = [
        "Upgrade to a patched version if one is listed by the advisory source.",
        "Review exploitability in your environment, including exposure, authentication, and reachable code paths.",
        "Prioritize remediation according to severity, asset criticality, and whether the vulnerable component is deployed.",
    ]
    if risk_level in {"critical", "high"}:
        recommended_actions.insert(0, "Treat this as urgent for internet-facing or production systems.")

    return {
        "risk_level": risk_level,
        "numeric_score": numeric_score,
        "reasons": reasons,
        "confidence": confidence,
        "recommended_actions": recommended_actions,
    }
