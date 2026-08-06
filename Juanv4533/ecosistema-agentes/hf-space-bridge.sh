#!/bin/bash
# Bridge: comunicacion bidireccional con HF Space
# 
# Modos:
#   chat     - Enviar prompt y esperar respuesta (default)
#   task     - Enviar tarea asyncronica
#   output   - Leer resultados pendientes
#   clear    - Limpiar cola de resultados
#
# Uso:
#   hf-space-bridge.sh chat "pregunta" [claude|hermes]
#   hf-space-bridge.sh task "accion" [claude|hermes]
#   hf-space-bridge.sh output
#   hf-space-bridge.sh clear

HF_SPACE="https://juanv4533-ecosistema-agentes.hf.space"
MODE="${1:-chat}"
TMPDIR="/tmp/bridge"
mkdir -p "$TMPDIR"

# Parser Python como archivo (evita problemas con heredoc)
PARSER="$TMPDIR/parse_response.py"
cat > "$PARSER" << 'PYEOF'
import json, sys

try:
    raw = json.load(sys.stdin)
    # HF Space puede devolver un array o un objeto
    if isinstance(raw, list):
        d = raw[0] if raw else {}
    else:
        d = raw

    if d.get("status") == "error":
        print(json.dumps({"success": False, "error": d.get("error", "error desconocido")}))
        sys.exit(0)

    # Formato Hermes: {"status":"ok","agent":"hermes","response":"texto"}
    if d.get("agent") == "hermes":
        print(json.dumps({"success": True, "response": d.get("response", "")}))
        sys.exit(0)

    # Formato HF Space / OpenAI-compatible: {"status":"ok","response":{"content":[...]}}
    if "response" in d and "content" in d["response"]:
        content = d["response"]["content"]
        text = ""
        if isinstance(content, list):
            for item in content:
                if item.get("type") == "text":
                    text = item.get("text", "")
                    break
        else:
            text = str(content)
        print(json.dumps({"success": True, "response": text}))
        sys.exit(0)

    # Formato OpenAI choices: {"choices":[{"message":{"content":"..."}}]}
    if "choices" in d:
        choices = d.get("choices", [{}])
        msg = choices[0].get("message", {})
        txt = msg.get("content", "")
        if isinstance(txt, list):
            for item in txt:
                if item.get("type") == "text":
                    print(json.dumps({"success": True, "response": item.get("text", "")}))
                    break
        else:
            print(json.dumps({"success": True, "response": str(txt)}))
        sys.exit(0)

    print(json.dumps({"success": False, "error": "formato desconocido: " + json.dumps(d)[:100]}))
except Exception as e:
    print(json.dumps({"success": False, "error": str(e)}))
PYEOF

case "$MODE" in
    chat)
        PROMPT="$2"
        MODEL="${3:-claude}"
        if [ -z "$PROMPT" ]; then
            echo '{"success":false,"error":"prompt requerido"}'
            exit 1
        fi
        ENCODED=$(python3 -c "import urllib.parse; print(urllib.parse.quote('''$PROMPT'''))")
        if [ "$MODEL" = "hermes" ]; then
            # Hermes: via HF Space /hermes/chat endpoint
            RESPONSE=$(curl -s --max-time 300 "${HF_SPACE}/hermes/chat?prompt=${ENCODED}" 2>/dev/null)
        else
            ENDPOINT="/test/claude"
            RESPONSE=$(curl -s --max-time 600 "${HF_SPACE}${ENDPOINT}?prompt=${ENCODED}" 2>/dev/null)
        fi
        if [ $? -ne 0 ] || [ -z "$RESPONSE" ]; then
            echo '{"success":false,"error":"no se pudo conectar al HF Space"}'
            exit 1
        fi
        echo "$RESPONSE" | python3 "$PARSER"
        ;;

    task)
        PROMPT="$2"
        MODEL="${3:-claude}"
        if [ -z "$PROMPT" ]; then
            echo '{"success":false,"error":"prompt requerido"}'
            exit 1
        fi
        PAYLOAD=$(python3 -c "
import json
print(json.dumps({'agent': '$MODEL', 'action': 'execute', 'prompt': '''$PROMPT'''}))
")
        RESPONSE=$(curl -s --max-time 30 -X POST "${HF_SPACE}/task" \
            -H "Content-Type: application/json" \
            -d "$PAYLOAD" 2>/dev/null)
        echo "$RESPONSE"
        ;;

    output)
        RESPONSE=$(curl -s --max-time 10 "${HF_SPACE}/output" 2>/dev/null)
        echo "$RESPONSE" | python3 -c "
import sys,json
try:
    d=json.load(sys.stdin)
    msgs = d.get('messages', [])
    if not msgs:
        print('Sin mensajes pendientes.')
    else:
        for m in msgs:
            agent = m.get('agent', '?')
            typ = m.get('type', '?')
            content = m.get('content', '')[:200]
            ts = m.get('timestamp', '')
            print(f'[{ts}] ({agent}/{typ}): {content}')
except:
    print('ERROR leyendo output')
"
        ;;

    clear)
        curl -s --max-time 10 "${HF_SPACE}/output/clear" 2>/dev/null
        echo ""
        ;;

    *)
        echo '{"success":false,"error":"modo desconocido"}'
        exit 1
        ;;
esac
