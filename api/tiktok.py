"""TikTok downloader API for tiktok.html and v2.html.

GET /api/tiktok?url=<tiktok video url>
Returns the upstream JSON ({code: 0, data: {...}}) so the page and a
future app share one contract — with one change since 2026-11-29:
media URLs in the response (play/cover/avatar/music on the upstream's
CDNs) are rewritten to the local relay below, so no upstream host
appears in any response body either. On upstream failure the error is
neutral: {code: -1, msg: "Service unavailable"}.

GET /api/tiktok?mode=media&u=<base64url> relays one allowlisted media
file, honouring the browser's Range header (video preview/download).

GET /api/tiktok?mode=dl&url=<tiktok url> is the clean contract for
downloader.html: normalized fields only (title/author/cover plus
labelled download links), every media URL already on the local relay.
"""
import base64, json, urllib.request, urllib.parse, urllib.error
from http.server import BaseHTTPRequestHandler

UA = "Mozilla/5.0 (HamzaEditz)"
CHUNK = 65536
MEDIA_HOST_SUFFIXES = ("tikwm.com", "tiktokcdn.com", "tiktokcdn-us.com",
                       "tiktokcdn-in.com")


def _host_ok(host):
    host = (host or "").lower()
    return any(host == s or host.endswith("." + s)
               for s in MEDIA_HOST_SUFFIXES)


def _media_url(u):
    b = base64.urlsafe_b64encode(u.encode()).decode().rstrip("=")
    return "/api/tiktok?mode=media&u=" + b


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
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        mode = (qs.get("mode") or [""])[0].strip().lower()
        if mode == "media":
            # Media relay links are capability URLs (they embed a signed
            # CDN URL) and are opened by download buttons whose taps may
            # carry no Referer at all (rel="noreferrer", download
            # managers, in-app webviews) — the origin lock must not block
            # them or the user just sees "Forbidden". The data endpoint
            # below stays locked.
            return self._mode_media(qs)
        if _hz_blocked(self): return
        if mode == "dl":
            return self._mode_dl(qs)
        url = (qs.get("url") or [""])[0].strip()
        if not url:
            return self._send({"code": -1, "msg": "Missing url parameter"})
        api = "https://www.tikwm.com/api/?url=" + urllib.parse.quote(url, safe="")
        req = urllib.request.Request(api, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
            return self._send(_scrub(data))
        except Exception:
            return self._send({"code": -1, "msg": "Service unavailable"}, 502)

    def _mode_media(self, qs):
        u64 = (qs.get("u") or [""])[0].strip()
        try:
            pad = "=" * (-len(u64) % 4)
            u = base64.urlsafe_b64decode((u64 + pad).encode()).decode()
        except Exception:
            return self._send({"code": -1, "msg": "Bad request"}, 400)
        parts = urllib.parse.urlparse(u)
        if parts.scheme != "https" or not _host_ok(parts.hostname):
            return self._send({"code": -1, "msg": "Bad request"}, 400)
        headers = {"User-Agent": UA, "Accept": "*/*"}
        rng = self.headers.get("Range")
        if rng:
            headers["Range"] = rng
        try:
            resp = urllib.request.urlopen(
                urllib.request.Request(u, headers=headers), timeout=30)
        except urllib.error.HTTPError as e:
            return self._send({"code": -1, "msg": "Media unavailable"}, e.code)
        except Exception:
            return self._send({"code": -1, "msg": "Media unavailable"}, 502)
        with resp:
            self.send_response(resp.status)
            ctype = ""
            for name in ("Content-Type", "Content-Length", "Content-Range",
                         "Accept-Ranges", "ETag", "Last-Modified"):
                v = resp.headers.get(name)
                if v:
                    self.send_header(name, v)
                    if name == "Content-Type":
                        ctype = v
            if (qs.get("dl") or [""])[0] == "1":
                # Download on the same page: force a file download
                # instead of opening the media in a new tab.
                raw = (qs.get("name") or [""])[0]
                fname = "".join(c for c in raw
                                if c.isalnum() or c in "._-")[:80]
                if not fname:
                    ext = ("mp3" if ctype.startswith("audio")
                           else "jpg" if ctype.startswith("image")
                           else "mp4")
                    fname = "tiktok-download." + ext
                self.send_header(
                    "Content-Disposition",
                    'attachment; filename="' + fname + '"')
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

    def _mode_dl(self, qs):
        """Clean contract for the downloader page: normalized fields
        only, every media URL already rewritten to the local relay
        (with download params on the save links) — the raw upstream
        payload and its hosts never reach the page."""
        fail = ("We could not fetch that TikTok link. It may be "
                "private or removed - check the link and try again.")
        url = (qs.get("url") or [""])[0].strip()
        if not url:
            return self._send({"success": False,
                               "error": "Please paste a TikTok link."})
        api = ("https://www.tikwm.com/api/?url="
               + urllib.parse.quote(url, safe="") + "&hd=1")
        data = None
        try:
            req = urllib.request.Request(api, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=25) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
        except Exception:
            data = None
        d = data.get("data") if isinstance(data, dict) else None
        if not isinstance(d, dict) or data.get("code") != 0:
            return self._send({"success": False, "error": fail})
        vid = "".join(c for c in str(d.get("id") or "video")
                      if c.isalnum())[:24] or "video"
        base = "tiktok-" + vid

        def relay(u, fname=None):
            if not u or not isinstance(u, str):
                return None
            try:
                host = urllib.parse.urlparse(u).hostname or ""
            except Exception:
                return None
            if not _host_ok(host):
                return None
            out = _media_url(u)
            if fname:
                out += "&dl=1&name=" + urllib.parse.quote(fname)
            return out

        downloads = []
        hd = relay(d.get("hdplay"), base + "-hd.mp4")
        if hd:
            downloads.append({"label": "Video HD", "kind": "video",
                              "url": hd})
        sd = relay(d.get("play"), base + ".mp4")
        if sd:
            downloads.append({"label": "Video SD", "kind": "video",
                              "url": sd})
        mp3 = relay(d.get("music"), base + ".mp3")
        if mp3:
            downloads.append({"label": "MP3 Audio", "kind": "audio",
                              "url": mp3})
        images = []
        for i, im in enumerate(d.get("images") or []):
            view = relay(im)
            save = relay(im, "%s-photo-%d.jpg" % (base, i + 1))
            if view and save:
                images.append({"label": "Photo %d" % (i + 1),
                               "view": view, "url": save})
        if not downloads and not images:
            return self._send({"success": False, "error": fail})
        author = d.get("author")
        if isinstance(author, dict):
            author = author.get("nickname") or (
                "@" + author["unique_id"]
                if author.get("unique_id") else "")
        return self._send({
            "success": True,
            "platform": "TikTok",
            "title": str(d.get("title") or "TikTok video").strip(),
            "author": str(author or ""),
            "cover": relay(d.get("cover")) or "",
            "duration": d.get("duration") or 0,
            "downloads": downloads,
            "images": images,
        })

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
