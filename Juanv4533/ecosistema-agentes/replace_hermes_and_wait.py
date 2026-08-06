import sys

with open('entrypoint.sh', 'r') as f:
    lines = f.readlines()

# Find the line with '# 12. Iniciar Hermes como proceso principal'
start_idx = None
for i, line in enumerate(lines):
    if '# 12. Iniciar Hermes como proceso principal' in line:
        start_idx = i
        break
if start_idx is None:
    print("Could not find Hermes start comment")
    sys.exit(1)

# Find the end of file
end_idx = len(lines)

# New block to insert
new_block = [
    '# 12. Iniciar Hermes como proceso principal (con respawn)\n',
    'while true; do\n',
    '    HERMES_BIN=$(which hermes || echo "/home/juanvalbuena287/.local/bin/hermes")\n',
    '    if [ -f "$HERMES_BIN" ]; then\n',
    '        echo "Iniciando Hermes como proceso principal..."\n',
    '        export PATH="/home/juanvalbuena287/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"\n',
    '        export OPENROUTER_API_KEY="$OPENROUTER_API_KEY"\n',
    '        export HERMES_HOME="/home/juanvalbuena287/.hermes"\n',
    '        "$HERMES_BIN" gateway run &\n',
    '        HERMES_PID=$!\n',
    '        echo "Hermes PID: $HERMES_PID"\n',
    '        wait $HERMES_PID 2>/dev/null\n',
    '        EXIT_CODE=$?\n',
    '        echo "Hermes termino con codigo $EXIT_CODE — reiniciando en 5s..."\n',
    '        sleep 5\n',
    '    else\n',
    '        echo "⚠️ Hermes no instalado — esperando 30s antes de reintentar"\n',
    '        sleep 30\n',
    '    fi\n',
    'done\n'
]

# Replace from start_idx to end of file
lines = lines[:start_idx] + new_block

with open('entrypoint.sh', 'w') as f:
    f.writelines(lines)

print("Replaced Hermes block and wait loop with respawn loop")
