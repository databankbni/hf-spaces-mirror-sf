import os, json, http.server, socketserver

PORT = int(os.environ.get("PORT", 7860))

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=os.path.join(os.path.dirname(__file__), "dist"), **kw)

    def do_GET(self):
        if self.path == "/env.js":
            env = {}
            for k, v in os.environ.items():
                if k.startswith("VITE_"):
                    env[k] = v
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript")
            self.end_headers()
            self.wfile.write(f"window.__ENV__ = {json.dumps(env)};\n".encode())
            return
        super().do_GET()

if __name__ == "__main__":
    with socketserver.TCPServer(("0.0.0.0", PORT), Handler) as httpd:
        print(f"http://0.0.0.0:{PORT}")
        httpd.serve_forever()
