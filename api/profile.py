"""TikTok profile API for user.html — forwards to the profile worker API.

GET /api/profile?username=<name> → the worker's JSON. Since 2026-11-29
the response is scrubbed the same way as /api/tiktok: TikTok-CDN media
URLs (avatar, covers) are rewritten to the local relay below so no
upstream host appears in the response body, and errors are neutral.

GET /api/profile?mode=media&u=<base64url> relays one allowlisted media
file, honouring the browser's Range header.
"""
import base64, json, urllib.request, urllib.parse, urllib.error
from http.server import BaseHTTPRequestHandler

UA = "Mozilla/5.0 (HamzaEditz)"
CHUNK = 65536
MEDIA_HOST_SUFFIXES = ("tiktokcdn.com", "tiktokcdn-us.com",
                       "tiktokcdn-in.com", "tikwm.com")


def _host_ok(host):
    host = (host or "").lower()
    return any(host == s or host.endswith("." + s)
               for s in MEDIA_HOST_SUFFIXES)


def _media_url(u):
    b = base64.urlsafe_b64encode(u.encode()).decode().rstrip("=")
    return "/api/profile?mode=media&u=" + b


def _scrub(obj):
    if isinstance(obj, dict):
        return {k: _scrub(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(v) for v in obj]
    if isinstance(obj, str) and obj.startswith(("http://", "https://")):
        try:
            host = urllib.parse.urlparse(obj).hostname or ""
        except Exception:
            return obj
        if _host_ok(host):
            return _media_url(obj)
    return obj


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
    def do_GET(self):
        if _hz_blocked(self): return
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        mode = (qs.get("mode") or [""])[0].strip().lower()
        if mode == "media":
            return self._mode_media(qs)
        username = (qs.get("username") or [""])[0].strip().lstrip("@")
        if not username:
            return self._send({"status": "error", "message": "Missing username"})
        api = "https://tiktokinfov10.itfreeforever.workers.dev/?username=" + urllib.parse.quote(username)
        req = urllib.request.Request(api, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
            return self._send(_scrub(data))
        except Exception:
            return self._send({"status": "error",
                               "message": "Service unavailable"}, 502)

    def _mode_media(self, qs):
        u64 = (qs.get("u") or [""])[0].strip()
        try:
            pad = "=" * (-len(u64) % 4)
            u = base64.urlsafe_b64decode((u64 + pad).encode()).decode()
        except Exception:
            return self._send({"status": "error", "message": "Bad request"}, 400)
        parts = urllib.parse.urlparse(u)
        if parts.scheme != "https" or not _host_ok(parts.hostname):
            return self._send({"status": "error", "message": "Bad request"}, 400)
        headers = {"User-Agent": UA, "Accept": "*/*"}
        rng = self.headers.get("Range")
        if rng:
            headers["Range"] = rng
        try:
            resp = urllib.request.urlopen(
                urllib.request.Request(u, headers=headers), timeout=30)
        except urllib.error.HTTPError as e:
            return self._send({"status": "error",
                               "message": "Media unavailable"}, e.code)
        except Exception:
            return self._send({"status": "error",
                               "message": "Media unavailable"}, 502)
        with resp:
            self.send_response(resp.status)
            for name in ("Content-Type", "Content-Length", "Content-Range",
                         "Accept-Ranges", "ETag", "Last-Modified"):
                v = resp.headers.get(name)
                if v:
                    self.send_header(name, v)
            self.send_header("Access-Control-Allow-Origin", "*")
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
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass
