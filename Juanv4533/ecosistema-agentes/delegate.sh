#!/bin/bash
# Delegacion inteligente de tareas
# Uso: delegate.sh "descripcion de la tarea"
# Output: agente asignado + prompt optimizado

TASK="$1"

if [ -z "$TASK" ]; then
    echo "ERROR: describe la tarea"
    exit 1
fi

# Palabras clave para cada agente
HERMES_KEYWORDS="analiza|razon|explica|qué es|por qué|compara|resume|investiga|ciencia|filosofía|matemáticas|lógica|concepto|teoría|hipótesis|conclusión"
CLAUDE_KEYWORDS="código|programa|escribe|script|función|clase|debug|test|refactor|implementa|crea archivo|corregir|error|bug|repositorio|git|docker|deploy|build"

TASK_LOWER=$(echo "$TASK" | tr '[:upper:]' '[:lower:]')

if echo "$TASK_LOWER" | grep -qiE "$CLAUDE_KEYWORDS"; then
    AGENT="claude"
    EMOJI="💻"
    LABEL="Claude Code"
elif echo "$TASK_LOWER" | grep -qiE "$HERMES_KEYWORDS"; then
    AGENT="hermes"
    EMOJI="🤖"
    LABEL="Hermes Agent"
else
    AGENT="sherlock"
    EMOJI="🔍"
    LABEL="Sherlock (yo)"
fi

echo "$EMOJI AGENTE: $LABEL"
echo "TASK: $TASK"
echo "BRIDGE_CMD: bash hf-space-bridge.sh chat \"$TASK\" $AGENT"
