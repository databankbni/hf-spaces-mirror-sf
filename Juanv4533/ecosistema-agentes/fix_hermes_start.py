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

# Find the line after the else block that ends before '# 13. Wait loop'
# We'll look for the line '# 13. Wait loop: si Hermes muere, esperar y reiniciar'
end_idx = None
for i in range(start_idx, len(lines)):
    if '# 13. Wait loop: si Hermes muere, esperar y reiniciar' in line:
        end_idx = i
        break

if end_idx is None:
    print("Could not find end marker")
    sys.exit(1)

# Replace lines[start_idx:end_idx] with new block.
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

lines = lines[:start_idx] + new_block + lines[end_idx:]

with open('entrypoint.sh', 'w') as f:
    f.writelines(lines)

print("Updated Hermes start block")
