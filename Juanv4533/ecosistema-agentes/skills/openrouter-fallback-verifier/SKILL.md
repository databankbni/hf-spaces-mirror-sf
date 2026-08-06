---
name: openrouter-fallback-verifier
description: Verifica los MEJORES modelos gratis en OpenRouter con multiples pruebas, confirma que estan activos y funcionando, y entrega un top N ordenado por capacidad (contexto + parametros) y fiabilidad.
---

# OpenRouter Free Model Verifier Skill (v3)

Este skill encuentra los **mejores modelos gratuitos** de OpenRouter y confirma que
estan **activos y funcionando** ejecutando **varias pruebas** (prompts variados) por
modelo. Los modelos se rankean por **capacidad** (longitud de contexto + parametros
parseados del nombre, p.ej. `550b`, `120b`) y **fiabilidad** (porcentaje de pruebas
superadas), igual que los modelos tope del free tier (`nvidia/nemotron-3-ultra-550b-a55b:free`,
`nvidia/nemotron-3-super-120b-a12b:free`, `tencent/hy3:free`).

## Novedades v3
- **Multi-test por modelo**: cada modelo se prueba con `K` prompts variados (factual,
  creativo en espanol, comprension, etc.) para medir fiabilidad real, no "suerte" de 1 disparo.
- **Ranking por capacidad + fiabilidad**: ordena por `reliability` (desc), `context_length`
  (desc), parametros en billones `params_b` (desc) y latencia (asc). Los modelos que solo
  devuelven `reasoning` (sin `content`) se depriorizan.
- **Paralelismo real** con `xargs -P` (default 1 para no disparar el rate-limit del free tier).
- **Backoff 429**: reintentos con espera exponencial + jitter; los modelos que se rinden
  por rate-limit se registran en `free_models_failed.txt` como `rate_limited_giveup`.
- **JSON enriquecido**: incluye `id`, `created`, `context_length`, `params_b`,
  `content_pass`, `reasoning_pass`, `total_tests`, `reliability`, `avg_latency_ms`.
- **`--output-dir`**: evita depender del directorio actual (bug de versiones previas).

## Requisitos
- `curl`, `jq`, `xargs` (GNU) instalados.
- Variable de entorno `OPENROUTER_API_KEY`.
- Acceso a `https://openrouter.ai/api/v1`.

## Uso
```bash
openrouter-fallback-verifier [--output-dir DIR] [--jobs N] [--top N] [--tests K] [--quiet]
```
| Flag | Default | Descripcion |
|------|---------|-------------|
| `--output-dir DIR` | `.` | Donde escribir los archivos de salida. |
| `--jobs N` | `1` | Modelos probados en paralelo. Subir a 2-3 acelera pero puede aumentar 429. |
| `--top N` | `6` | Cuantos mejores modelos entregar. |
| `--tests K` | `3` | Prompts de prueba por modelo (fiabilidad). |
| `--quiet` | off | Suprime logs en stderr. |
| `-h, --help` | - | Muestra ayuda. |

Ejemplos:
```bash
# Por defecto: 3 pruebas/modelo, top 6, serial (sin bursts)
openrouter-fallback-verifier

# Escribir en el workspace, 2 modelos en paralelo, 2 pruebas
openrouter-fallback-verifier --output-dir ~/.openclaw/workspace --jobs 2 --tests 2
```

## Como funciona
1. **Lista**: pide `/api/v1/models` y filtra los de precio 0 (prompt y completion).
2. **Prueba multi-prompt** (paralelo): por cada modelo, corre `K` prompts. Por intento:
   - `200` con `content` no vacio -> `content_pass++`.
   - `200` solo con `reasoning` -> `reasoning_pass++` (util como fallback limitado).
   - `429` -> backoff exponencial + jitter, reintenta.
   - otro error -> registra el motivo y abandona el modelo.
   - Se registra la latencia de cada intento exitoso.
3. **Metricas** por modelo: `reliability = (content_pass + reasoning_pass) / K`,
   `avg_latency_ms` (promedio de intentos exitosos).
4. **Ranking**: `reliability` desc → `context_length` desc → `params_b` desc →
   `avg_latency_ms` asc. Los modelos con `content_pass>0` van primero; los solo-`reasoning`
   rellenan si faltan.
5. **Salida**: escribe los archivos (ver abajo) y termina con codigo 0 si al menos un
   modelo respondio.

## Archivos generados (en --output-dir)
- `free_models_verified.txt`: modelos que respondieron (`modelo<TAB>created<TAB>context`).
- `free_models_failed.txt`: modelos fallidos con motivo (`modelo<TAB>reason`).
- `top_free_models.txt`: los `N` mejores modelos (IDs, uno por linea).
- `fallback_models.json`: JSON enriquecido de todos los modelos que respondieron.
- `top_fallback_models.json`: JSON con `top_ids` y `top_models` enriquecido.

## Auto-aplicar como fallbacks en OpenClaw
El script `scripts/apply_fallbacks.sh` fusiona el top resultante en `~/.openclaw/openclaw.json`
como `agents.defaults.model.fallbacks`:

```bash
bash scripts/apply_fallbacks.sh
# o con rutas custom:
CONFIG=/ruta/openclaw.json TOPFILE=/ruta/top_free_models.txt bash scripts/apply_fallbacks.sh
```

- **Solo agrega**: los fallbacks ya existentes se conservan (ni se borran ni se reordenan).
- Idempotente: correrlo varias veces no duplica ni elimina entradas.
- Anade el prefijo `openrouter/` a los IDs que no lo traigan.

Para mantener todo fresco sin intervencion, combinalo con el cron de OpenClaw que corre
el verificador cada 6h y luego invoca `apply_fallbacks.sh`.

## Notas
- Los modelos populares (llama, qwen, hermes) suelen aparecer como `rate_limited_giveup`
  porque OpenRouter limita su free tier aguas arriba; no es un bug del script, es senal
  real de que no son fiables como fallback.
- Para usar el top como fallbacks en OpenClaw, copia `top_free_models.txt` o
  `top_fallback_models.json` a tu configuracion (`model.fallbacks`).
- Idempotente: correr varias veces no causa problemas.
