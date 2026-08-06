---
title: Ecosistema Agentes - Claude Code + Hermes + OpenRouter
emoji: 🔍
colorFrom: blue
colorTo: green
sdk: docker
app_file: entrypoint.sh
pinned: false
---

# HF Space: Claude Code + Hermes Agent + OpenRouter

## Arquitectura

```
┌─────────────────────────────────────────────┐
│              HF Space Container              │
│                                             │
│  ┌──────────┐    ┌───────────────────┐    │
│  │  Claude   │───▶│  Anthropic Proxy  │    │
│  │   Code    │    │  (Python + httpx) │    │
│  └──────────┘    └─────────┬─────────┘    │
│                             │               │
│  ┌──────────┐              │               │
│  │  Hermes   │──────────────┘               │
│  │  Agent    │                              │
│  └──────────┘                              │
│                                             │
│  ┌──────────────────┐                      │
│  │  Health Server    │◀── HF (puerto 7860) │
│  └──────────────────┘                      │
└─────────────────────────────────────────────┘
         │
         ▼
┌─────────────────┐
│   OpenRouter    │
│ api.openrouter  │
│   .ai/api/v1    │
└─────────────────┘
```

**Sin LiteLLM. Sin supervisord. Sin Prisma.** Un proxy Python simple (`anthropic_proxy.py`) hace el bridge Anthropic API → OpenRouter.

## Configuración

### 1. HF Secrets (Settings > Secrets)

| Secret | Valor | Descripción |
|--------|-------|-------------|
| `OPENROUTER_API_KEY` | `sk-or-...` | API key de OpenRouter |

### 2. Variables de entorno (auto-configuradas)

| Variable | Valor | Descripción |
|----------|-------|-------------|
| `ANTHROPIC_BASE_URL` | `http://localhost:8080` | Claude Code → Anthropic Proxy |
| `ANTHROPIC_API_KEY` | `proxy` | Proxy no valida (forwardea directo) |
| `ANTHROPIC_MODEL` | `nvidia/nemotron-3-ultra-550b-a55b:free` | Modelo primario |

### 3. Servicios

| Servicio | Puerto | Descripción |
|----------|--------|-------------|
| Anthropic Proxy | 8080 | Bridge Anthropic API → OpenRouter |
| Health | 7860 | Health check (requerido por HF) |
| Hermes | - | Agent gateway (directo a OpenRouter) |

## Modelos disponibles

| Modelo | Uso |
|--------|-----|
| `nvidia/nemotron-3-ultra-550b-a55b:free` | Primario (1M ctx) |
| `openrouter/google/gemini-3-flash-preview` | Rápido |
| `openrouter/lyria-3-pro-preview` | Calidad |
| `openrouter/qwen3-coder-480b-a35b-instruct` | Coding |
| `openrouter/nvidia/nemotron-3-ultra` | Razonamiento |
| `openrouter/nvidia/nemotron-3-super` | General |
| `openrouter/google/gemma-4-26b` | Ligero |
| `openrouter/google/gemma-4-31b` | Ligero |

## Endpoints

| Endpoint | Descripción |
|----------|-------------|
| `/health` | Estado general (200 ok / 503 degraded) |
| `/debug` | Info de debugging |
| `/logs` | Log del entrypoint |
| `/test/claude` | Test de Claude Code via proxy→OpenRouter |

## Deployment

1. Crear nuevo HF Space (Docker SDK)
2. Agregar Secret `OPENROUTER_API_KEY` en Settings
3. Hacer push de este repo
4. Esperar build + startup
5. Verificar: `https://<space>.hf.space/health`

## Notas importantes

### Red de HF Spaces
Los containers de HF Space tienen red interna limitada. Si `api.openrouter.ai` no es alcanzable:
- Verificar conectividad en `/debug`
- Considerar usar CPU Upgrade para mejor red

### Cómo funciona el Proxy
`anthropic_proxy.py` es un HTTP server simple (Python stdlib + httpx):
- Recibe requests en formato Anthropic API (`/v1/messages`)
- Convierte a formato OpenAI-compatible
- Forwardea a OpenRouter con la API key
- Devuelve respuesta en formato Anthropic
- **Sin base de datos, sin ORM, sin dependencias pesadas**

### Runtime fallback
Si el build timeout durante la descarga de Claude Code (~100MB):
- El entrypoint detecta la falta de binario
- Lo instala en runtime (puede tardar 1-2 min extra)
