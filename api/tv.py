"""TV channels API — public iptv-org Pakistan playlist as JSON.

GET /api/tv returns {success, count, channels: [{name, logo, group, url}]}
Source: the public iptv-org country list for Pakistan (the same public
source the legal Hamza TV app uses). Parsed server-side and cached by
the CDN header, so the app and site share one channel list.

GET /api/tv?src=alltv returns the AllTv page's playlist as raw m3u text
(AllTv.html used to fetch it through a public CORS proxy; since
2026-11-29 it comes from here so the browser only talks to this API).
"""
import json, urllib.request, urllib.parse
from http.server import BaseHTTPRequestHandler

PLAYLIST = "https://iptv-org.github.io/iptv/countries/pk.m3u"
ALLTV_PLAYLIST = "https://allinonereborn.online/playlist/infinity.m3u"

def parse_m3u(text):
    channels, meta = [], None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#EXTINF"):
            meta = {"logo": "", "group": "", "name": ""}
            if 'tvg-logo="' in line:
                meta["logo"] = line.split('tvg-logo="', 1)[1].split('"', 1)[0]
            if 'group-title="' in line:
                meta["group"] = line.split('group-title="', 1)[1].split('"', 1)[0]
            meta["name"] = line.rsplit(",", 1)[-1].strip()
        elif line and not line.startswith("#") and meta is not None:
            meta["url"] = line
            channels.append(meta)
            meta = None
    return channels

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if (qs.get("src") or [""])[0].strip().lower() == "alltv":
            return self._alltv()
        req = urllib.request.Request(PLAYLIST, headers={"User-Agent": "HamzaEditz/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                text = r.read().decode("utf-8", "ignore")
            channels = parse_m3u(text)
            return self._send({"success": True, "source": "iptv-org (public)", "count": len(channels), "channels": channels})
        except Exception as e:
            return self._send({"success": False, "message": "Upstream error: %s" % e}, 502)

    def _alltv(self):
        req = urllib.request.Request(
            ALLTV_PLAYLIST,
            headers={"User-Agent": "Mozilla/5.0 (HamzaEditz)"})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                body = r.read()
        except Exception:
            return self._send({"success": False,
                               "message": "Service unavailable"}, 502)
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "public, max-age=3600")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "public, max-age=21600")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass
