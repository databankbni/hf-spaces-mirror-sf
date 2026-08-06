from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


RiskLevel = Literal["none", "low", "medium", "high", "critical", "unknown"]
AgentStatus = Literal["ok", "blocked", "error"]
InputType = Literal["package", "cve", "unknown"]
Confidence = Literal["low", "medium", "high"]


class AgentRequest(BaseModel):
    query: str = Field(default="", description="Natural-language vulnerability risk question.")
    package_name: str | None = Field(default=None, description="Software package name.")
    version: str | None = Field(default=None, description="Software package version.")
    ecosystem: str | None = Field(default=None, description="Package ecosystem, such as PyPI or npm.")
    cve_id: str | None = Field(default=None, description="CVE identifier, for example CVE-2023-4863.")
    include_github_advisories: bool = Field(default=False, description="Also query GitHub advisories when possible.")
    max_results: int = Field(default=10, ge=1, le=20, description="Maximum findings returned.")

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        return value.strip()

    @field_validator("package_name", "version", "ecosystem", "cve_id")
    @classmethod
    def strip_optional_strings(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class GuardrailResult(BaseModel):
    allowed: bool
    reasons: list[str] = Field(default_factory=list)


class Source(BaseModel):
    title: str
    url: str
    source_name: str


class CostEstimate(BaseModel):
    estimated_cost_usd: float = 0.0
    cost_type: str = "free_mistral_api_and_public_security_apis"
    external_api_calls: int = 0
    prompt_chars: int = 0
    completion_chars: int = 0
    note: str = (
        "This prototype uses Mistral free mode and public vulnerability APIs. No paid provider "
        "is required. Real production usage may require a paid plan depending on rate limits."
    )


class Finding(BaseModel):
    id: str
    title: str | None = None
    summary: str | None = None
    severity: str | None = None
    cvss_score: float | None = None
    aliases: list[str] = Field(default_factory=list)
    affected_ranges: list[Any] = Field(default_factory=list)
    fixed_versions: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    source_url: str | None = None
    source_name: str | None = None
    published: str | None = None
    modified: str | None = None
    weaknesses: list[str] = Field(default_factory=list)
    warning: str | None = None


class RiskScore(BaseModel):
    risk_level: RiskLevel
    numeric_score: float | None = None
    reasons: list[str] = Field(default_factory=list)
    confidence: Confidence = "medium"
    recommended_actions: list[str] = Field(default_factory=list)


class LLMBrief(BaseModel):
    executive_summary: str
    risk_explanation: str
    recommended_actions: list[str] = Field(default_factory=list)
    technical_details: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class LLMStatus(BaseModel):
    enabled: bool
    used: bool
    model: str
    fallback_reason: str | None = None


class AgentResponse(BaseModel):
    monitoring_id: str
    status: AgentStatus
    input_type: InputType
    risk_level: RiskLevel
    summary: str
    findings: list[Finding] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    ai_brief: LLMBrief | None = None
    risk_score: RiskScore | None = None
    sources: list[Source] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    guardrails: GuardrailResult
    cost_estimate: CostEstimate
    llm_status: LLMStatus | None = None
    latency_ms: int
    limitations: list[str] = Field(default_factory=list)
