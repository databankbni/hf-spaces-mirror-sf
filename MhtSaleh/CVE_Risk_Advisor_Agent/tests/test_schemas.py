import pytest
from pydantic import ValidationError

from app.schemas import AgentRequest, AgentResponse


def test_agent_request_defaults() -> None:
    request = AgentRequest(query="Explain CVE-2023-4863")
    assert request.include_github_advisories is False
    assert request.max_results == 10


def test_agent_request_max_results_bounds() -> None:
    with pytest.raises(ValidationError):
        AgentRequest(query="test", max_results=21)


def test_agent_response_schema_accepts_valid_payload() -> None:
    response = AgentResponse(
        monitoring_id="req_test",
        status="ok",
        input_type="unknown",
        risk_level="unknown",
        summary="Need more information.",
        findings=[],
        recommended_actions=[],
        ai_brief={
            "executive_summary": "Need more information.",
            "risk_explanation": "Input is incomplete.",
            "recommended_actions": [],
            "technical_details": [],
            "limitations": [],
        },
        risk_score={
            "risk_level": "unknown",
            "numeric_score": None,
            "reasons": [],
            "confidence": "high",
            "recommended_actions": [],
        },
        sources=[{"title": "OSV API", "url": "https://api.osv.dev/v1/query", "source_name": "OSV"}],
        tools_used=[],
        guardrails={"allowed": True, "reasons": []},
        cost_estimate={"external_api_calls": 0, "prompt_chars": 0, "completion_chars": 0},
        llm_status={"enabled": False, "used": False, "model": "mistral-small-latest", "fallback_reason": "missing key"},
        latency_ms=1,
        limitations=[],
    )
    assert response.cost_estimate.estimated_cost_usd == 0.0
    assert response.cost_estimate.cost_type == "free_mistral_api_and_public_security_apis"
