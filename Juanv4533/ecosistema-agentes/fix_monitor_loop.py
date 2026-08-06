import sys

with open('entrypoint.sh', 'r') as f:
    lines = f.readlines()

# Find the line with 'while true; do' inside the monitor block.
# We'll locate the line '# 11. Lanzar proceso monitor en background' then the next line that starts with '('
# Actually easier: find the line that contains '(    while true; do' after the comment.
start_while = None
for i, line in enumerate(lines):
    if '# 11. Lanzar proceso monitor en background' in line:
        # look ahead for the line with '('
        for j in range(i+1, len(lines)):
            if lines[j].strip() == '(':
                # next line should be '    while true; do'
                if j+1 < len(lines) and 'while true; do' in lines[j+1]:
                    start_while = j+1  # index of '    while true; do'
                    break
        break

if start_while is None:
    print("Could not find while loop start")
    sys.exit(1)

# Find the matching 'done' for this while loop.
# We'll iterate from start_while+1, tracking depth of parentheses? Actually the while block is inside parentheses.
# We'll just look for a line that starts with '    done' and is at same indentation as the while line.
# But there may be nested loops? Not expected.
end_do = None
depth = 0
for i in range(start_while+1, len(lines)):
    stripped = lines[i].strip()
    if stripped.startswith('while'):
        depth += 1
    elif stripped.startswith('done') and lines[i].startswith('    '):
        if depth == 0:
            end_do = i
            break
        else:
            depth -= 1

if end_do is None:
    print("Could not find matching done")
    sys.exit(1)

# Now replace lines[start_while+1 : end_do] with the new block body.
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
    '        fi\n',
    '        if ! kill -0 $WORKER_PID 2>/dev/null; then\n',
    '            echo "[monitor] Worker caido! Reiniciando..."\n',
    '            python3 -m hermes.worker --run &\n',
    '            WORKER_PID=$!\n',
    '            echo "[monitor] Nuevo worker PID: $WORKER_PID"\n',
    '        fi\n'
]

# Replace
lines = lines[:start_while+1] + new_body + lines[end_do:]

with open('entrypoint.sh', 'w') as f:
    f.writelines(lines)

print("Fixed monitor loop")
