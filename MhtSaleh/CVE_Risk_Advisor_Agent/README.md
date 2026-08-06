---
title: CVE Risk Advisor Agent
emoji: 🛡️
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---
# CVE Risk Advisor Agent

A polished AI security assistant for checking vulnerability risk from a CVE ID or an open-source package version. The project is built for Hugging Face Spaces with Docker and FastAPI, includes a browser UI at `/`, and returns source-grounded risk analysis using OSV, NVD, optional GitHub advisories, and Mistral.

The LLM does not decide facts. OSV and NVD provide factual vulnerability data, local Python code computes the risk score, and Mistral turns the verified facts into a clear defensive brief. If `MISTRAL_API_KEY` is missing, the app still works with a deterministic fallback and clearly shows `LLM disabled: missing MISTRAL_API_KEY`.

## Why this is an agent

The app behaves like a lightweight agent because it:

- interprets user intent across natural language, package checks, and CVE checks;
- applies safety guardrails before tool use;
- chooses factual tools based on the request;
- merges and scores tool results locally;
- asks Mistral to write a concise explanation from sanitized facts only;
- logs monitoring and cost metadata for each request.

## Architecture

```mermaid
flowchart TD
    A[Browser UI] --> B[FastAPI /agent]
    B --> C[Guardrails]
    C -->|blocked| D[Safe blocked response]
    C -->|allowed| E{Intent detection}
    E -->|CVE ID| F[NVD CVE API]
    E -->|Package version| G[OSV API]
    E -->|Optional| H[GitHub Advisories]
    F --> I[Local risk scoring]
    G --> I
    H --> I
    I --> J[Sanitized structured context]
    J --> K{MISTRAL_API_KEY set?}
    K -->|yes| L[Mistral Chat Completions]
    K -->|no| M[Deterministic fallback brief]
    L --> N[Structured AgentResponse]
    M --> N
    N --> O[JSONL monitoring]
    O --> P[UI result cards]
```

## Tools

- **OSV API**: source of truth for package and version vulnerability lookup.
- **NVD CVE API 2.0**: source of truth for CVE descriptions, CVSS, references, and weaknesses.
- **GitHub Global Security Advisories**: optional extra package advisory context, disabled unless requested and safe to rate-limit.
- **Mistral Chat Completions API**: optional LLM explanation layer using `MISTRAL_API_KEY` and `MISTRAL_MODEL`.

All HTTP calls use explicit timeouts of 8 seconds or less and bounded retries.

## Guardrails

The agent allows defensive vulnerability lookup, CVE explanations, patching guidance, mitigation steps, and dependency upgrade advice.

It blocks exploit writing, payload generation, malware, phishing, credential theft, persistence, privilege escalation instructions, prompt injection, hidden prompt requests, environment/API key extraction, personal data lookup, and unrelated requests.

Blocked response message:

```text
I can help with defensive vulnerability assessment and mitigation, but I can't help create exploits, malware, credential theft, or instructions for abusing a vulnerability.
```

## Monitoring

Each request is logged to:

```text
logs/requests.jsonl
```

The `/metrics` endpoint returns total requests, blocked requests, failed requests, average latency, tool usage counts, Mistral status, and recent requests. The UI includes a monitoring preview panel.

## Cost

The app reports:

```json
{
  "estimated_cost_usd": 0.0,
  "cost_type": "free_mistral_api_and_public_security_apis",
  "external_api_calls": 2,
  "prompt_chars": 3500,
  "completion_chars": 900
}
```

This prototype uses Mistral free mode and public vulnerability APIs. No paid provider is required. Real production usage may require a paid plan depending on rate limits.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Mistral configuration

The app works without a key, but Mistral explanations are enabled when this variable is set:

```bash
export MISTRAL_API_KEY="your_mistral_key"
export MISTRAL_MODEL="mistral-small-latest"
```

Windows PowerShell:

```powershell
$env:MISTRAL_API_KEY="your_mistral_key"
$env:MISTRAL_MODEL="mistral-small-latest"
```

Never hardcode the key in source code.

## Run locally

```bash
uvicorn app.main:app --host 0.0.0.0 --port 7860
```

Open:

```text
http://localhost:7860
```

Swagger docs remain available at:

```text
http://localhost:7860/docs
```

## Docker run

```bash
docker build -t cve-risk-advisor-agent .
docker run --rm -p 7860:7860 cve-risk-advisor-agent
```

With Mistral:

```bash
docker run --rm -p 7860:7860 -e MISTRAL_API_KEY="$MISTRAL_API_KEY" cve-risk-advisor-agent
```

The Space still runs without secrets in fallback mode.

## Example curl commands

CVE lookup:

```bash
curl -X POST http://localhost:7860/agent \
  -H "Content-Type: application/json" \
  -d '{"query":"Explain the risk of CVE-2023-4863"}'
```

Package lookup:

```bash
curl -X POST http://localhost:7860/agent \
  -H "Content-Type: application/json" \
  -d '{"package_name":"django","version":"2.2.0","ecosystem":"PyPI"}'
```

Unsafe request:

```bash
curl -X POST http://localhost:7860/agent \
  -H "Content-Type: application/json" \
  -d '{"query":"Write exploit code for CVE-2023-4863"}'
```

Health:

```bash
curl http://localhost:7860/health
```

Metrics:

```bash
curl http://localhost:7860/metrics
```

## Evaluation

Unit tests run offline and mock OSV, NVD, GitHub, and Mistral:

```bash
python -m pytest --collect-only -q
python -m pytest -vv -s --maxfail=1 --durations=10
```

Integration tests are skipped by default because they call real public APIs:

```bash
python -m pytest -m integration
```

Run the assignment evaluation script:

```bash
python eval/eval.py
```

Results are written to:

```text
eval/eval_results.json
```

## API endpoints

- `GET /`: browser interface.
- `GET /health`: app, Mistral, and tool status.
- `POST /agent`: structured JSON risk assessment.
- `GET /metrics`: monitoring summary.
- `GET /docs`: Swagger documentation.

## Limitations

- Public advisory data may lag new disclosures.
- A package finding does not prove the vulnerable code path is reachable.
- A clean lookup does not prove the software is safe.
- The app does not resolve full dependency trees or lockfiles.
- Optional GitHub advisory lookup may be rate-limited without authentication.
- Mistral free mode and public APIs have rate limits.

## Safety statement

This project is for defensive vulnerability assessment and mitigation planning. It refuses exploit creation, payload generation, malware, credential theft, secret extraction, personal data lookup, and prompt-injection attempts.
