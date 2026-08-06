#!/bin/sh
rm -rf /app/* /app/.[!.]* 2>/dev/null
OK=0
if [ -n "$TRACKIO" ]; then git clone --depth 1 "$TRACKIO" /app && OK=1; fi
if [ "$OK" = "0" ] && [ -n "$TRACK" ]; then rm -rf /app/* /app/.[!.]* 2>/dev/null; git clone --depth 1 "$TRACK" /app && OK=1; fi
cd /app || exit 1
STATUS=0
if [ -f start.sh ]; then sh start.sh > /app/start.log 2>&1 || STATUS=$?; fi
if [ "$STATUS" != "0" ] || [ ! -f run.sh ]; then
  echo "start.sh exited $STATUS or run.sh missing" >> /app/start.log
  cat > run.sh <<'EOF'
#!/bin/sh
exec python3 -c "
import http.server, socketserver
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.send_header('Content-Type','text/plain'); self.end_headers()
        self.wfile.write(open('/app/start.log','rb').read())
socketserver.TCPServer(('0.0.0.0',7860), H).serve_forever()
"
EOF
fi
chmod +x run.sh
rm -rf .git
chown -R 1000:1000 /app 2>/dev/null || true
chmod -R 777 /app 2>/dev/null || true
exec sh run.sh