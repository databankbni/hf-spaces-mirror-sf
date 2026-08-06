import sys

with open('entrypoint.sh', 'r') as f:
    lines = f.readlines()

start = None
for i, line in enumerate(lines):
    if '# 12. Iniciar Hermes como proceso principal' in line:
        start = i
        break

if start is None:
    print("Start not found")
    sys.exit(1)

end = None
for i in range(start, len(lines)):
    if '# 13. Wait loop: si Hermes muere, esperar y reiniciar' in lines[i]:
        end = i
        break

if end is None:
    print("End not found")
    sys.exit(1)

new_block = [
    '# 12. Iniciar Hermes como proceso principal\n',
    'HERMES_BIN=$(which hermes || echo "/home/juanvalbuena287/.local/bin/hermes")\n',
    'if [ -f "$HERMES_BIN" ]; then\n',
    '    echo "Iniciando Hermes como proceso principal..."\n',
    '    export PATH="/home/juanvalbuena287/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"\n',
    '    export OPENROUTER_API_KEY="$OPENROUTER_API_KEY"\n',
    '    export HERMES_HOME="/home/juanvalbuena287/.hermes"\n',
    '    "$HERMES_BIN" gateway run &\n',
    '    HERMES_PID=$!\n',
    '    echo "Hermes PID: $HERMES_PID"\n',
    'else\n',
    '    echo "⚠️ Hermes no instalado — continuando sin Hermes"\n',
    '    HERMES_PID=0\n',
    'fi\n'
]

lines = lines[:start] + new_block + lines[end:]

with open('entrypoint.sh', 'w') as f:
    f.writelines(lines)

print("Replaced Hermes block")
