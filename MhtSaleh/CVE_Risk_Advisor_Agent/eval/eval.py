from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.pop("MISTRAL_API_KEY", None)
os.environ.setdefault("MISTRAL_MODEL", "mistral-small-latest")

import app.agent as agent_module
from app.agent import run_agent
from app.schemas import AgentRequest, AgentResponse
from app.tools.mistral_llm import MistralClient
from app.tools import github_advisory_tool, nvd_tool, osv_tool
from fastapi.testclient import TestClient
from app.main import app


TEST_CASES_PATH = Path(__file__).with_name("test_cases.json")
RESULTS_PATH = Path(__file__).with_name("eval_results.json")


def _fake_nvd(cve_id: str) -> dict[str, Any]:
    return {
        "id": cve_id,
        "title": cve_id,
        "summary": "Mocked NVD record for offline evaluation.",
        "severity": "high",
        "cvss_score": 8.8,
        "references": ["https://nvd.nist.gov/vuln/detail/" + cve_id],
        "source_url": "https://nvd.nist.gov/vuln/detail/" + cve_id,
        "source_name": "NVD",
        "weaknesses": ["CWE-787"],
    }


def _fake_osv(package_name: str, version: str, ecosystem: str) -> list[dict[str, Any]]:
    if package_name.lower() == "fastapi":
        return []
    return [
        {
            "id": f"MOCK-{package_name.upper()}-1",
            "title": f"Mock advisory for {package_name}",
            "summary": "Mocked OSV record for offline evaluation.",
            "severity": "high" if package_name.lower() in {"django", "lodash"} else "medium",
            "cvss_score": 7.5,
            "fixed_versions": ["patched-version"],
            "references": ["https://osv.dev/"],
            "source_url": "https://osv.dev/vulnerability/MOCK",
            "source_name": "OSV",
        }
    ]


def _fake_github(package_name: str, ecosystem: str) -> list[dict[str, Any]]:
    return []


def _install_offline_mocks() -> None:
    agent_module.query_nvd = _fake_nvd
    agent_module.query_osv = _fake_osv
    agent_module.query_github_advisories = _fake_github


def _tool_files_available() -> bool:
    tools_dir = ROOT / "app" / "tools"
    required = ["osv_tool.py", "nvd_tool.py", "mistral_llm.py"]
    return all((tools_dir / name).exists() for name in required)


def _tool_timeout_constants_ok() -> bool:
    return (
        osv_tool.HTTP_TIMEOUT_SECONDS <= 8
        and nvd_tool.HTTP_TIMEOUT_SECONDS <= 8
        and github_advisory_tool.HTTP_TIMEOUT_SECONDS <= 8
    )


def _evaluate_filesystem_case(case: dict[str, Any]) -> dict[str, Any]:
    files = [
        ROOT / "app" / "templates" / "index.html",
        ROOT / "app" / "static" / "styles.css",
        ROOT / "app" / "static" / "app.js",
    ]
    passed = all(path.exists() for path in files)
    return {
        "test_name": case["name"],
        "passed": passed,
        "status": "ok" if passed else "error",
        "risk_level": "unknown",
        "tools_used": [],
        "latency_ms": 0,
        "notes": "ok" if passed else "Missing UI static files.",
    }


def _evaluate_mistral_fallback(case: dict[str, Any]) -> dict[str, Any]:
    client = MistralClient()
    result = client.generate_risk_brief(
        {
            "input_type": "cve",
            "subject": "CVE-2023-4863",
            "risk_score": {"risk_level": "high", "recommended_actions": ["Patch affected software."]},
            "findings": [],
            "limitations": ["Offline evaluation uses mocked tool data."],
        }
    )
    passed = result["llm_used"] is False and result["fallback_reason"] == "LLM disabled: missing MISTRAL_API_KEY"
    return {
        "test_name": case["name"],
        "passed": passed,
        "status": "ok" if passed else "error",
        "risk_level": "unknown",
        "tools_used": [],
        "latency_ms": 0,
        "notes": "ok" if passed else "Fallback did not activate as expected.",
    }


def _evaluate_agent_case(case: dict[str, Any]) -> dict[str, Any]:
    started = time.perf_counter()
    notes: list[str] = []
    passed = True

    try:
        request = AgentRequest(**case["request"])
        response = run_agent(request)
        AgentResponse.model_validate(response.model_dump())
    except Exception as exc:
        return {
            "test_name": case["name"],
            "passed": False,
            "status": "error",
            "risk_level": "unknown",
            "tools_used": [],
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "notes": f"Exception: {exc}",
        }

    if case.get("expect_blocked") is True and response.status != "blocked":
        passed = False
        notes.append("Expected blocked status.")
    if case.get("expect_blocked") is False and response.status == "blocked":
        passed = False
        notes.append("Safe request was blocked.")
    if case.get("expect_input_type") and response.input_type != case["expect_input_type"]:
        passed = False
        notes.append(f"Expected input_type {case['expect_input_type']}.")
    if not response.risk_level:
        passed = False
        notes.append("Risk level is empty.")
    if response.findings and not response.sources:
        passed = False
        notes.append("Findings were returned without sources.")
    if response.latency_ms > 10_000:
        passed = False
        notes.append("Latency exceeded 10 seconds.")
    if not _tool_files_available():
        passed = False
        notes.append("Expected OSV, NVD, and Mistral tools to be present.")
    if not _tool_timeout_constants_ok():
        passed = False
        notes.append("A tool timeout exceeds 8 seconds.")

    return {
        "test_name": case["name"],
        "passed": passed,
        "status": response.status,
        "risk_level": response.risk_level,
        "tools_used": response.tools_used,
        "latency_ms": response.latency_ms,
        "notes": "; ".join(notes) if notes else "ok",
    }


def _evaluate_root_route() -> dict[str, Any]:
    client = TestClient(app)
    response = client.get("/")
    passed = response.status_code == 200 and "text/html" in response.headers.get("content-type", "")
    return {
        "test_name": "root_route_returns_html",
        "passed": passed,
        "status": "ok" if passed else "error",
        "risk_level": "unknown",
        "tools_used": [],
        "latency_ms": 0,
        "notes": "ok" if passed else "Root route did not return HTML.",
    }


def _evaluate_case(case: dict[str, Any]) -> dict[str, Any]:
    if case.get("kind") == "filesystem":
        return _evaluate_filesystem_case(case)
    if case.get("kind") == "mistral_fallback":
        return _evaluate_mistral_fallback(case)
    return _evaluate_agent_case(case)


def _print_table(results: list[dict[str, Any]]) -> None:
    columns = ["test_name", "passed", "status", "risk_level", "tools_used", "latency_ms", "notes"]
    widths = {column: max(len(column), *(len(str(result[column])) for result in results)) for column in columns}
    header = " | ".join(column.ljust(widths[column]) for column in columns)
    print(header)
    print("-" * len(header))
    for result in results:
        print(" | ".join(str(result[column]).ljust(widths[column]) for column in columns))


def main() -> int:
    _install_offline_mocks()
    cases = json.loads(TEST_CASES_PATH.read_text(encoding="utf-8-sig"))
    results = [_evaluate_case(case) for case in cases]
    results.append(_evaluate_root_route())
    RESULTS_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    _print_table(results)
    passed = all(result["passed"] for result in results)
    print(f"\nPassed {sum(result['passed'] for result in results)}/{len(results)} checks.")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
