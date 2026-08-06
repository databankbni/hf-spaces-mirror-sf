# CVE Risk Advisor Agent - Mini Report

## 1. Use case

CVE Risk Advisor Agent helps developers and security students quickly assess known vulnerability risk for a CVE ID or a package version. A user can open the Hugging Face Space, choose a natural query, package check, or CVE check, and receive a structured defensive risk brief with findings, recommended actions, sources, tool traces, latency, and cost metadata.

Example requests include:

- Check `django` version `2.2.0` in PyPI.
- Check `lodash` version `4.17.20` in npm.
- Explain the risk of `CVE-2023-4863`.

## 2. Agent design

The app is an agent-style workflow rather than a simple API wrapper. It performs guardrail checks, detects request type, selects tools, merges results, computes risk locally, asks Mistral to write a brief from sanitized facts, and logs monitoring metadata.

The handler function is `run_agent(request: AgentRequest) -> AgentResponse` in `app/agent.py`.

## 3. Tool integration

The two mandatory factual tools are:

1. OSV API for package/version vulnerability lookup.
2. NVD CVE API 2.0 for direct CVE lookup.

An optional third tool queries GitHub Global Security Advisories when requested. This lookup is unauthenticated and fails gracefully if GitHub rate-limits the request.

All tool calls use `httpx`, explicit timeouts of 8 seconds or less, and bounded retry loops. Results are cached for 6 hours to reduce repeated public API calls.

## 4. Mistral LLM role

Mistral is used only as a writing layer. It does not invent facts or perform vulnerability lookup. The prompt instructs the model to use only structured facts from OSV, NVD, GitHub, and local scoring.

The key is read from `MISTRAL_API_KEY`. The model is read from `MISTRAL_MODEL`, defaulting to `mistral-small-latest`. If the key is missing, the app does not crash. It displays `LLM disabled: missing MISTRAL_API_KEY` and uses a deterministic local summary.

The LLM receives no secrets, logs, environment variables, or hidden prompts.

## 5. Guardrails

The guardrails block exploit writing, payload generation, malware, phishing, credential theft, persistence, privilege escalation instructions, prompt injection, hidden prompt requests, API key extraction, environment variable extraction, personal data lookup, and unrelated requests.

Allowed requests include defensive CVE explanation, package risk assessment, patching advice, mitigation guidance, dependency upgrade guidance, and safe vulnerability summaries.

## 6. Evaluation

The pytest suite is separated into offline unit tests and opt-in integration tests. By default, pytest skips integration tests using:

```ini
addopts = -m "not integration"
```

Unit tests mock OSV, NVD, GitHub, and Mistral so the suite can run offline and finish quickly. The evaluation script `eval/eval.py` is also offline by default and checks app import, schema validation, guardrails, fallback mode, source presence, risk levels, timeout constants, UI file existence, and root HTML behavior.

## 7. Monitoring

Every request writes one JSONL record to `logs/requests.jsonl`. The log includes monitoring ID, timestamp, status, input type, risk level, latency, tools used, block status, block reasons, number of findings, Mistral status, model name, estimated cost, and external API call count.

The `/metrics` endpoint summarizes total requests, blocked requests, failed requests, average latency, tool usage counts, Mistral status, and recent requests. The web UI displays a monitoring preview panel.

## 8. Cost

The app-level estimated cost is `0.0 USD`. The cost type is:

```text
free_mistral_api_and_public_security_apis
```

The prototype uses Mistral free mode and public vulnerability APIs. No paid provider is required. Real production use may require paid plans depending on traffic and rate limits. The response also estimates prompt characters, completion characters, and external API calls.

## 9. Safety limitations

The app is designed for defensive analysis, not offensive exploitation. It refuses exploit code and weaponization instructions. However, public advisory databases can lag new disclosures, package findings do not prove code reachability, and a clean lookup does not prove a package is safe.

The app does not perform dependency tree resolution, lockfile parsing, exploitability analysis, or runtime reachability analysis.

## 10. Future work

Future improvements could include lockfile upload, dependency tree analysis, EPSS scoring, CISA KEV enrichment, richer dashboards, persistent storage, mocked contract tests for third-party API schemas, and deployment screenshots for presentation material.
