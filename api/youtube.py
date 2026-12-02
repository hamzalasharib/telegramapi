"""YouTube formats API — port of the user's snapyt.app worker.

GET /api/youtube?url=<youtube link>
  -> {success: true, formats: [{fmt, label, size, kind, download}]}
  -> {success: false, error: "..."} on failure

Runs the same three steps as the Cloudflare Worker the user supplied:
ask snapyt.app for a nonce, submit the video URL, then parse the format
options out of the preview page it returns. snapyt is a third-party site
and drops connections fairly often, so each run retries the whole chain
a few times and the preview page read tolerates a cut-off response.

Fallback (added 2026-12-02, user's order): when the snapyt chain fails,
ask ytultra's API instead. Its 1080p+ links are locked and its 720p/480p
streams are video-only (silent), so the fallback only offers what plays
properly as a single file: the muxed 360p MP4 (itag 18/22, when the
video has one) plus the M4A audio track. "?src=ytultra" forces the
fallback for testing; it stays behind the same origin lock.
"""
import base64
import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

CHUNK = 65536

AJAX_URL = "https://www.snapyt.app/wp-admin/admin-ajax.php"
SITE = "https://www.snapyt.app/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
HDR = {
    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": SITE,
    "User-Agent": UA,
}


def _post(data, timeout=15):
    req = urllib.request.Request(
        AJAX_URL, data=urllib.parse.urlencode(data).encode(), headers=HDR
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def _get_text(url, timeout=22):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "ignore")
    except http.client.IncompleteRead as e:
        # snapyt sometimes closes the preview page stream early; the
        # format options sit near the top, so the partial page is enough.
        return e.partial.decode("utf-8", "ignore")


def _attr(tag, name):
    m = re.search(r'data-' + name + r'="([^"]*)"', tag)
    return m.group(1) if m else ""


def _parse_formats(html):
    formats = []
    for tag in re.findall(r"<option\b[^>]*>", html):
        v = re.search(r'value="(\d+)"', tag)
        if not v:
            continue
        force = _attr(tag, "force")
        formats.append(
            {
                "fmt": int(v.group(1)),
                "label": _attr(tag, "label").replace("\xa0", " ").strip()
                or ("Format " + v.group(1)),
                "size": _attr(tag, "size"),
                "kind": _attr(tag, "kind") or "video+audio",
                "download": (
                    force.replace("&#038;", "&").replace("&amp;", "&") or None
                ),
            }
        )
    seen = set()
    out = []
    for f in formats:
        if f["fmt"] in seen:
            continue
        seen.add(f["fmt"])
        out.append(f)
    return out


def _video_id(video_url):
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{6,})",
                  video_url or "")
    return m.group(1) if m else "video"


def _dl_url(force_url, fname):
    b = base64.urlsafe_b64encode(force_url.encode()).decode().rstrip("=")
    return ("/api/youtube?mode=dl&u=" + b + "&name="
            + urllib.parse.quote(fname))


def _relay_name(video_url, fmt):
    label = fmt.get("label") or "video"
    up = label.upper()
    ext = ("webm" if "WEBM" in up else "mp3" if "MP3" in up
           else "m4a" if "M4A" in up else "mp4")
    slug = re.sub(r"[^A-Za-z0-9]+", "-", label).strip("-") or "video"
    return "%s-%s.%s" % (_video_id(video_url), slug, ext)


def _rewrite_downloads(video_url, formats):
    for f in formats:
        if f.get("download"):
            f["download"] = _dl_url(f["download"],
                                    _relay_name(video_url, f))
    return formats


def fetch_formats(video_url):
    last = None
    for _ in range(3):
        try:
            j = _post({"action": "vd_fresh_nonce"}, timeout=12)
            nonce = j["data"]["nonce"]
            j2 = _post(
                {
                    "action": "process_video_url",
                    "video_url": video_url,
                    "security": nonce,
                },
                timeout=18,
            )
            if not j2.get("success") or not (j2.get("data") or {}).get("redirect"):
                raise RuntimeError("Submit failed: " + json.dumps(j2)[:200])
            html = _get_text(j2["data"]["redirect"])
            formats = _parse_formats(html)
            if not formats:
                raise RuntimeError("No formats found on the preview page")
            return formats
        except Exception as e:  # connection drops are routine on snapyt
            last = e
            time.sleep(1.2)
    raise RuntimeError(str(last) if last else "snapyt did not respond")


YTULTRA_URL = "https://api.ytultra.com/ikool/youtube/download"
YTULTRA_HDR = {
    "Content-Type": "application/json",
    "Accept": "*/*",
    "Origin": "https://www.ytultra.com",
    "Referer": "https://www.ytultra.com/",
    "User-Agent": "Mozilla/5.0 (Linux; Android 15; CPH2577 Build/AP3A.240617.008) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.8154.33 Mobile Safari/537.36",
    "lang": "en",
    "x-app-id": "2",
    "nonce": "2f832e44806d96effe8c913ee425f3b2",
    "sign": "ea67662ebbf526662a67d3d7f8ea0e793c05d99bd7b50947ca5e200dd8edee1a",
}


def _itag_of(u):
    m = re.search(r"[?&]itag=(\d+)", u or "")
    return int(m.group(1)) if m else 0


def fetch_formats_ytultra(video_url):
    """Backup source. Only single-file formats that play with sound:
    muxed MP4 (itag 18/22) and the M4A audio track (itag 140). Locked
    entries (no URL) and silent video-only streams are dropped."""
    last = None
    for _ in range(4):
        try:
            hdr = dict(YTULTRA_HDR)
            hdr["timestamp"] = str(int(time.time() * 1000))
            hdr["Connection"] = "close"
            req = urllib.request.Request(
                YTULTRA_URL,
                data=json.dumps({"url": video_url}).encode(),
                headers=hdr,
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as r:
                    raw = r.read()
            except http.client.IncompleteRead as e:
                # ytultra closes the stream without a clean finish;
                # the JSON body is complete in the partial read.
                raw = e.partial
            j = json.loads(raw.decode("utf-8", "ignore"))
            if str(j.get("code")) != "0000":
                raise RuntimeError("ytultra code " + str(j.get("code")))
            medias = (j.get("data") or {}).get("medias") or []
            videos, audios, seen = [], [], set()
            for m in medias:
                u = m.get("url")
                if not u:
                    continue  # locked quality, no link at all
                itag = _itag_of(u)
                if itag in seen:
                    continue
                if itag in (18, 22):
                    seen.add(itag)
                    videos.append({
                        "fmt": itag,
                        "label": (m.get("quality") or "360p") + " MP4",
                        "size": m.get("sizeStr") or "",
                        "kind": "video+audio",
                        "download": u,
                    })
                elif itag == 140:
                    seen.add(itag)
                    audios.append({
                        "fmt": itag,
                        "label": "Audio M4A",
                        "size": m.get("sizeStr") or "",
                        "kind": "audio",
                        "download": u,
                    })
            out = videos + audios
            if not out:
                raise RuntimeError("ytultra returned no playable formats")
            return out
        except Exception as e:
            last = e
            time.sleep(1.5)
    raise RuntimeError(str(last) if last else "ytultra did not respond")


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
    def _send(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send({}, 204)

    def _mode_dl(self, qs):
        """Relay one snapyt force-download URL back as a same-page file
        download. The URL is a short-lived signed capability link, and
        download taps may carry no Referer (download managers,
        webviews), so this mode is exempt from the origin lock — the
        formats endpoint below stays locked."""
        u64 = (qs.get("u", [""])[0] or "").strip()
        try:
            pad = "=" * (-len(u64) % 4)
            u = base64.urlsafe_b64decode((u64 + pad).encode()).decode()
        except Exception:
            return self._send({"success": False, "error": "Bad request"}, 400)
        p = urlparse(u)
        is_snapyt = (p.scheme == "https" and p.hostname == "www.snapyt.app"
                     and p.path == "/wp-admin/admin-ajax.php"
                     and "action=snapyt_force_download" in p.query)
        is_gvideo = (p.scheme == "https"
                     and (p.hostname or "").endswith(".googlevideo.com")
                     and p.path == "/videoplayback")
        if not (is_snapyt or is_gvideo):
            return self._send({"success": False, "error": "Bad request"}, 400)
        raw = (qs.get("name", [""])[0] or "").strip()
        fname = "".join(c for c in raw if c.isalnum() or c in "._-")[:90] \
            or "youtube-video.mp4"
        headers = {"User-Agent": UA, "Referer": SITE, "Accept": "*/*"}
        rng = self.headers.get("Range")
        if rng:
            headers["Range"] = rng
        try:
            resp = urllib.request.urlopen(
                urllib.request.Request(u, headers=headers), timeout=30)
        except urllib.error.HTTPError as e:
            return self._send(
                {"success": False, "error": "Download unavailable"}, e.code)
        except Exception:
            return self._send(
                {"success": False, "error": "Download unavailable"}, 502)
        with resp:
            self.send_response(resp.status)
            for name in ("Content-Type", "Content-Length", "Content-Range",
                         "Accept-Ranges"):
                v = resp.headers.get(name)
                if v:
                    self.send_header(name, v)
            self.send_header("Content-Disposition",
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

    def do_GET(self):
        qs = parse_qs(urlparse(self.path).query)
        if (qs.get("mode", [""])[0] or "").strip().lower() == "dl":
            return self._mode_dl(qs)
        if _hz_blocked(self): return
        video_url = (qs.get("url", [""])[0] or "").strip()
        if not video_url:
            return self._send(
                {"success": False, "error": "Missing ?url="}, 400
            )
        if "youtu" not in video_url:
            return self._send(
                {"success": False, "error": "Please paste a YouTube link."}, 400
            )
        try:
            if (qs.get("src", [""])[0] or "").strip().lower() == "ytultra":
                formats = fetch_formats_ytultra(video_url)
            else:
                try:
                    formats = fetch_formats(video_url)
                except Exception:
                    formats = fetch_formats_ytultra(video_url)
            formats = _rewrite_downloads(video_url, formats)
            self._send({"success": True, "formats": formats})
        except Exception as e:
            self._send(
                {
                    "success": False,
                    "error": "Could not fetch formats. The source site is busy — please try again.",
                    "detail": str(e)[:200],
                },
                502,
            )
