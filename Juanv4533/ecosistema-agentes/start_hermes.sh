#!/bin/bash
# ============================================================
# Wrapper para Hermes Agent con OpenRouter
# Se ejecuta como usuario 'agent' desde supervisord
# ============================================================

# Verificar API key
if [ -z "$OPENROUTER_API_KEY" ]; then
    echo "ERROR: OPENROUTER_API_KEY no configurada"
    exit 1
fi

# Asegurar directorio de config
mkdir -p /home/agent/.hermes

# Si el .env no existe o está vacío, crearlo
if [ ! -s /home/agent/.hermes/.env ]; then
    echo "OPENROUTER_API_KEY=$OPENROUTER_API_KEY" > /home/agent/.hermes/.env
fi

# Reemplazar placeholder en config.yaml si existe
if [ -f /app/hermes_config.yaml ]; then
    sed "s|\${OPENROUTER_API_KEY}|$OPENROUTER_API_KEY|g" /app/hermes_config.yaml > /home/agent/.hermes/config.yaml
fi

# Verificar que hermes existe
HERMES_BIN="/home/agent/.local/bin/hermes"
if [ ! -f "$HERMES_BIN" ]; then
    echo "ERROR: Hermes no instalado en $HERMES_BIN"
    exit 1
fi

echo "Iniciando Hermes Agent..."
echo "  Binario: $HERMES_BIN"
echo "  Config: /home/agent/.hermes/config.yaml"
echo "  OPENROUTER_API_KEY: ${OPENROUTER_API_KEY:0:10}..."

# Iniciar hermes gateway
exec "$HERMES_BIN" gateway start
