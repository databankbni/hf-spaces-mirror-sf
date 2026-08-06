from __future__ import annotations

import json

import httpx

from app.tools import github_advisory_tool, mistral_llm, nvd_tool, osv_tool


class FakeResponse:
    def __init__(self, payload, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            request = httpx.Request("GET", "https://example.test")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("bad status", request=request, response=response)

    def json(self):
        return self._payload


def test_osv_tool_uses_timeout_and_transforms_response(monkeypatch) -> None:
    captured = {}

    def fake_post(url, json, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return FakeResponse(
            {
                "vulns": [
                    {
                        "id": "GHSA-test",
                        "summary": "Test advisory",
                        "details": "Details",
                        "aliases": ["CVE-2099-0001"],
                        "database_specific": {"severity": "HIGH"},
                        "affected": [{"ranges": [{"events": [{"introduced": "0"}, {"fixed": "1.2.3"}]}]}],
                        "references": [{"url": "https://osv.dev/test"}],
                    }
                ]
            }
        )

    monkeypatch.setattr(osv_tool.httpx, "post", fake_post)
    findings = osv_tool.query_osv("pkg-test", "1.0.0", "PyPI")
    assert captured["timeout"] <= 8
    assert findings[0]["id"] == "GHSA-test"
    assert findings[0]["fixed_versions"] == ["1.2.3"]


def test_nvd_tool_uses_timeout_and_transforms_response(monkeypatch) -> None:
    captured = {}

    def fake_get(url, params, headers, timeout):
        captured["url"] = url
        captured["params"] = params
        captured["timeout"] = timeout
        return FakeResponse(
            {
                "vulnerabilities": [
                    {
                        "cve": {
                            "id": "CVE-2099-0002",
                            "descriptions": [{"lang": "en", "value": "NVD description"}],
                            "metrics": {"cvssMetricV31": [{"cvssData": {"baseScore": 9.1}, "baseSeverity": "CRITICAL"}]},
                            "weaknesses": [{"description": [{"value": "CWE-79"}]}],
                            "references": [{"url": "https://nvd.nist.gov/test"}],
                            "published": "2099-01-01T00:00:00.000",
                            "lastModified": "2099-01-02T00:00:00.000",
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr(nvd_tool.httpx, "get", fake_get)
    result = nvd_tool.query_nvd("CVE-2099-0002")
    assert captured["timeout"] <= 8
    assert result is not None
    assert result["cvss_score"] == 9.1
    assert result["severity"] == "critical"


def test_github_tool_rate_limit_returns_warning(monkeypatch) -> None:
    def fake_get(url, params, headers, timeout):
        assert timeout <= 8
        return FakeResponse({"message": "rate limited"}, status_code=429)

    monkeypatch.setattr(github_advisory_tool.httpx, "get", fake_get)
    findings = github_advisory_tool.query_github_advisories("lodash", "npm")
    assert findings[0]["warning"] == "rate_limited"


def test_mistral_fallback_without_api_key(monkeypatch) -> None:
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    client = mistral_llm.MistralClient()
    result = client.generate_risk_brief(
        {
            "input_type": "cve",
            "subject": "CVE-2099-0003",
            "risk_score": {"risk_level": "high", "recommended_actions": ["Patch"]},
            "findings": [],
            "limitations": ["Public data may lag."],
        }
    )
    assert result["llm_used"] is False
    assert result["fallback_reason"] == "LLM disabled: missing MISTRAL_API_KEY"
    assert "LLM disabled" in result["executive_summary"]


def test_mistral_uses_timeout_and_parses_json(monkeypatch) -> None:
    captured = {}
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setenv("MISTRAL_MODEL", "mistral-small-latest")

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["timeout"] = timeout
        content = json_module.dumps(
            {
                "executive_summary": "Summary",
                "risk_explanation": "Explanation",
                "recommended_actions": ["Patch"],
                "technical_details": ["Detail"],
                "limitations": ["Limit"],
            }
        )
        return FakeResponse({"choices": [{"message": {"content": content}}]})

    json_module = json
    monkeypatch.setattr(mistral_llm.httpx, "post", fake_post)
    result = mistral_llm.MistralClient().generate_risk_brief(
        {"input_type": "cve", "subject": "CVE-2099-0004", "risk_score": {"risk_level": "medium"}, "findings": []}
    )
    assert captured["timeout"] <= 8
    assert result["llm_used"] is True
    assert result["executive_summary"] == "Summary"
