#!/bin/bash
# ============================================================
# Script de diagnóstico para ejecutar DENTRO del container
# del HF Space. Copiar al container y ejecutar:
#   bash diagnose_remote.sh
# ============================================================

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

pass=0
fail=0

check() {
    local desc="$1"
    shift
    if "$@" > /dev/null 2>&1; then
        echo -e "  ${GREEN}✅ PASS${NC} - $desc"
        ((pass++))
    else
        echo -e "  ${RED}❌ FAIL${NC} - $desc"
        ((fail++))
    fi
}

echo "============================================"
echo " DIAGNÓSTICO REMOTO - HF Space Container"
echo " $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "============================================"
echo ""

# 1. Variables de entorno
echo "--- Variables de entorno ---"
check "OPENROUTER_API_KEY está definida" '[ -n "$OPENROUTER_API_KEY" ]'
check "OPENROUTER_API_KEY tiene longitud > 10" '[ ${#OPENROUTER_API_KEY} -gt 10 ]'
check "ANTHROPIC_BASE_URL=http://localhost:8080" '[ "$ANTHROPIC_BASE_URL" = "http://localhost:8080" ]'
check "ANTHROPIC_MODEL definido" '[ -n "$ANTHROPIC_MODEL" ]'
check "HERMES_HOME definido" '[ -n "$HERMES_HOME" ]'
check "PORT=7860" '[ "$PORT" = "7860" ]'

# 2. Archivos de configuración
echo ""
echo "--- Archivos de configuración ---"
check "entrypoint.sh existe" '[ -f /app/entrypoint.sh ]'
check "anthropic_proxy.py existe" '[ -f /app/anthropic_proxy.py ]'
check "anthropic_proxy_active.py existe" '[ -f /app/anthropic_proxy_active.py ]'
check "health_server.py existe" '[ -f /app/health_server.py ]'
check "hermes_config.yaml existe" '[ -f /app/hermes_config.yaml ]'
check "claude_settings.json existe" '[ -f /home/agent/.claude/settings.json ]'
check "Hermes .env existe" '[ -f /home/agent/.hermes/.env ]'
check "Hermes config.yaml existe" '[ -f /home/agent/.hermes/config.yaml ]'
check "LiteLLM config NO existe (limpieza)" '[ ! -f /app/litellm_config.yaml ]'
check "supervisord.conf NO existe (limpieza)" '[ ! -f /etc/supervisor/conf.d/supervisord.conf ]'

# 3. Binarios
echo ""
echo "--- Binarios instalados ---"
check "Claude Code instalado" '[ -f /home/agent/.local/bin/claude ]'
check "Hermes instalado" '[ -f /home/agent/.local/bin/hermes ]'
check "Python3 disponible" 'command -v python3'
check "httpx instalado" 'python3 -c "import httpx"'

# 4. Proxy (puerto 8080)
echo ""
echo "--- Anthropic Proxy (puerto 8080) ---"
check "Puerto 8080 escuchando" 'ss -tlnp | grep -q ":8080"'
check "Proxy responde en /health" 'curl -sf http://localhost:8080/health'
check "Proxy NO tiene placeholder en API key" '! grep -q "PLACEHOLDER" /app/anthropic_proxy_active.py'

# 5. Health server (puerto 7860)
echo ""
echo "--- Health Server (puerto 7860) ---"
check "Puerto 7860 escuchando" 'ss -tlnp | grep -q ":7860"'
check "Health endpoint responde" 'curl -sf http://localhost:7860/health'

# 6. Hermes
echo ""
echo "--- Hermes Agent ---"
check "Hermes --version funciona" '/home/agent/.local/bin/hermes --version'
check "Hermes config tiene OpenRouter provider" 'grep -q "openrouter" /home/agent/.hermes/config.yaml'
check "Hermes API key configurada" 'grep -q "sk-or-" /home/agent/.hermes/.env'

# 7. Proxy funcional (test de chat)
echo ""
echo "--- Test funcional del Proxy ---"
PROXY_TEST=$(curl -sf -X POST http://localhost:8080/v1/messages \
    -H "Content-Type: application/json" \
    -H "anthropic-version: 2023-06-01" \
    -H "Authorization: Bearer $OPENROUTER_API_KEY" \
    -d "{\"model\":\"nvidia/nemotron-3-ultra-550b-a55b:free\",\"max_tokens\":20,\"messages\":[{\"role\":\"user\",\"content\":\"say hi\"}]}" \
    2>/dev/null)
check "Proxy responde a chat completion" '[ -n "$PROXY_TEST" ]'
check "Respuesta tiene formato Anthropic (campo 'content')" 'echo "$PROXY_TEST" | python3 -c "import sys,json; d=json.load(sys.stdin); assert \"content\" in d" 2>/dev/null'

# 8. Claude Code via proxy
echo ""
echo "--- Claude Code via Proxy ---"
CLAUDE_TEST=$(ANTHROPIC_BASE_URL=http://localhost:8080 \
    ANTHROPIC_API_KEY="test" \
    ANTHROPIC_MODEL="nvidia/nemotron-3-ultra-550b-a55b:free" \
    /home/agent/.local/bin/claude -p "say hi in one word" 2>/dev/null)
check "Claude Code responde via proxy" '[ -n "$CLAUDE_TEST" ]'

# Resumen
echo ""
echo "============================================"
echo " RESUMEN"
echo "============================================"
echo -e "  ${GREEN}PASS: $pass${NC}"
echo -e "  ${RED}FAIL: $fail${NC}"
echo "  Total: $((pass + fail))"
echo "============================================"

if [ $fail -gt 0 ]; then
    echo -e "${YELLOW}⚠️  Hay $fail checks fallidos. Revisar los errores arriba.${NC}"
    exit 1
else
    echo -e "${GREEN}✅ Todos los checks pasaron. HF Space funcionando correctamente.${NC}"
    exit 0
fi
