from app.tools.risk_scoring import score_risk


def test_score_none_when_no_findings() -> None:
    result = score_risk([])
    assert result["risk_level"] == "none"
    assert result["numeric_score"] is None


def test_score_critical_from_cvss() -> None:
    result = score_risk([{"id": "CVE-TEST", "cvss_score": 9.8, "severity": "high"}])
    assert result["risk_level"] == "critical"
    assert result["numeric_score"] == 9.8


def test_score_high_from_severity() -> None:
    result = score_risk([{"id": "CVE-TEST", "severity": "high"}])
    assert result["risk_level"] == "high"
    assert result["confidence"] == "medium"


def test_score_unknown_when_only_lookup_failed() -> None:
    result = score_risk([{"id": "OSV_LOOKUP_ERROR", "warning": "lookup_failed"}])
    assert result["risk_level"] == "unknown"
    assert result["confidence"] == "low"
