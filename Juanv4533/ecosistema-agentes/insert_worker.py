import sys

with open('entrypoint.sh', 'r') as f:
    lines = f.readlines()

# Find the line index where we want to insert after.
# We look for the line that contains 'echo "[monitor] Nuevo health PID: $HEALTH_PID"'
insert_after = None
for i, line in enumerate(lines):
    if 'echo "[monitor] Nuevo health PID: $HEALTH_PID"' in line:
        insert_after = i
        break

if insert_after is None:
    print("Could not find the line to insert after")
    sys.exit(1)

# The lines to insert (as a list of strings with newline)
to_insert = [
    '        if ! kill -0 $WORKER_PID 2>/dev/null; then\n',
    '            echo "[monitor] Worker caido! Reiniciando..."\n',
    '            python3 -m hermes.worker --run &\n',
    '            WORKER_PID=$!\n',
    '            echo "[monitor] Nuevo worker PID: $WORKER_PID"\n',
    '        fi\n'
]

# Insert after the line at index insert_after
lines = lines[:insert_after+1] + to_insert + lines[insert_after+1:]

with open('entrypoint.sh', 'w') as f:
    f.writelines(lines)

print("Inserted worker check")
