import sys

with open('health_server.py', 'r') as f:
    lines = f.readlines()

# Find the start and end indices
start = None
for i, line in enumerate(lines):
    if line.strip() == 'elif self.path == "/hermes/chat":':
        start = i
        break
if start is None:
    print("Could not find elif line")
    sys.exit(1)

# Find the line after the try: line (should be start+2)
# We'll replace from line start+5 (import shlex) to line before except
# Let's just find the line numbers by scanning for the pattern.
# We'll replace lines[start+5 : start+?] until we see a line that starts with '            except subprocess.TimeoutExpired:'
# but we need to keep indentation.

# Let's find the line with 'except subprocess.TimeoutExpired:'
end = None
for i in range(start, len(lines)):
    if lines[i].strip().startswith('except subprocess.TimeoutExpired:'):
        end = i
        break
if end is None:
    print("Could not find except line")
    sys.exit(1)

# Now we need to replace lines from start+5 to end-1 inclusive? Let's see:
# The lines we want to replace are:
# line start+5: '                import shlex'
# start+6: '                log.info("Hermes chat: %s", prompt[:60])'
# start+7: '                cmd = f"/home/agent/.local/bin/hermes -z {shlex.quote(prompt)} chat"'
# start+8: '                r = subprocess.run('
# start+9: '                    ["su", "-", "agent", "-c", cmd],'
# start+10: '                    capture_output=True, text=True, timeout=180'
# start+11: '                )'
# start+12: '                self._json(200, {'
# start+13: '                    "status":"ok",'
# start+14: '                    "response":(r.stdout or r.stderr).strip(),'
# start+15: '                    "returncode":r.returncode'
# start+16: '                })'
# So up to start+16.
# Let's just replace lines[start+5 : start+17] (exclusive of start+17) with new block.

new_lines = [
    '                import shlex\n',
    '                hermes_path = os.path.expanduser("~/.local/bin/hermes")\n',
    '                if not os.path.exists(hermes_path):\n',
    '                    hermes_path = "/home/agent/.local/bin/hermes"\n',
    '                args = [hermes_path, "-z", prompt, "chat"]\n',
    '                log.info("Hermes chat: %s", prompt[:60])\n',
    '                r = subprocess.run(\n',
    '                    args,\n',
    '                    capture_output=True, text=True, timeout=180\n',
    '                )\n',
    '                self._json(200, {\n',
    '                    "status":"ok",\n',
    '                    "response":r.stdout.strip() if r.stdout else r.stderr.strip(),\n',
    '                    "returncode":r.returncode\n',
    '                })\n'
]

# Replace
lines = lines[:start+5] + new_lines + lines[end:]

with open('health_server.py', 'w') as f:
    f.writelines(lines)
print("Patched")
