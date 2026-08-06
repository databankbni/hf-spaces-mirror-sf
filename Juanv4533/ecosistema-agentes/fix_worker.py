import sys

with open('entrypoint.sh', 'r') as f:
    lines = f.readlines()

# Remove worker start block (lines 149-152 inclusive, 0-indexed)
# Actually line numbers are 1-indexed; we need to convert.
# We'll find the line with '# 10.5. Iniciar worker de Hermes en background'
start_remove = None
for i, line in enumerate(lines):
    if '# 10.5. Iniciar worker de Hermes en background' in line:
        start_remove = i
        break
if start_remove is None:
    print("Could not find worker start comment")
    sys.exit(1)
# Find the line after the echo that ends the block; we know it's 4 lines total (comment, echo, python, export, echo)
end_remove = start_remove + 4  # inclusive index
# Verify that line at end_remove is the echo 'Worker PID: $WORKER_PID'
if 'echo "Worker PID: $WORKER_PID"' not in lines[end_remove]:
    # maybe extra spaces; just remove 4 lines
    pass
del lines[start_remove:end_remove+1]

# Now find the while loop inside the monitor block.
# We'll locate the line '(    while true; do' after the comment '# 11. Lanzar proceso monitor en background'
start_while = None
for i, line in enumerate(lines):
    if '# 11. Lanzar proceso monitor en background' in line:
        # look for '('
        for j in range(i+1, len(lines)):
            if lines[j].strip() == '(':
                # next line should be the while line
                if j+1 < len(lines) and 'while true; do' in lines[j+1]:
                    start_while = j+1
                    break
        break
if start_while is None:
    print("Could not find while loop start")
    sys.exit(1)

# Find the matching 'done' for this while loop.
# We'll search forward and keep track of parentheses depth for the outer '('.
depth = 0
end_do = None
for i in range(start_while+1, len(lines)):
    stripped = lines[i].strip()
    if stripped.startswith('('):
        depth += 1
    elif stripped.startswith(')'):
        if depth == 0:
            end_do = i
            break
        else:
            depth -= 1
    elif started := False  # we need to know when we entered the while block's body.
# Actually easier: we know the while block ends at a line that starts with '    done' and is at same indentation as the '(' line? 
# Let's just find the line that starts with '    done' after start_while, assuming no nested loops.
for i in range(start_while+1, len(lines)):
    if lines[i].startswith('    done'):
        end_do = i
        break
if end_do is None:
    print("Could not find done line")
    sys.exit(1)

# Replace lines[start_while+1 : end_do] with new body without worker check.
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

lines = lines[:start_while+1] + new_body + lines[end_do:]

with open('entrypoint.sh', 'w') as f:
    f.writelines(lines)

print("Removed worker start and updated monitor loop")
