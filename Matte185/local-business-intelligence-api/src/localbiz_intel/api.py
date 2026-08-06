"""FastAPI app for RapidAPI-style deployment.

The API audits only public business websites. It does not log in, bypass
paywalls, or collect private/account-gated data.
"""
from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, Query
from pydantic import BaseModel, Field

from .insights import add_commercial_fields
from .scanner_core import BusinessRecord, audit_business

app = FastAPI(
    title="Local Business Intelligence API",
    version="0.1.0",
    description="Public website/contact/SEO/conversion enrichment for local-business lead qualification.",
)


class EnrichRequest(BaseModel):
    url: str = Field(..., description="Public business website URL or domain")
    businessName: Optional[str] = Field(None, description="Optional known business name")
    category: Optional[str] = Field("local_business", description="Business vertical/category")
    location: Optional[str] = Field("", description="Optional city/market label")
    phone: Optional[str] = Field(None, description="Optional known public phone")
    includeContactExtraction: bool = True
    includeWebsiteAudit: bool = True
    language: str = Field("en", description="Sales angle language: en or it")


def enrich_payload(payload: EnrichRequest) -> dict:
    record = BusinessRecord(
        source="api_input",
        osm_type="api",
        osm_id=0,
        businessName=payload.businessName or payload.url,
        category=payload.category or "local_business",
        location=payload.location or "",
        address=None,
        phone=payload.phone,
        website=payload.url,
        lat=None,
        lon=None,
    )
    result = audit_business(record, config={
        "includeContactExtraction": payload.includeContactExtraction,
        "includeWebsiteAudit": payload.includeWebsiteAudit,
        "language": payload.language,
    })
    data = result.__dict__.copy()
    data["apiProduct"] = "local-business-intelligence-api"
    data["complianceNote"] = "Only public web pages were fetched; no login, paywall bypass, or private data access."
    return add_commercial_fields(data)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "service": "local-business-intelligence-api", "version": "0.1.0"}


@app.post("/enrich")
def enrich_post(payload: EnrichRequest) -> dict:
    return enrich_payload(payload)


@app.get("/enrich")
def enrich_get(
    url: str = Query(..., description="Public business website URL or domain"),
    businessName: Optional[str] = None,
    category: str = "local_business",
    location: str = "",
    language: str = "en",
) -> dict:
    return enrich_payload(EnrichRequest(
        url=url,
        businessName=businessName,
        category=category,
        location=location,
        language=language,
    ))
