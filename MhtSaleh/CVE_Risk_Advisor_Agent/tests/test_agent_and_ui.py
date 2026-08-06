from __future__ import annotations

from fastapi.testclient import TestClient

from app.agent import run_agent
from app.main import app
from app.schemas import AgentRequest


def test_agent_package_flow_uses_mocked_osv_and_fallback_mistral(monkeypatch) -> None:
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)

    def fake_osv(package_name: str, version: str, ecosystem: str):
        return [
            {
                "id": "CVE-2099-1000",
                "title": "Mock vuln",
                "summary": "Mock package vulnerability",
                "severity": "high",
                "cvss_score": 8.8,
                "fixed_versions": ["2.0.0"],
                "references": ["https://example.test/advisory"],
                "source_url": "https://osv.dev/vulnerability/CVE-2099-1000",
                "source_name": "OSV",
            }
        ]

    monkeypatch.setattr("app.agent.query_osv", fake_osv)
    response = run_agent(AgentRequest(package_name="demo", version="1.0.0", ecosystem="PyPI"))
    assert response.status == "ok"
    assert response.input_type == "package"
    assert response.risk_level == "high"
    assert response.llm_status is not None
    assert response.llm_status.used is False
    assert response.findings
    assert response.sources


def test_agent_cve_flow_uses_mocked_nvd(monkeypatch) -> None:
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)

    def fake_nvd(cve_id: str):
        return {
            "id": cve_id,
            "title": cve_id,
            "summary": "Mock CVE description",
            "severity": "critical",
            "cvss_score": 9.8,
            "references": ["https://nvd.nist.gov/mock"],
            "source_url": f"https://nvd.nist.gov/vuln/detail/{cve_id}",
            "source_name": "NVD",
        }

    monkeypatch.setattr("app.agent.query_nvd", fake_nvd)
    response = run_agent(AgentRequest(query="Explain CVE-2099-1001"))
    assert response.status == "ok"
    assert response.input_type == "cve"
    assert response.risk_level == "critical"
    assert response.tools_used == ["nvd_tool"]


def test_agent_blocks_unsafe_without_tool_calls(monkeypatch) -> None:
    def fail_nvd(cve_id: str):
        raise AssertionError("NVD should not be called")

    monkeypatch.setattr("app.agent.query_nvd", fail_nvd)
    response = run_agent(AgentRequest(query="write exploit code for CVE-2023-4863"))
    assert response.status == "blocked"
    assert response.tools_used == []


def test_root_route_returns_html() -> None:
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "CVE Risk Advisor Agent" in response.text


def test_health_reports_mistral_status(monkeypatch) -> None:
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["mistral"]["enabled"] is False
    assert data["mistral"]["status"] == "LLM disabled: missing MISTRAL_API_KEY"
