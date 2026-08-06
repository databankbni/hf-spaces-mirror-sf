"""Commercial lead-intelligence fields for the RapidAPI product.

These helpers turn raw audit signals into fields a buyer can route, sort,
and act on inside CRM/no-code workflows.
"""
from __future__ import annotations

from typing import Any, Dict, List


def compute_confidence(data: Dict[str, Any]) -> int:
    """Estimate how reliable/actionable this enrichment result is (0-100)."""
    signals = data.get("signals") or {}
    issue = signals.get("fetchIssueType")
    score = 35

    if issue == "ok":
        score += 30
    elif issue in {"blocked_or_forbidden", "timeout"}:
        score += 5
    elif issue in {"dns_failed", "not_found", "ssl_error"}:
        score += 20
    elif issue in {"fetch_error", "connection_error", "server_error", "client_error"}:
        score -= 5

    if data.get("checkedPages"):
        score += min(15, len(data.get("checkedPages") or []) * 5)
    if data.get("publicEmails"):
        score += 10
    if data.get("publicPhones"):
        score += 8
    if data.get("socialLinks"):
        score += 6
    if signals.get("bodyTextSample"):
        score += 4
    if issue == "blocked_or_forbidden":
        score = min(score, 55)
    if data.get("error"):
        score -= 10
    return max(0, min(100, int(score)))


def classify_lead_tier(opportunity_score: int, confidence_score: int) -> str:
    """Return a simple CRM tier for prioritization."""
    if opportunity_score >= 55 and confidence_score >= 55:
        return "hot"
    if opportunity_score >= 35 and confidence_score >= 45:
        return "warm"
    if opportunity_score >= 15 and confidence_score >= 50:
        return "nurture"
    if confidence_score < 35:
        return "manual_review"
    return "low_priority"


def recommended_offer(data: Dict[str, Any]) -> str:
    signals = data.get("signals") or {}
    issue = signals.get("fetchIssueType")
    category = (data.get("category") or "business").replace("_", " ")

    if issue == "dns_failed":
        return "Website recovery / DNS repair audit"
    if issue == "not_found":
        return "Broken website repair or rebuild"
    if issue == "ssl_error" or not signals.get("hasHttps", True):
        return "Website trust and HTTPS/security fix"
    if issue == "blocked_or_forbidden":
        return "Manual website review before outreach"
    if signals.get("missingMobileViewport"):
        return "Mobile conversion audit"
    if signals.get("missingMetaDescription"):
        return "Local SEO metadata improvement"
    if signals.get("hasBookingEngineOrBookingCTA") is False and signals.get("pageAvailableForAudit"):
        return f"Conversion CTA improvement for {category}"
    if signals.get("noAnalyticsDetected"):
        return "Tracking and conversion measurement setup"
    if signals.get("hasPublicEmail") or signals.get("hasPublicPhone"):
        return "Actionable outreach lead for local SEO / conversion audit"
    return "Light web-presence review"


def next_best_action(data: Dict[str, Any]) -> str:
    signals = data.get("signals") or {}
    if signals.get("isBlockedOrForbidden"):
        return "Open the site manually and verify whether public signals are hidden by bot protection."
    if signals.get("isDnsFailed") or signals.get("isHttp404"):
        return "Prioritize technical validation, then pitch website repair/rebuild."
    if data.get("publicEmails"):
        return "Add to outreach queue using the public email and mention the top detected website opportunity."
    if data.get("publicPhones"):
        return "Call or enrich via another public source before outreach."
    if data.get("socialLinks"):
        return "Use social/profile URL as secondary contact route or verification signal."
    return "Keep for manual review or enrich with an additional public source."


def add_commercial_fields(data: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy with commercial fields expected by RapidAPI/Gumroad buyers."""
    enriched = dict(data)
    opportunity_score = int(enriched.get("opportunityScore") or 0)
    confidence_score = compute_confidence(enriched)
    enriched["confidenceScore"] = confidence_score
    enriched["leadTier"] = classify_lead_tier(opportunity_score, confidence_score)
    enriched["recommendedOutreachOffer"] = recommended_offer(enriched)
    enriched["nextBestAction"] = next_best_action(enriched)
    enriched["buyerUseCase"] = "local_seo_web_design_lead_qualification"
    enriched["resultSchemaVersion"] = "2026-07-05.2"
    return enriched
