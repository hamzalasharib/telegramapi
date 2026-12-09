"""Vercel serverless proxy for the Spotify downloader (spotsaver.net API).
The browser pipeline broke because corsproxy.io now needs a paid key and
spotsaver rejects foreign-Origin POSTs. Server-side calls have neither
problem. Browser -> /api/spot {step, ...} -> spotsaver.net"""
import json, urllib.request, urllib.error, urllib.parse
from http.server import BaseHTTPRequestHandler

API = "https://spotsaver.net/api/"

_MEDIA_CACHE = {}  # url -> (content_type, bytes); warm-instance only, last 2

def _fetch_media(u):
    """Fetch a track file once (the tunnel URLs are short-lived) and
    buffer it so the browser player gets proper Range support."""
    if u in _MEDIA_CACHE:
        return _MEDIA_CACHE[u]
    r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (HamzaEditz)"})
    with urllib.request.urlopen(r, timeout=60) as resp:
        ctype = resp.headers.get_content_type() or ""
        if not (ctype.startswith("audio/") or ctype == "application/octet-stream"):
            raise ValueError("not audio: " + ctype)
        buf = bytearray()
        while True:
            chunk = resp.read(262144)
            if not chunk:
                break
            buf += chunk
            if len(buf) > 25 * 1024 * 1024:
                raise ValueError("file too large")
    data = (ctype, bytes(buf))
    _MEDIA_CACHE.clear()
    _MEDIA_CACHE[u] = data
    return data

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

SEARCH_API = "https://spotify.downloaderize.com/search.php"

def _search(req):
    """Spotify catalogue search (name -> real track links), proxied
    server-side and normalized to the HamzaEditz shape. All upstream
    errors are sanitized: no provider name or URL ever leaks out."""
    q = (req.get("q") or "").strip()
    if not q:
        return 400, {"success": False, "error": "Missing search query"}
    typ = (req.get("type") or "track").strip().lower()
    if typ not in ("track", "album", "artist", "playlist"):
        typ = "track"
    try:
        limit = int(req.get("limit", 30))
    except Exception:
        limit = 30
    limit = max(1, min(limit, 50))
    try:
        offset = int(req.get("offset", 0))
    except Exception:
        offset = 0
    offset = max(0, offset)
    url = SEARCH_API + "?" + urllib.parse.urlencode(
        {"q": q, "type": typ, "limit": limit, "offset": offset})
    r = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (HamzaEditz)"})
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = json.loads(resp.read().decode("utf-8", "ignore"))
    except Exception:
        return 502, {"success": False, "error": "Search is unavailable right now, please try again"}
    results = []
    for it in raw.get("results") or []:
        if not isinstance(it, dict):
            continue
        results.append({
            "type": it.get("type") or typ,
            "name": it.get("name") or "",
            "artist": it.get("subtitle") or "",
            "cover": it.get("cover") or "",
            "url": it.get("url") or "",
        })
    return 200, {"success": True, "total": raw.get("total", len(results)),
                 "results": results}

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
            if step == "search":
                code, obj = _search(req)
                return self._send(code, obj)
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
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if q.get("mode", [""])[0] != "media":
            return self._send(405, {"error": "POST only"})
        u = (q.get("u", [""]) or [""])[0]
        host = urllib.parse.urlparse(u).netloc.lower().split(":")[0]
        if not (host == "dlsrv.online" or host.endswith(".dlsrv.online")):
            return self._send(400, {"error": "Bad media host"})
        try:
            ctype, data = _fetch_media(u)
        except Exception as e:
            return self._send(502, {"error": f"Media unavailable: {str(e)[:60]}"})
        total = len(data)
        start, end, code = 0, total - 1, 200
        rng = self.headers.get("Range", "")
        if rng.startswith("bytes="):
            try:
                a, _, b = rng[6:].split(",")[0].partition("-")
                if a:
                    start = int(a)
                    end = int(b) if b else total - 1
                else:
                    start = max(0, total - int(b))
                end = min(end, total - 1)
                if start <= end:
                    code = 206
                else:
                    start, end = 0, total - 1
            except Exception:
                start, end, code = 0, total - 1, 200
        body = data[start:end + 1]
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Accept-Ranges", "bytes")
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass
