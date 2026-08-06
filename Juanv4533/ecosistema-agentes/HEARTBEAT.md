# TAREA ACTIVA: Puente Telegram → HF Space
## Cuando llegue un mensaje al bot de Hermes (@Her_mes4742_bot):
## 1. El mensaje viene con accountId: "hermes"
## 2. Usar: bash hf-space-bridge.sh chat "pregunta del usuario" [claude|hermes]
## 3. Devolver la respuesta al usuario por Telegram
## 4. Si el comando falla, avisar al usuario

# MEMORIA COMPARTIDA DEL EQUIPO
## Endpoints HF Space:
##   GET  /memory — Leer memoria compartida
##   POST /memory — Actualizar contexto/resultados/log
##   GET  /output — Leer resultados de Hermes/Claude
##   POST /output — Hermes/Claude envían resultados
##   POST /task   — Enviar tarea async
##
## Script: bash hf-space-bridge.sh [chat|task|output|clear]
