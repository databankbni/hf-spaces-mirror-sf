#!/usr/bin/env python3
"""
Test de integración para HF Space.
Verifica que todos los componentes funcionan correctamente.
Arquitectura: Anthropic Proxy (Python) → OpenRouter, sin LiteLLM.
"""
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
PROXY_URL = "http://localhost:8080"
OPENROUTER_URL = "https://openrouter.ai/api/v1"

def test_openrouter_connectivity():
    """Test 1: Verificar conectividad a OpenRouter"""
    print("=" * 50)
    print("TEST 1: Conectividad a OpenRouter")
    try:
        req = urllib.request.Request(
            f"{OPENROUTER_URL}/models",
            headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}"}
        )
        resp = urllib.request.urlopen(req, timeout=10)
        data = json.loads(resp.read())
        models = [m["id"] for m in data.get("data", [])]
        print(f"  ✅ OK - {len(models)} modelos disponibles")
        print(f"  Modelos: {', '.join(models[:5])}...")
        return True
    except Exception as e:
        print(f"  ❌ FAIL - {e}")
        return False

def test_proxy_health():
    """Test 2: Verificar Anthropic Proxy health"""
    print("=" * 50)
    print("TEST 2: Anthropic Proxy health")
    try:
        resp = urllib.request.urlopen(f"{PROXY_URL}/health", timeout=5)
        data = json.loads(resp.read())
        print(f"  ✅ OK - Status {resp.status}, service: {data.get('service', 'unknown')}")
        return True
    except Exception as e:
        print(f"  ❌ FAIL - {e}")
        return False

def test_proxy_anthropic_format():
    """Test 3: Verificar Proxy responde en formato Anthropic"""
    print("=" * 50)
    print("TEST 3: Anthropic Proxy formato Anthropic API")
    try:
        payload = json.dumps({
            "model": "nvidia/nemotron-3-ultra-550b-a55b:free",
            "max_tokens": 10,
            "messages": [{"role": "user", "content": "say hi"}]
        }).encode()

        req = urllib.request.Request(
            f"{PROXY_URL}/v1/messages",
            data=payload,
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"
            }
        )
        resp = urllib.request.urlopen(req, timeout=60)
        data = json.loads(resp.read())

        # Verificar formato Anthropic
        if "id" in data and "content" in data and "type" in data:
            print(f"  ✅ OK - Respuesta en formato Anthropic")
            print(f"  Modelo: {data.get('model', 'unknown')}")
            print(f"  Type: {data.get('type', 'unknown')}")
            print(f"  Contenido: {data['content'][0].get('text', '')[:50]}...")
            return True
        else:
            print(f"  ❌ FAIL - Respuesta no tiene formato Anthropic")
            print(f"  Respuesta: {json.dumps(data)[:200]}")
            return False
    except Exception as e:
        print(f"  ❌ FAIL - {e}")
        return False

def test_claude_code_installed():
    """Test 4: Verificar Claude Code instalado"""
    print("=" * 50)
    print("TEST 4: Claude Code instalado")
    try:
        result = subprocess.run(
            ["/home/agent/.local/bin/claude", "--version"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            print(f"  ✅ OK - {result.stdout.strip()}")
            return True
        else:
            print(f"  ❌ FAIL - Exit code {result.returncode}")
            return False
    except FileNotFoundError:
        print(f"  ❌ FAIL - Binario no encontrado")
        return False
    except Exception as e:
        print(f"  ❌ FAIL - {e}")
        return False

def test_claude_code_with_proxy():
    """Test 5: Verificar Claude Code funciona via Anthropic Proxy"""
    print("=" * 50)
    print("TEST 5: Claude Code via Anthropic Proxy")
    try:
        env = os.environ.copy()
        env["ANTHROPIC_BASE_URL"] = PROXY_URL
        env["ANTHROPIC_API_KEY"] = "test_token"
        env["ANTHROPIC_MODEL"] = "nvidia/nemotron-3-ultra-550b-a55b:free"

        result = subprocess.run(
            ["/home/agent/.local/bin/claude", "-p", "say hi in one word"],
            capture_output=True, text=True, timeout=60, env=env
        )
        if result.returncode == 0 and result.stdout.strip():
            print(f"  ✅ OK - Respuesta: {result.stdout.strip()[:100]}")
            return True
        else:
            print(f"  ❌ FAIL - Exit code {result.returncode}")
            print(f"  stdout: {result.stdout[:200]}")
            print(f"  stderr: {result.stderr[:200]}")
            return False
    except subprocess.TimeoutExpired:
        print(f"  ❌ FAIL - Timeout")
        return False
    except Exception as e:
        print(f"  ❌ FAIL - {e}")
        return False

def test_hermes_installed():
    """Test 6: Verificar Hermes instalado"""
    print("=" * 50)
    print("TEST 6: Hermes Agent instalado")
    try:
        result = subprocess.run(
            ["/home/agent/.local/bin/hermes", "--version"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            print(f"  ✅ OK - {result.stdout.strip()}")
            return True
        else:
            print(f"  ❌ FAIL - Exit code {result.returncode}")
            return False
    except FileNotFoundError:
        print(f"  ❌ FAIL - Binario no encontrado")
        return False
    except Exception as e:
        print(f"  ❌ FAIL - {e}")
        return False

def test_fallback_model():
    """Test 8: Verificar modelo fallback tencent/hy3:free"""
    print("=" * 50)
    print("TEST 8: Modelo fallback tencent/hy3:free")
    try:
        req = urllib.request.Request(
            f"{OPENROUTER_URL}/models",
            headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}"}
        )
        resp = urllib.request.urlopen(req, timeout=10)
        data = json.loads(resp.read())
        models = [m["id"] for m in data.get("data", [])]
        if "tencent/hy3:free" in models:
            print(f"  ✅ OK - Modelo fallback disponible en OpenRouter")
            return True
        else:
            print(f"  ❌ FAIL - Modelo fallback NO disponible")
            return False
    except Exception as e:
        print(f"  ❌ FAIL - {e}")
        return False

def test_fallback_via_proxy():
    """Test 9: Verificar fallback funciona via proxy"""
    print("=" * 50)
    print("TEST 9: Fallback via Anthropic Proxy")
    try:
        fallback_model = os.environ.get("FALLBACK_MODEL", "tencent/hy3:free")
        payload = json.dumps({
            "model": "fallback",
            "max_tokens": 10,
            "messages": [{"role": "user", "content": "say hi"}]
        }).encode()

        req = urllib.request.Request(
            f"{PROXY_URL}/v1/messages",
            data=payload,
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"
            }
        )
        resp = urllib.request.urlopen(req, timeout=60)
        data = json.loads(resp.read())

        if "id" in data and "content" in data and "type" in data:
            print(f"  ✅ OK - Fallback ({fallback_model}) responde en formato Anthropic")
            print(f"  Modelo: {data.get('model', 'unknown')}")
            print(f"  Contenido: {data['content'][0].get('text', '')[:50]}...")
            return True
        else:
            print(f"  ❌ FAIL - Respuesta no tiene formato Anthropic")
            return False
    except Exception as e:
        print(f"  ❌ FAIL - {e}")
        return False

def test_tencent_hy3_selectable():
    """Test 10: Verificar tencent/hy3:free como modelo seleccionable directamente"""
    print("=" * 50)
    print("TEST 10: Modelo tencent/hy3:free seleccionable directamente")
    try:
        payload = json.dumps({
            "model": "tencent/hy3:free",
            "max_tokens": 10,
            "messages": [{"role": "user", "content": "say hi"}]
        }).encode()

        req = urllib.request.Request(
            f"{PROXY_URL}/v1/messages",
            data=payload,
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"
            }
        )
        resp = urllib.request.urlopen(req, timeout=60)
        data = json.loads(resp.read())

        if "id" in data and "content" in data and "type" in data:
            print(f"  ✅ OK - tencent/hy3:free responde en formato Anthropic")
            print(f"  Modelo: {data.get('model', 'unknown')}")
            print(f"  Contenido: {data['content'][0].get('text', '')[:50]}...")
            return True
        else:
            print(f"  ❌ FAIL - Respuesta no tiene formato Anthropic")
            return False
    except Exception as e:
        print(f"  ❌ FAIL - {e}")
        return False

def main():
    print("=" * 50)
    print(" TEST DE INTEGRACIÓN - HF Space")
    print(f" {datetime.utcnow().isoformat()}Z")
    print(" Arquitectura: Anthropic Proxy → OpenRouter (sin LiteLLM)")
    print("=" * 50)

    tests = [
        ("OpenRouter conectividad", test_openrouter_connectivity),
        ("Proxy health", test_proxy_health),
        ("Proxy formato Anthropic", test_proxy_anthropic_format),
        ("Claude Code instalado", test_claude_code_installed),
        ("Claude Code via Proxy", test_claude_code_with_proxy),
        ("Hermes instalado", test_hermes_installed),
        ("Modelo fallback tencent/hy3:free", test_fallback_model),
        ("Fallback via Anthropic Proxy", test_fallback_via_proxy),
        ("tencent/hy3:free seleccionable", test_tencent_hy3_selectable),
    ]

    results = []
    for name, test_fn in tests:
        try:
            passed = test_fn()
            results.append((name, passed))
        except Exception as e:
            print(f"  ❌ ERROR INESPERADO: {e}")
            results.append((name, False))
        print()

    # Resumen
    print("=" * 50)
    print(" RESUMEN")
    print("=" * 50)
    passed = sum(1 for _, p in results if p)
    total = len(results)
    for name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"  {status} - {name}")
    print(f"\n  Total: {passed}/{total} tests pasados")

    return 0 if passed == total else 1

if __name__ == "__main__":
    sys.exit(main())
