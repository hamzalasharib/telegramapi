"""Vercel serverless proxy for the Spotify downloader (spotsaver.net API).
The browser pipeline broke because corsproxy.io now needs a paid key and
spotsaver rejects foreign-Origin POSTs. Server-side calls have neither
problem. Browser -> /api/spot {step, ...} -> spotsaver.net"""
import json, urllib.request, urllib.error, urllib.parse
from http.server import BaseHTTPRequestHandler

API = "https://spotsaver.net/api/"

def call(method, path, payload=None, params=None):
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(url, data=data, method=method,
        headers={"Content-Type": "application/json",
                 "Accept": "application/json",
                 "User-Agent": "Mozilla/5.0 (HamzaEditz)"})
    with urllib.request.urlopen(r, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8", "ignore"))

def _hz_blocked(h):
    """Origin lock (added 2026-12-01): only pages on Hamza's own
    domains may call this API. Direct scripts and other websites
    get a 403, so the APIs cannot be hot-linked or scraped casually."""
    ref = h.headers.get("Origin") or h.headers.get("Referer") or ""
    host = ref.split("://", 1)[-1].split("/")[0].split(":")[0].lower() if ref else ""
    if host in ("hamzaeditz.tech", "www.hamzaeditz.tech",
                "hamzaeditz.eu.cc", "www.hamzaeditz.eu.cc",
                "localhost", "127.0.0.1"):
        return False
    body = b'{"success":false,"error":"Forbidden"}'
    try:
        h.send_response(403)
        h.send_header("Content-Type", "application/json")
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)
    except Exception:
        pass
    return True


class handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if _hz_blocked(self): return
        try:
            n = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._send(400, {"error": "Bad request"})
        step = req.get("step")
        try:
            if step == "spotify":
                return self._send(200, call("GET", "spotify/", params={"url": req.get("url", "")}))
            if step == "get-id":
                return self._send(200, call("POST", "get-id/", {"title": req.get("title", ""), "artist": req.get("artist", "")}))
            if step == "download":
                return self._send(200, call("POST", "download/", {
                    "videoId": req.get("videoId"), "candidateIds": req.get("candidateIds", []),
                    "format": req.get("format", "mp3"), "title": req.get("title", ""),
                    "licenseKey": req.get("licenseKey")}))
            return self._send(400, {"error": "Unknown step"})
        except urllib.error.HTTPError as e:
            try:
                return self._send(200, json.loads(e.read().decode("utf-8", "ignore")))
            except Exception:
                return self._send(502, {"error": f"Upstream {e.code}"})
        except Exception as e:
            return self._send(502, {"error": f"Upstream unreachable: {str(e)[:80]}"})

    def do_GET(self):
        if _hz_blocked(self): return
        return self._send(405, {"error": "POST only"})

    def log_message(self, *args):
        pass
