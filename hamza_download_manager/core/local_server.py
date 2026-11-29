"""Secure local bridge for the browser extension.

- Listens ONLY on 127.0.0.1.
- Every request must carry the per-install token (X-HDM-Token) generated on first
  run and stored in settings; the extension is given the token once by the user
  from HDM Settings > Browser Integration. Requests without it get 401.
- Endpoints: GET /ping, POST /download {url, filename}
"""
import json, secrets, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

def ensure_token(db):
    tok = db.get_setting("bridge_token", "")
    if not tok:
        tok = secrets.token_urlsafe(24); db.set_setting("bridge_token", tok)
    return tok

def start_bridge(db, manager, on_added=None):
    token = ensure_token(db); port = int(db.get_setting("bridge_port", "8765"))
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _auth(self): return self.headers.get("X-HDM-Token") == token
        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            if self.path == "/ping": self._send(200, {"app": "HDM", "ok": True})
            else: self._send(404, {"ok": False})
        def do_POST(self):
            if not self._auth(): return self._send(401, {"ok": False, "error": "bad token"})
            if self.path != "/download": return self._send(404, {"ok": False})
            try:
                n = int(self.headers.get("Content-Length", 0))
                data = json.loads(self.rfile.read(n) or b"{}")
                d, dup = manager.add_url(data.get("url",""), data.get("filename",""))
                if on_added: on_added(d)
                self._send(200, {"ok": True, "id": d.id, "duplicate": dup})
            except Exception as e:
                self._send(400, {"ok": False, "error": str(e)})
    server = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, port, token
