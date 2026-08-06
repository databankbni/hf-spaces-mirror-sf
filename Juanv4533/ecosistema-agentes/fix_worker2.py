import sys

with open('entrypoint.sh', 'r') as f:
    lines = f.readlines()

# Remove worker start block
for i, line in enumerate(lines):
    if '# 10.5. Iniciar worker de Hermes en background' in line:
        # remove this line and the next 3 lines
        del lines[i:i+4]
        break

# Find while loop line
while_idx = None
for i, line in enumerate(lines):
    if line.strip() == '(':
        # look ahead for while line
        if i+1 < len(lines) and 'while true; do' in lines[i+1]:
            while_idx = i+1
            break
if while_idx is None:
    print("Could not find while loop")
    sys.exit(1)

# Find matching done line: look for a line that starts with '    done' after while_idx
done_idx = None
for i in range(while_idx+1, len(lines)):
    if lines[i].startswith('    done'):
        done_idx = i
        break
if done_idx is None:
    print("Could not find done line")
    sys.exit(1)

# Replace lines[while_idx+1 : done_idx] with new body
new_body = [
    '        sleep 30\n',
    '        if ! kill -0 $PROXY_PID 2>/dev/null; then\n',
    '            echo "[monitor] Proxy caido! Reiniciando..."\n',
    '            python3 /app/anthropic_proxy_active.py &\n',
    '            PROXY_PID=$!\n',
    '            echo "[monitor] Nuevo proxy PID: $PROXY_PID"\n',
    '        fi\n',
    '        if ! kill -0 $HEALTH_PID 2>/dev/null; then\n',
    '            echo "[monitor] Health server caido! Reiniciando..."\n',
    '            python3 /app/health_server.py &\n',
    '            HEALTH_PID=$!\n',
    '            echo "[monitor] Nuevo health PID: $HEALTH_PID"\n',
    '        fi\n'
]

lines = lines[:while_idx+1] + new_body + lines[done_idx:]

with open('entrypoint.sh', 'w') as f:
    f.writelines(lines)

print("Fixed")
