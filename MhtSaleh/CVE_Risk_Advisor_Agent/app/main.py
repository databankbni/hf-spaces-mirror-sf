from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.agent import run_agent
from app.monitoring import monitoring_summary
from app.schemas import AgentRequest, AgentResponse
from app.tools.mistral_llm import MistralClient


BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="CVE Risk Advisor Agent",
    description="A defensive vulnerability risk advisor using OSV, NVD, optional GitHub advisories, and Mistral.",
    version="2.0.0",
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


@app.get("/", response_class=HTMLResponse)
def root(request: Request) -> HTMLResponse:
    mistral = MistralClient()
    return templates.TemplateResponse( request=request, name="index.html", context={
            "request": request,
            "mistral_enabled": mistral.is_enabled(),
            "mistral_model": mistral.model,
        },
    )


@app.get("/health")
def health() -> dict[str, object]:
    mistral = MistralClient()
    return {
        "status": "healthy",
        "app": "CVE Risk Advisor Agent",
        "mistral": {
            "enabled": mistral.is_enabled(),
            "model": mistral.model,
            "status": "enabled" if mistral.is_enabled() else "LLM disabled: missing MISTRAL_API_KEY",
        },
        "tools": {
            "osv": "available",
            "nvd": "available",
            "github_advisories": "optional",
        },
    }


@app.post("/agent", response_model=AgentResponse)
def agent_endpoint(request: AgentRequest) -> AgentResponse:
    return run_agent(request)


@app.get("/metrics")
def metrics() -> dict[str, object]:
    return monitoring_summary()

