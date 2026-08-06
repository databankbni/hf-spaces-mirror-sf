import sys

with open('entrypoint.sh', 'r') as f:
    lines = f.readlines()

# Find the start of the incorrect inner if block
# Look for pattern: '        if ! kill -0 $WORKER_PID 2>/dev/null; then' that is inside the health if block.
# We'll find the index of the line that contains 'echo "[monitor] Nuevo health PID: $HEALTH_PID"'
# Then look for the next line that starts with exactly 8 spaces and 'if ! kill -0 $WORKER_PID'
start = None
for i, line in enumerate(lines):
    if 'echo "[monitor] Nuevo health PID: $HEALTH_PID"' in line:
        # search forward
        for j in range(i+1, len(lines)):
            if lines[j].startswith('        if ! kill -0 $WORKER_PID 2>/dev/null; then'):
                start = j
                break
        break

if start is None:
    print("Could not find start of incorrect block")
    sys.exit(1)

# Find the end of that if block: the matching fi at same indentation level (8 spaces)
# We'll scan forward and count nested if/fi? But we know it's a simple if-fi with no nesting.
for k in range(start+1, len(lines)):
    if lines[k].strip() == 'fi' and lines[k].startswith('        '):
        end = k
        break
else:
    print("Could not find end of incorrect block")
    sys.exit(1)

# Remove lines from start to end inclusive
del lines[start:end+1]

# Now we need to ensure we have a worker check at the same level as health and proxy.
# We already attempted to add one after health fi, but we might have duplicated.
# Let's also remove any duplicate worker checks that might have been added after health fi.
# We'll find the line after the health fi (the correct place) and ensure we have exactly one worker block.

# Find the line index of the health fi (the one that closes the health if)
health_fi = None
for i, line in enumerate(lines):
    if 'echo "[monitor] Nuevo health PID: $HEALTH_PID"' in line:
        # find the fi after this
        for j in range(i+1, len(lines)):
            if lines[j].strip() == 'fi' and lines[j].startswith('        '):
                health_fi = j
                break
        break

if health_fi is None:
    print("Could not find health fi")
    sys.exit(1)

# Now check if there is already a worker block right after health_fi.
# Look for the next lines that start with '        if ! kill -0 $WORKER_PID'
worker_start = None
for i in range(health_fi+1, len(lines)):
    if lines[i].startswith('        if ! kill -0 $WORKER_PID 2>/dev/null; then'):
        worker_start = i
        break

if worker_start is not None:
    # There is already a worker block; we need to ensure it's correct and not duplicated.
    # Find its end
    for j in range(worker_start+1, len(lines)):
        if lines[j].strip() == 'fi' and lines[j].startswith('        '):
            worker_end = j
            break
    else:
        worker_end = None
    # If there is another worker block after this, delete duplicates.
    # Look for another worker start after worker_end+1
    for k in range(worker_end+1, len(lines)):
        if lines[k].startswith('        if ! kill -0 $WORKER_PID 2>/dev/null; then'):
            # duplicate found, remove from k to its matching fi
            for l in range(k+1, len(lines)):
                if lines[l].strip() == 'fi' and lines[l].startswith('        '):
                    dup_end = l
                    del lines[k:dup_end+1]
                    break
            break

else:
    # Insert worker block after health_fi
    to_insert = [
        '        if ! kill -0 $WORKER_PID 2>/dev/null; then\n',
        '            echo "[monitor] Worker caido! Reiniciando..."\n',
        '            python3 -m hermes.worker --run &\n',
        '            WORKER_PID=$!\n',
        '            echo "[monitor] Nuevo worker PID: $WORKER_PID"\n',
        '        fi\n'
    ]
    lines = lines[:health_fi+1] + to_insert + lines[health_fi+1:]

with open('entrypoint.sh', 'w') as f:
    f.writelines(lines)

print("Fixed entrypoint.sh")
