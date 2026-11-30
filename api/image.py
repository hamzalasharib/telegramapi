"""AI image generator API for image.html.

The old upstream (famofc.site) is dead — its domain expired (verified
2026-11-05: HTTPS rejects the handshake, HTTP serves a parked-domain
page). New upstream: Pollinations (free, no key) — the same service the
Telegram quotes pipeline uses. The function verifies generation
server-side, then returns the page's expected shape:
{success: true, images: [{image_url, prompt, id}]}
GET /api/image?prompt=<text>&aspectRatio=<square|landscape|portrait>

Since 2026-11-29 the returned image_url is a LOCAL relay URL
(/api/image?mode=img&prompt&aspectRatio&seed — same seed, so the same
generated image), and mode=img streams the bytes from here. The
upstream host therefore appears neither in the page nor in responses.
"""
import json, random, urllib.request, urllib.parse, urllib.error
from http.server import BaseHTTPRequestHandler

SIZES = {"square": (1024, 1024), "landscape": (1280, 720), "portrait": (720, 1280)}
UA = "Mozilla/5.0 (HamzaEditz)"
CHUNK = 65536


def _upstream_url(prompt, ratio, seed):
    w, h = SIZES.get(ratio, SIZES["square"])
    return ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
            + "?width=%d&height=%d&nologo=true&seed=%d" % (w, h, seed))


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
        prompt = (qs.get("prompt") or [""])[0].strip()
        ratio = (qs.get("aspectRatio") or ["square"])[0].strip().lower()
        if mode == "img":
            return self._mode_img(qs, prompt, ratio)
        if not prompt:
            return self._send({"success": False, "message": "Missing prompt"})
        seed = random.randint(1, 999999)
        url = _upstream_url(prompt, ratio, seed)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=50) as r:
                ctype = r.headers.get_content_type() or ""
                r.read()
            if not ctype.startswith("image/"):
                return self._send({"success": False, "message": "Generator did not return an image"}, 502)
            local = ("/api/image?mode=img&prompt=" + urllib.parse.quote(prompt)
                     + "&aspectRatio=" + urllib.parse.quote(ratio)
                     + "&seed=%d" % seed)
            return self._send({"success": True, "images": [{"image_url": local, "prompt": prompt, "id": seed}]})
        except Exception:
            return self._send({"success": False, "message": "Generator unavailable"}, 502)

    def _mode_img(self, qs, prompt, ratio):
        if not prompt:
            return self._send({"success": False, "message": "Missing prompt"}, 400)
        try:
            seed = int((qs.get("seed") or ["1"])[0])
        except ValueError:
            seed = 1
        url = _upstream_url(prompt, ratio, seed)
        headers = {"User-Agent": UA, "Accept": "image/*,*/*"}
        rng = self.headers.get("Range")
        if rng:
            headers["Range"] = rng
        try:
            resp = urllib.request.urlopen(
                urllib.request.Request(url, headers=headers), timeout=50)
        except urllib.error.HTTPError as e:
            return self._send({"success": False, "message": "Image unavailable"}, e.code)
        except Exception:
            return self._send({"success": False, "message": "Image unavailable"}, 502)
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
