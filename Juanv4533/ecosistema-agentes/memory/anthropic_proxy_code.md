# Anthropic-to-OpenRouter Proxy — Código de Referencia

## ¿Por qué existe?
Claude Code no soporta OpenRouter nativamente. Solo acepta Anthropic API.
LiteLLM requiere Prisma DB (demasiado pesado). Este proxy Python simple
conviene Anthropic API → OpenAI-compatible → OpenRouter.

## Archivos
- `anthropic_proxy.py` — Código fuente (con PLACEHOLDER_OPENROUTER_KEY)
- `anthropic_proxy_active.py` — Generado en runtime por entrypoint con sed

## Cómo funciona
1. Recibe requests en `/v1/messages` (formato Anthropic)
2. Extrae modelo, messages, system prompt
3. Convierte a formato OpenAI (chat completions)
4. Forwardea a OpenRouter con API key
5. Devuelve respuesta convertida a formato Anthropic

## Configuración
```bash
# Claude Code
export ANTHROPIC_BASE_URL=http://localhost:8080
export ANTHROPIC_API_KEY=***  # no importa, el proxy maneja auth
export ANTHROPIC_MODEL=openrouter/owl-alpha

# Proxy
export OPENROUTER_API_KEY=sk-or-...  # la real, inyectada por sed
```

## Uso en entrypoint
```bash
# Reemplazar placeholder con API key real
sed "s|PLACEHOLDER_OPENROUTER_KEY|${OPENROUTER_API_KEY}|g" \
    /app/anthropic_proxy.py > /app/anthropic_proxy_active.py

# Iniciar en background
python3 /app/anthropic_proxy_active.py &
```

## Health check
```python
# El proxy responde en /health y /health/liveliness
curl http://localhost:8080/health
# {"status": "ok"}
```

## Modelos disponibles
```python
MODEL_MAP = {
    "claude-sonnet-4-6": "openrouter/owl-alpha",
    "claude-opus-4-8": "openrouter/owl-alpha",
    "claude-haiku-4-5": "openrouter/google/gemini-3-flash-preview",
}
```

## Dependencias
- Python 3.11+
- httpx (se instala automáticamente si no está)
- http.server (stdlib)
