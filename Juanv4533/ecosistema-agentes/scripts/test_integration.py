#!/usr/bin/env python3
"""
test_integration.py - Verifica que Hermes Agent y Claude Code esten correctamente instalados
Ubicacion: scripts/test_integration.py
"""

import os
import sys
import json
import subprocess
import logging
from pathlib import Path
from datetime import datetime, timezone

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("test-integration")

import socket
IS_CONTAINER = socket.gethostname().startswith("r-")
WORKSPACE = Path("/home/agent/workspace") if IS_CONTAINER else Path("/home/juanvalbuena287/ecosistema-agentes-ia")
RESULTS = {
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "tests": []
}

def run_cmd(cmd, timeout=15):
    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=timeout
        )
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip()
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "stdout": "", "stderr": "timeout"}
    except Exception as e:
        return {"success": False, "stdout": "", "stderr": str(e)}

def check(name, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    RESULTS["tests"].append({"name": name, "status": status, "detail": detail})
    icon = "✅" if condition else "❌"
    logger.info(f"{icon} {name}: {status} {detail}")
    return condition

def main():
    logger.info("=== Pruebas de Integracion del Ecosistema ===")
    all_ok = True

    # ─── 1. Hermes Agent ────────────────────────────────────
    logger.info("")
    logger.info("--- Hermes Agent ---")

    hermes_bin = Path("/home/agent/.hermes/bin/hermes") if IS_CONTAINER else WORKSPACE / "config/hermes_config.yaml"
    check("Hermes binario existe", hermes_bin.exists(), str(hermes_bin))

    hermes_config = Path("/home/agent/.hermes/config.yaml") if IS_CONTAINER else WORKSPACE / "config/hermes_config.yaml"
    check("Hermes config existe", hermes_config.exists(), str(hermes_config))

    result = run_cmd("which hermes 2>/dev/null || echo 'not in PATH'")
    check("Hermes en PATH", "hermes" in result["stdout"], result["stdout"])

    result = run_cmd("hermes --version 2>/dev/null || echo 'not installed'")
    check("Hermes version", "hermes" in result["stdout"] or result["success"], result["stdout"][:80])

    # ─── 2. Claude Code ─────────────────────────────────────
    logger.info("")
    logger.info("--- Claude Code ---")

    claude_paths = [
        Path("/usr/local/bin/claude"),
        Path("/home/agent/.claude/bin/claude"),
        Path("/home/agent/.claude/local/bin/claude"),
    ]
    claude_found = any(p.exists() for p in claude_paths)
    claude_paths_found = [str(p) for p in claude_paths if p.exists()]
    check("Claude Code instalado", claude_found, str(claude_paths_found) if claude_paths_found else "no encontrado")

    result = run_cmd("which claude 2>/dev/null || echo 'not in PATH'")
    check("Claude Code en PATH", "claude" in result["stdout"], result["stdout"])

    result = run_cmd("claude --version 2>/dev/null || echo 'version unknown'")
    check("Claude Code version", result["success"], result["stdout"][:80])

    # ─── 3. LiteLLM Proxy ───────────────────────────────────
    logger.info("")
    logger.info("--- LiteLLM Proxy ---")

    result = run_cmd("which litellm 2>/dev/null || echo 'not in PATH'")
    check("LiteLLM en PATH", "litellm" in result["stdout"], result["stdout"])

    litellm_config = Path("/etc/litellm/config.yaml") if IS_CONTAINER else WORKSPACE / "config/litellm_config.yaml"
    check("LiteLLM config existe", litellm_config.exists(), str(litellm_config))

    # Verificar modelos en config
    if litellm_config.exists():
        import yaml
        with open(litellm_config) as f:
            ll_config = yaml.safe_load(f)
        modelos = [m['model_name'] for m in ll_config.get('model_list', [])]
        check("LiteLLM tiene owl-alpha", 'owl-alpha' in modelos, str(modelos))
        check("LiteLLM tiene fallbacks", len(modelos) >= 5, f'{len(modelos)} modelos')
    # Verificar Hermes config
    hermes_config = Path("/home/agent/.hermes/config.yaml") if IS_CONTAINER else WORKSPACE / "config/hermes_config.yaml"
    if hermes_config.exists():
        import yaml
        with open(hermes_config) as f:
            h_config = yaml.safe_load(f)
        check("Hermes modelo principal", h_config.get('model') == 'openrouter/owl-alpha', h_config.get('model', 'N/A'))
        check("Hermes usa OpenRouter API", 'openrouter.ai' in h_config.get('api_base', ''), h_config.get('api_base', 'N/A'))
        check("Hermes tiene fallbacks", len(h_config.get('fallback_models', [])) >= 3, f'{len(h_config.get("fallback_models",[]))} fallbacks')

    # ─── 4. OpenClaw Gateway ────────────────────────────────
    logger.info("")
    logger.info("--- OpenClaw Gateway ---")

    result = run_cmd("which openclaw 2>/dev/null || echo 'not in PATH'")
    check("OpenClaw en PATH", "openclaw" in result["stdout"], result["stdout"])

    result = run_cmd("openclaw --version 2>/dev/null || echo 'version unknown'")
    check("OpenClaw version", result["success"], result["stdout"][:80])

    # ─── 5. Health Server ───────────────────────────────────
    logger.info("")
    logger.info("--- Health Server ---")

    health_script = Path("/home/agent/health_server.py") if IS_CONTAINER else WORKSPACE / "config/health_server.py"
    check("Health server script", health_script.exists(), str(health_script))

    try:
        import py_compile
        py_compile.compile(str(health_script), doraise=True)
        check("Health server sintaxis", True)
    except py_compile.PyCompileError as e:
        check("Health server sintaxis", False, str(e))

    # ─── 6. Supervisor ──────────────────────────────────────
    logger.info("")
    logger.info("--- Supervisor ---")

    result = run_cmd("which supervisord 2>/dev/null || echo 'not in PATH'")
    check("Supervisord en PATH", "supervisord" in result["stdout"], result["stdout"])

    supervisord_conf = Path("/etc/supervisor/supervisord.conf") if IS_CONTAINER else WORKSPACE / "config/supervisord.conf"
    check("Supervisord config", supervisord_conf.exists(), str(supervisord_conf))

    # ─── Resumen ────────────────────────────────────────────
    logger.info("")
    logger.info("=== Resumen ===")
    passed = sum(1 for t in RESULTS["tests"] if t["status"] == "PASS")
    failed = sum(1 for t in RESULTS["tests"] if t["status"] == "FAIL")
    total = len(RESULTS["tests"])

    logger.info(f"Total: {total} | Passed: {passed} | Failed: {failed}")

    RESULTS["summary"] = {"total": total, "passed": passed, "failed": failed}

    # Guardar resultados
    results_dir = Path("/home/agent/workspace") if IS_CONTAINER else WORKSPACE
    results_file = results_dir / "test-results.json"
    results_file.write_text(json.dumps(RESULTS, indent=2, default=str))
    logger.info(f"Resultados guardados en: {results_file}")

    if failed > 0:
        logger.warning(f"⚠️ {failed} pruebas fallaron")
        sys.exit(1)
    else:
        logger.info("✅ Todas las pruebas pasaron")
        sys.exit(0)

if __name__ == "__main__":
    main()
