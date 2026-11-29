"""Quran API for QURAN.html — forwards to the official AlQuran Cloud API.

GET /api/quran?path=<surah | surah/114 | surah/1/en.asad | ...>
Returns the upstream JSON. Since 2026-11-29 the ayah-audio URLs in the
audio edition (served from the upstream's audio CDN) are rewritten to
the local relay below, so no upstream host appears in response bodies.

GET /api/quran?mode=audio&u=<base64url> relays one audio file from the
allowlisted audio CDN, honouring the browser's Range header.
"""
import base64, json, urllib.request, urllib.parse, urllib.error
from http.server import BaseHTTPRequestHandler

UA = "HamzaEditz/1.0"
CHUNK = 65536
AUDIO_HOST = "cdn.islamic.network"


def _audio_url(u):
    b = base64.urlsafe_b64encode(u.encode()).decode().rstrip("=")
    return "/api/quran?mode=audio&u=" + b


def _scrub(obj):
    if isinstance(obj, dict):
        return {k: _scrub(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(v) for v in obj]
    if isinstance(obj, str) and obj.startswith("https://" + AUDIO_HOST + "/"):
        return _audio_url(obj)
    return obj


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        mode = (qs.get("mode") or [""])[0].strip().lower()
        if mode == "audio":
            return self._mode_audio(qs)
        path = (qs.get("path") or ["surah"])[0].strip().lstrip("/")
        if ".." in path:
            return self._send({"code": 400, "status": "error", "data": "bad path"}, 400)
        api = "https://api.alquran.cloud/v1/" + urllib.parse.quote(path, safe="/.")
        req = urllib.request.Request(api, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
            return self._send(_scrub(data))
        except Exception:
            return self._send({"code": 502, "status": "error",
                               "data": "Service unavailable"}, 502)

    def _mode_audio(self, qs):
        u64 = (qs.get("u") or [""])[0].strip()
        try:
            pad = "=" * (-len(u64) % 4)
            u = base64.urlsafe_b64decode((u64 + pad).encode()).decode()
        except Exception:
            return self._send({"code": 400, "status": "error", "data": "bad request"}, 400)
        parts = urllib.parse.urlparse(u)
        if parts.scheme != "https" or (parts.hostname or "") != AUDIO_HOST:
            return self._send({"code": 400, "status": "error", "data": "bad request"}, 400)
        headers = {"User-Agent": UA, "Accept": "*/*"}
        rng = self.headers.get("Range")
        if rng:
            headers["Range"] = rng
        try:
            resp = urllib.request.urlopen(
                urllib.request.Request(u, headers=headers), timeout=30)
        except urllib.error.HTTPError as e:
            return self._send({"code": e.code, "status": "error",
                               "data": "Audio unavailable"}, e.code)
        except Exception:
            return self._send({"code": 502, "status": "error",
                               "data": "Audio unavailable"}, 502)
        with resp:
            self.send_response(resp.status)
            for name in ("Content-Type", "Content-Length", "Content-Range",
                         "Accept-Ranges", "ETag", "Last-Modified"):
                v = resp.headers.get(name)
                if v:
                    self.send_header(name, v)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            while True:
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    break

    def _send(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "public, max-age=86400")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass
