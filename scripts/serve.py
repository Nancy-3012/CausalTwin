"""Run the site and the live analysis locally, one command, no Vercel:  python scripts/serve.py [port]   then open http://localhost:8000
Uses the same service code as the Vercel function (src/cgt/service.py)."""
import os, sys
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
sys.path.insert(0, "src")
from cgt import service
SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=SITE, **k)

    def do_POST(self):
        if self.path.split("?")[0] != "/api/analyze":
            self.send_error(404); return
        n = min(int(self.headers.get("content-length") or 0), service.MAX_BODY_BYTES + 1)
        code, text = service.handle_request(self.rfile.read(n)); b = text.encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def log_message(self, *a): pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f"site and live analysis on http://localhost:{port}  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
