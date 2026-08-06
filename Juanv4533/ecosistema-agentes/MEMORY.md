# MEMORY.md - Memoria a Largo Plazo

## Sobre Jefe
- **Nombre:** Juan
- **Zona horaria:** GMT-5
- **Idioma:** Español
- **Conexión:** Túnel SSH a GCP VM (IP: 136.111.4.85)
- **Plataformas:** Telegram (@Holmes3264_bot), Web UI, SSH

## 🧠 Arquitectura del Equipo (ACTIVA)

### Ecosistema de Agentes Distribuido
- **Sherlock (OpenClaw):** VM GCP (136.111.4.85) — Cerebro, coordinador, decisiones, búsquedas web
- **Hermes Agent:** HF Space (Juanv4533/ecosistema-agentes) — Razonamiento, ciencia, análisis
- **Claude Code:** HF Space (Juanv4533/ecosistema-agentes) — Programación, debugging, código

### Comunicación
- **Sherlock → HF:** `bash hf-space-bridge.sh chat "prompt" [claude|hermes]`
- **HF → Sherlock:** `GET https://juanv4533-ecosistema-agentes.hf.space/output`
- **Memoria compartida:** `GET/POST /memory` en HF Space
- **Humanos → Sherlock:** Telegram @Holmes3264_bot, Web UI
- **Humanos → Hermes:** Telegram @Her_mes4742_bot (via bridge)

### Reglas de Delegación
- Razonamiento/ciencia → 🤖 Hermes
- Código/programación → 💻 Claude Code
- Búsquedas/coordinación/decisiones → 🔍 Sherlock (yo)
- Ver TEAM.md para el protocolo completo

### Archivos Clave
- `TEAM.md` — Protocolo de delegación
- `hf-space-bridge.sh` — Script de comunicación bidireccional
- `delegate.sh` — Decision de delegacion
- `HEARTBEAT.md` — Instrucciones de puente

## Proyectos Activos

### Ecosistema de Agentes en Hugging Face Space
- Espacio: `Juanv4533/ecosistema-agentes`
- URL: https://juanv4533-ecosistema-agentes.hf.space
- Stack: OpenClaw (VM) + Hermes Agent + Claude Code + Anthropic Proxy (HF Space)
- Estado: ✅ Operativo — Claude Code funciona con OpenRouter (10/10 pruebas OK)
- Modelo primario: `openrouter/owl-alpha`
- Ver detalles en: `memory/2026-06-24.md`, `memory/2026-06-25.md`, `memory/2026-06-26.md`

### OpenClaw Gateway (GCP VM)
- IP: 136.111.4.85, puerto 127.0.0.1:18789
- 9 plugins activos (browser, canvas, device-pair, file-transfer, memory-core, openrouter, phone-control, talk-voice, telegram)
- Acceso Web UI vía túnel SSH

## Lecciones Aprendidas

### HF Spaces Docker Builds
- HF cachea capas Docker agresivamente
- `ARG CACHE_BUST` es la única forma confiable de forzar rebuild
- Cada capa `RUN` tiene timeout (~1-2 min). Descargas grandes (>50MB) pueden fallar
- `USER` afecta dónde los scripts de instalación ponen los binarios (`$HOME`)
- `exec` en entrypoint reemplaza PID 1 y mata procesos en background (nohup no funciona)
- Health check `start-period` debe ser suficiente para que el container arranque

### Hermes Agent
- Se instala via `curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash`
- Como USER agent: binario en `/home/agent/.local/bin/hermes`
- Config: OpenRouter API directamente, owl-alpha como primario
- `hermes gateway start` en Docker requiere ejecutar como `hermes gateway run`

### Claude Code
- Se instala via `curl -fsSL https://claude.ai/install.sh | bash`
- Descarga ~100MB — puede exceder timeout de build
- Como USER agent: binario en `/home/agent/.local/bin/claude`
- **No soporta OpenRouter nativamente** — requiere proxy Anthropic→OpenRouter

### Anthropic-to-OpenRouter Proxy (Python)
- **Solución definitiva** para usar Claude Code con OpenRouter en HF Space
- Script simple: `anthropic_proxy.py` — http.server + httpx
- Recibe requests en formato Anthropic API, convierte a OpenAI-compatible, forwardea a OpenRouter
- **Sin LiteLLM, sin Prisma, sin dependencias pesadas**
- Archivos: `anthropic_proxy.py` + `anthropic_proxy_active.py` (generado en runtime)
- El entrypoint usa `sed` para reemplazar `PLACEHOLDER_OPENROUTER_KEY` con la API key real
- El proxy escucha en puerto 8080, health check en `/health`
- Claude Code config: `ANTHROPIC_BASE_URL=http://localhost:8080`
- Ver código completo en: `memory/anthropic_proxy_code.md`

### Por qué NO usar LiteLLM como bridge
- LiteLLM requiere Prisma DB para auth → demasiado pesado para HF Space
- `%(ENV_X)s` en supervisord no expande correctamente en Docker
- `--auth-type none` no es un flag válido de LiteLLM
- `LITELLM_MASTER_KEY` sigue requiriendo Prisma DB
- El proxy Python simple es más ligero, más confiable y más fácil de debuggear

### HF Space Entrypoint Patterns
- **NO usar supervisord** — hereda mal las env vars en Docker
- **NO usar `exec`** con `env` — `sys.environ.get()` no funciona en containers
- **Usar scripts wrapper** que inyectan API keys con `sed` en runtime
- **Usar `&` puro** para background (no nohup)
- **Siempre verificar** que los archivos Python tengan sintaxis válida (`py_compile`)
- **El `write` tool** expande `${VAR}` a `***` — usar `PLACEHOLDER` en vez de `${VAR}`
- **Comillas en sed**: al reemplazar sed incluir comillas en `\"${VAR}\"`
- **El COPY del Dockerfile** debe incluir TODOS los archivos, no solo los obvios
- `health_server.py` puede servir logs del entrypoint vía endpoint `/logs` para debugging

## Archivos Clave en el HF Space Repo

### Directorio `hf-space-claude-openrouter/`
- `Dockerfile` — Build de la imagen
- `entrypoint.sh` — Runtime: install + sed + arranque de servicios
- `anthropic_proxy.py` — Proxy Anthropic→OpenRouter
- `hermes_config.yaml` — Config de Hermes (usa PLACEHOLDER para API key)
- `claude_settings.json` — Settings de Claude Code
- `health_server.py` — Health check + debug + logs endpoints
- `test_integration.py` — 7 tests de integración
- `install_runtime.sh` — Fallback de instalación en runtime
- `start_hermes.sh` — Wrapper para Hermes

### Endpoints del HF Space
- `/health` — Estado general (200 ok / 503 degraded)
- `/debug` — Info de diagnóstico
- `/logs` — Log del entrypoint
- `/test/claude` — Test de Claude Code via proxy→OpenRouter

### Arquitectura Final del HF Space (limpieza 2026-06-26)
- **Bridge:** `anthropic_proxy.py` (Python simple, httpx) — NO LiteLLM, NO supervisord
- **Puerto 8080:** Anthropic Proxy (formato Anthropic API → OpenRouter)
- **Puerto 7860:** Health server
- **Hermes:** directo a OpenRouter (sin proxy)
- **Claude Code:** via Anthropic Proxy → OpenRouter
- **Dependencias Python en Docker:** solo `httpx` (eliminado litellm, prisma, fastapi, uvicorn, etc.)
- **Archivos muertos eliminados:** `litellm_config.yaml`, `supervisord.conf`, `start_litellm.sh`
- Test de integración actualizado para testear Proxy (no LiteLLM)

## 🔍 Sistema de Búsqueda y ClawHub (ACTIVO 2026-06-27)

### ClawHub CLI
- **Versión:** v0.23.0 (ya instalado, path: `/home/juanvalbuena287/.nvm/versions/node/v24.18.0/bin/clawhub`)
- **Workspace:** `~/.openclaw/workspace/` (skills en `skills/`, lockfile en `.clawhub/lock.json`)
- **Configuración:** `CLAWHUB_WORKDIR` agregado a `~/.bashrc`
- **Funcionalidad:** install, update, search, list, inspect, explore, pin/unpin, publish, scan, sync
- **Auth NO requerida** para instalar skills públicas (solo para publish/delete)

#### Clave: `clawhub` CLI funciona sin `CLAWHUB_WORKDIR` si se usa desde el workspace
#### El CLI se cuelga si se ejecuta desde fuera del workspace sin `--workdir`

### Skills Instaladas via ClawHub
- **tavily** v1.0.0 (bert-builder) — 42,548 descargas, la más popular de Tavily
  - API Key: `TAVILY_API_KEY=tvly-d…YER5PzRSvUHxXa32DUYaUf` (en `~/.openclaw/.env`)
  - Script usa `urllib` (NO `tavily-python` — no se puede instalar por PEP 668)
  - Lockfile tracking: `.clawhub/lock.json` + `skills/tavily/.clawhub/origin.json`

### ClawHub HTTP API (para scripting)
- `GET /api/v1/search?q=...` — Búsqueda pública de skills
- `GET /api/v1/skills/{slug}` — Metadata de una skill
- `GET /api/v1/download?slug={slug}&version={ver}` — Descarga ZIP (público)
- `GET /api/v1/skills/{slug}/versions/{ver}/files/{path}` — Archivo individual (requiere auth)
- **Rate limits:** Read 3000/min per IP, Download 1200/min per IP

### Comandos ClawHub Útiles
```bash
# Buscar
clawhub search "tema"

# Instalar (usa --force si ya existe)
clawhub install bert-builder/tavily --no-input --force

# Actualizar todas
clawhub update --all --no-input

# Listar instaladas
clawhub list

# Ver detalles sin instalar
clawhub inspect owner/slug

# Explorar las más descargadas
clawhub explore --sort downloads
```

### Por qué NO usar `tavily-python` SDK
- `pip install tavily-python` falla por PEP 668 (externally-managed-environment)
- El script con `urllib` es suficiente y más ligero
- La API de Tavily es un simple POST a `https://api.tavily.com/search`

## Referencias Oficiales
- **OpenClaw:** https://openclaw.ai · https://docs.openclaw.ai · https://github.com/openclaw/openclaw
- **Hermes Agent:** https://hermes-agent.nousresearch.com · https://hermes-agent.nousresearch.com/docs · https://github.com/NousResearch/hermes-agent
- **Claude Code:** https://github.com/anthropics/claude-code
- Lista completa en: `REFERENCIAS.md`

## Acceso Remoto a OpenClaw Web UI

### Problema
- El ISP de Jefe en Colombia bloquea todo el tráfico saliente a Google Cloud
- No se puede hacer SSH directo a la VM desde su red

### Solución: Túnel IAP de Google Cloud
1. `gcloud compute start-iap-tunnel servidor-openclaw-agentes 18789 --local-host-port=localhost:18789 --zone=us-central1-a`
2. Abrir navegador: `http://localhost:18789`

### Configuración que debe estar presente
- `gateway.bind: lan` en `~/.openclaw/openclaw.json`
- API IAP habilitada: `iap.googleapis.com`

## Auditoría Paperclip (2026-07-02)

### Estado de Paperclip en la VM GCP
- **Versión:** Paperclip Server v2026.626.0 (instalado vía npx)
- **Ruta principal:** `~/.paperclip/` (189MB con DB embedded de 161MB)
- **NPX cache:** `~/.npm/_npx/43414d9b790239bb/` (~740MB, Paperclip libs 59MB)
- **Estado:** DORMANT — no hay procesos Paperclip activos. Server (puerto 3100) y PostgreSQL (puerto 54329) detenidos desde 2026-06-30.
- **Puente ligero:** `auto-heal/paperclip_bridge_lightweight.py` (Python stdlib)

### 🔴 INCOMPATIBILIDAD CRÍTICA: WebSocket Protocol Mismatch
- **OpenClaw Gateway v2026.6.10:** requiere PROTOCOL_VERSION ≥ 4 (`MIN_CLIENT_PROTOCOL_VERSION = 4`)
- **Paperclip adapter-openclaw-gateway:** usa PROTOCOL_VERSION = 3 (hardcoded)
- **Conclusión:** La suite completa de Paperclip **NO PUEDE CONECTARSE** al Gateway actual sin parchear.
  El adapter envía `minProtocol:3, maxProtocol:3`, el Gateway requiere mínimo `4`. Rechazo en handshake.

### Expansión del Puente Ligero (v2.1)
- Bridge expandido con: auth tokens, endpoints específicos (/claude, /hermes, /task), sanitización de payloads, CORS, rate limiting implícito
- Token generado: `~/.openclaw/workspace/auto-heal/.bridge_token` (modo 600)
- Bridge bindeado a 127.0.0.1 (loopback) por defecto
- Verificado funcional: health endpoint responde 200

### Optimizaciones Aplicadas en Vivo
- ✅ Logs de Paperclip truncados y comprimidos (gzip)
- ✅ Backups viejos eliminados (solo el más reciente mantenido)
- ✅ Paperclip npm packages eliminados del npx cache (~58MB recuperados)
- ✅ npm cache global limpiado
- ✅ Bridge expandido y validado sintácticamente (py_compile OK)

## Puente Permanente v2.1 + Headroom (2026-07-02)

### Bridge v2.1 (systemd persistente)
- **Servicio:** `paperclip-bridge.service` en systemd --user
- **Puerto:** 8090 (loopback 127.0.0.1)
- **Token:** en `auto-heal/.bridge_token` (modo 600, 256 bits)
- **Health check:** cron cada 15 min, auto-recupera via systemctl restart
- **Endpoints:** GET /health, GET /status, POST /webhook, POST /task, POST /claude, POST /hermes
- **Verificado:** integración con HF Space funcional (Hermes responde)

### Headroom Proxy (context compression)
- **Servicio:** `headroom-proxy.service` en systemd --user
- **Puerto:** 8787 (loopback)
- **Config:** HEADROOM_OUTPUT_SHAPER=1, backend openrouter, memory + learn
- **Plugin OpenClaw:** headroom config presente en openclaw.json (enabled=true, proxyPort=8787)
- **Estado:** ✅ Activo y funcional tras restart

### Git Branch Test
- Rama `research/hermes-test` creada localmente en workspace
- Commit: `test: bridge v2.1 integration verification 20260702`
- Sin remote GitHub configurado para este workspace (push skipped)

### Crons Activos
- `*/15 * * * *` — cluster_autonomy.sh
- `*/3 * * * *` — hf_anti_sleep.sh
- `*/5 * * * *` — HF Space wake legacy
- `*/15 * * * *` — Bridge health check + auto-recuperación

### Modelos en HF Space
- Primario recomendado: `poolside/laguna-m1:free`
- Fallbacks: nvidia/nemotron-3, openai/gpt-oss-120b:free
- Hermes config debe actualizarse en HF Space

## Fechas Importantes
- 2026-06-24: Primer día. Configuración de identidad, Telegram, Web UI, despliegue inicial.
- 2026-06-25: Problema de acceso SSH → solución con túnel IAP. Primer intento Claude Code + OpenRouter.
- 2026-06-26: Claude Code funcionando con OpenRouter via proxy Python. LiteLLM descartado.
- 2026-06-27: Tavily Search de ClawHub instalada y funcionando. ClawHub CLI operativo. Búsqueda web via Tavily API funcional.

## Auditoría Total del Clúster (2026-07-03)

### 🔴 Error 1: Modelo `openrouter/owl-alpha` eliminado de OpenRouter
- **Causa raíz:** El modelo fue deprecado/removido de OpenRouter.
- **Impacto:** Proxy de Claude Code devolvía 404 en `/v1/messages` porque OpenRouter rechazaba el modelo obsoleto.
- **Solución:** Reemplazado con `nvidia/nemotron-3-ultra-550b-a55b:free` (1M contexto, 100% gratis) en todos los archivos: anthropic_proxy.py, test_integration.py, health_server.py, claude_settings.json, entrypoint.sh, hermes_config.yaml, Dockerfile. Requiere rebuild del HF Space para aplicar.

### 🔴 Error 2: Sin origen Git remoto
- **Causa raíz:** No hay GITHUB_TOKEN en entorno ni en .env.
- **Impacto:** No se puede hacer push al repositorio remoto.
- **Solución:** Git config global actualizado. Push requiere GITHUB_TOKEN.

### 🔴 Error 3: Headroom memory backend no inicializado
- **Causa raíz:** Headroom espera Anthropic bridge nativo para memory/learn.
- **Impacto:** Health check reporta "unhealthy" por memory, pero proxy funciona correctamente.
- **Solución:** No bloqueante. Compresión 80% (target_ratio=0.2) operativa.

### 🟡 Error 4: Incomplete turns en deepseek-v4-flash (Gateway)
- **Causa raíz:** stopReason=length: respuestas truncadas por límite de tokens.
- **Impacto:** Ocasionales errores "model-fallback/decision: candidate_failed

## Auditoría Total del Clúster (2026-07-03)

### Error 1: Modelo owl-alpha eliminado de OpenRouter
- Causa: Modelo deprecado/removido de OpenRouter.
- Impacto: Proxy Claude Code devolvia 404 en /v1/messages.
- Solucion: Reemplazado con nvidia/nemotron-3-ultra-550b-a55b:free en todos los archivos. Requiere rebuild HF Space.

## Optimización Evolutiva v2.1 (2026-07-06)
### Refactorización del stack multi-agente
- **anthropic_proxy.py v2.1:** ThreadingHTTPServer (concurrencia), LRU cache (128 entradas, 60s TTL), exponential backoff retry (3 intentos con jitter)
- **health_server.py v2.1:** ThreadingMixIn, cached checks con TTL por tipo (5-30s), retry exponencial en test endpoints
- **Dockerfile:** Multi-stage build, eliminado Node.js (~150MB ahorro), CACHE_BUST separado por servicio
- **entrypoint.sh v2.1:** PID tracking, process monitor (auto-recupera cada 30s), Hermes auto-restart loop
- **test_integration.py:** Fix syntax error
- **Commit push:** `5a8dbeb` → `research/hermes-test:main` (11 files, +990/-823)

### Error 2: Sin origen Git remoto
- Causa: No hay GITHUB_TOKEN en entorno ni en .env.
- Impacto: No se puede hacer push.
- Solucion: Git config global actualizado. Push requiere token.

### Error 3: Headroom memory backend no inicializado
- Causa: Headroom espera Anthropic bridge nativo.
- Impacto: Health check "unhealthy" por memory, proxy funciona.
- Solucion: No bloqueante. Compresion 80% operativa.
