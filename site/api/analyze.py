"""Vercel function: POST /api/analyze runs the real decision engine (see cgt_engine/service.py). Same code as src/cgt, copied by scripts/sync_api.py."""
import os, sys
from http.server import BaseHTTPRequestHandler
# the engine copy lives next to api/, not inside it: every .py file in api/ would become its own function
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cgt_engine import service


class handler(BaseHTTPRequestHandler):
    def _send(self, code, text):
        b = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        try:
            n = int(self.headers.get("content-length") or 0)
        except ValueError:
            n = 0
        if n > service.MAX_BODY_BYTES:
            return self._send(413, '{"ok": false, "error": "the request is too large"}')
        code, text = service.handle_request(self.rfile.read(n))
        self._send(code, text)

    def do_GET(self):
        self._send(200, '{"ok": true, "service": "gearbox causal twin analysis", "use": "POST a JSON body with mode situation or data"}')
