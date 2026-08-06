import sys

with open('entrypoint.sh', 'r') as f:
    lines = f.readlines()

# Find the line index of the fi that closes the health if.
# We'll look for the pattern '        fi' that comes after the health echo.
# We'll iterate and when we see the health echo, we set a flag, then look for the next fi at same indent level.
# Simpler: find the line with 'echo "[monitor] Nuevo health PID: $HEALTH_PID"' then find the next line that starts with exactly 8 spaces and 'fi'.
for i, line in enumerate(lines):
    if 'echo "[monitor] Nuevo health PID: $HEALTH_PID"' in line:
        # search forward for the fi
        for j in range(i+1, len(lines)):
            if lines[j].strip() == 'fi' and lines[j].startswith('        '):
                insert_after = j
                break
        break
else:
    print("Could not find health echo")
    sys.exit(1)

# Insert after that fi line
to_insert = [
    '        if ! kill -0 $WORKER_PID 2>/dev/null; then\n',
    '            echo "[monitor] Worker caido! Reiniciando..."\n',
    '            python3 -m hermes.worker --run &\n',
    '            WORKER_PID=$!\n',
    '            echo "[monitor] Nuevo worker PID: $WORKER_PID"\n',
    '        fi\n'
]

lines = lines[:insert_after+1] + to_insert + lines[insert_after+1:]

with open('entrypoint.sh', 'w') as f:
    f.writelines(lines)

print("Inserted worker check after health fi")
