"""Tools catalog API + generic tool proxies for hamzaeditz.tech.

GET /api/tools (no action) returns every tool as clean JSON (name, short
description, page URL, icon, colours, whether it has its own API). A
future HamzaEditz app builds its home screen straight from this list;
the website and the app stay in sync because both read the same source
of truth.

Proxy actions (added 2026-11-29, "har tool main meri api" job): pages
that used to call third-party APIs straight from the browser now call
these actions instead, so upstream hosts/endpoints exist only here.
  GET  /api/tools?action=vehicle&rc=<plate>        -> vehicle details
  GET  /api/tools?action=vpnpayload                -> VPN payload (text)
  POST /api/tools?action=numinfo {number}          -> India number lookup
  POST /api/tools?action=ig {url}                  -> Instagram extractor
  POST /api/tools?action=earnrun {mobile,password} -> earn-site chain
  POST /api/tools?action=aichat {model,messages}   -> AI chat (own models)
  GET  /api/tools?mode=media&u=<base64url>         -> media relay
  GET  /api/tools?mode=tgdl&url=<t.me link>&i=<n> -> Telegram media relay:
       resolves one resource of a public post at click time and
       streams it (the upstream download token is IP-bound and
       short-lived, so the whole flow runs server-side at click).
  GET  /api/tools?mode=spotdl&url=<spotify track> -> Spotify MP3 relay:
       resolves the track at click time and streams the MP3.
  GET  /api/tools?mode=dl&url=<any public link>    -> unified downloader:
       one normalized result for every network, sources tried in
       fallback order (platform primary -> hub downloader -> generic
       page fetcher) until one returns media.
Error bodies are neutral: no upstream host or endpoint is ever named.
"""
import base64, hmac, os, http.client, http.cookiejar, json, re, time, urllib.request, urllib.parse, urllib.error, uuid
from http.server import BaseHTTPRequestHandler

BASE = "https://hamzaeditz.tech/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
CHUNK = 65536

# ---------- Dhunn remote API config (mode=appconfig) ----------
# Hamza: nayi API add karni ho to bas neeche "apis" mein aik
# line add karke push kar do — Dhunn next launch par khud utha
# legi, app update nahi chahiye. Sirf public https URLs yahan
# rakho, koi secret/key kabhi nahi (app URLs validate karti hai).
APP_CONFIG = {
    "version": 1,
    "apis": {
        "site": ["https://hamzaeditz.tech"],
        "saavn": ["https://hamzaeditz.tech/api/tools?mode=saavn"],
        "spotify": ["https://hamzaeditz.tech/api/spot"],
        "youtube": ["https://hamzaeditz.tech/api/youtube"],
        "ytsearch": ["https://hamzaeditz.tech/api/tools?mode=ytsearch"],
        "downloader": ["https://hamzaeditz.tech/api/tools?mode=dl"],
        "lyrics_lrcred": ["https://lrc.red"],
        "lyrics_paxsenix": ["https://lyrics.paxsenix.org"],
        "lyrics_lrclib": ["https://lrclib.net"],
        "lyrics_netease": ["https://music.163.com"],
        "lyrics_ovh": ["https://api.lyrics.ovh"],
        "update": ["https://raw.githubusercontent.com/hamzalasharib/telegramapi/main/update.json"],
    },
}

TOOLS = [
    {"id": "dhunn", "name": "Dhunn Music Player", "desc": "Music player with synced lyrics, art designs and themes.",
     "page": "dhunn.html", "icon": "music", "colors": ["#f59e0b", "#8b5cf6"], "new": True, "api": None},
    {"id": "rdp-latest", "name": "New RDP — Latest Method", "desc": "Latest free RDP method — video guide and ready-made code.",
     "page": "rdp-latest.html", "icon": "monitor", "colors": ["#8b5cf6", "#ec4899"], "new": True, "api": None},
    {"id": "domicile", "name": "Domicile Verify", "desc": "Check a Punjab domicile record by CNIC.",
     "page": "domicile.html", "icon": "shield", "colors": ["#22c55e", "#84cc16"], "new": True, "api": "/api/verify"},
    {"id": "jazz-claimer", "name": "Jazz Shake N Win Claimer", "desc": "Claim daily Jazz Shake N Win rewards with OTP login.",
     "page": "jazz-claimer.html", "icon": "zap", "colors": ["#ef4444", "#f97316"], "new": True, "api": "/api/jazz"},
    {"id": "image", "name": "AI Image Generator", "desc": "Generate AI images from a text prompt.",
     "page": "image.html", "icon": "image", "colors": ["#f43f5e", "#f59e0b"], "new": False, "api": "/api/image"},
    {"id": "aichat", "name": "AI Chat", "desc": "Chat with AI — pick a model and ask anything.",
     "page": "aichat.html", "icon": "message-circle", "colors": ["#6D28D9", "#7C3AED"], "new": True, "api": "/api/tools"},
    {"id": "downloader", "name": "Universal Download", "desc": "Download videos, photos and MP3 from TikTok, YouTube, Instagram, Facebook, Telegram, Spotify and more — one tool for every site.",
     "page": "downloader.html", "icon": "download", "colors": ["#0ea5e9", "#6D28D9"], "new": True, "api": "/api/tools"},
    {"id": "stylename", "name": "Stylish Name Generator", "desc": "800+ stylish fonts and decorated names — tap to copy.",
     "page": "stylename.html", "icon": "type", "colors": ["#f59e0b", "#ef4444"], "new": True, "api": "/api/tools"},
    {"id": "tempmail", "name": "Temp Mail", "desc": "Get a free temporary email address and read OTPs and messages.",
     "page": "tempmail.html", "icon": "mail", "colors": ["#06b6d4", "#0ea5e9"], "new": True, "api": "/api/tools"},
    {"id": "tts", "name": "Text to Speech", "desc": "Turn text into natural voice audio — 389 voices, many languages.",
     "page": "tts.html", "icon": "volume-2", "colors": ["#22c55e", "#6D28D9"], "new": True, "api": "/api/tools"},
    {"id": "tv", "name": "Jazz TV", "desc": "Watch live TV channels.",
     "page": "TvChannels.html", "icon": "tv", "colors": ["#10b981", "#84cc16"], "new": False, "api": "/api/tv"},
    {"id": "hadith", "name": "Hadith Collection", "desc": "Search Hadith by book and chapter.",
     "page": "hadith.html", "icon": "book", "colors": ["#eab308", "#f97316"], "new": False, "api": "/api/hadith"},
    {"id": "rdp", "name": "Free Windows RDP", "desc": "Step-by-step guide for a free Windows RDP.",
     "page": "RdpMethod.html", "icon": "monitor", "colors": ["#8b5cf6", "#ec4899"], "new": False, "api": None},
    {"id": "about", "name": "About the Creator", "desc": "About Hamza Shafiq.",
     "page": "about.html", "icon": "user", "colors": ["#0ea5e9", "#6366f1"], "new": False, "api": None},
]

# ---------------------------------------------------------------- proxies
VEHICLE_API = "https://vehicle-eight-vert.vercel.app/api?rc="
NUMINFO_API = "https://jsr-number-info.onrender.com/lookup"
IG_TOOL = "https://snapdownloader.com/tools/instagram-reels-downloader/download?url="
VPN_PAYLOAD = ("https://gist.githubusercontent.com/juanitoprosniff/"
               "c1e684fdbd79b6bd4345c7eeea126d5c/raw")
AI_BASE = "http://108.181.196.208:11434"
RAMZAN_API = "https://api.ramzan-ahsan.workers.dev/api"
MAIL_API = "https://mail123.fr/api/v1/mailbox"
CATCH_API = "https://api.catchmail.io/api/v1"
GRAB_API = "https://grabmail.io/api/v1"
GRAB_DOMAINS = ("grabmail.io", "mixozia.com", "linqmail.com")
TTS_API = "https://tts-api-tts.faizanahmadkhichi.dev/"
AI_MODELS = ("llama3.2:latest", "llava:7b", "llava:latest")
EARN_BASE = "https://bestvideo.shop"
EARN_TOKEN = "iQwIg9vxlAqBXd2XHQeMyMdxhgulZiZaHACpwHlm"
MEDIA_HOST_SUFFIXES = ("cdninstagram.com", "fbcdn.net", "snapdownloader.com",
                       "instagram.com", "twimg.com", "pinimg.com",
                       "tiktokcdn.com", "tiktokcdn-us.com",
                       "tiktokcdn-in.com", "tikwm.com", "ytimg.com",
                       "dlsrv.online", "spotifycdn.com", "scdn.co", "googlevideo.com",
                       "www.youtube.com", "akamaihd.net", "cloudfront.net", "saavncdn.com")


def _fetch(url, headers=None, timeout=30, data=None, method=None):
    req = urllib.request.Request(url, data=data, method=method,
                                 headers=headers or {"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=timeout)


def _media_url(u):
    b = base64.urlsafe_b64encode(u.encode()).decode().rstrip("=")
    return "/api/tools?mode=media&u=" + b


def _media_host_ok(host):
    host = (host or "").lower()
    return any(host == s or host.endswith("." + s)
               for s in MEDIA_HOST_SUFFIXES)


# API keys for the Universal Downloader (mode=dl). A request that
# carries &key=<one of these> bypasses the origin lock below, so the
# key holder can call mode=dl from any site/app/script. The key also
# unlocks the relay URLs a dl response points at (mode=media, and
# mode=hub for /files/ paths only) - nothing else. Revoke or rotate
# a key by editing this set and pushing.
DL_API_KEYS = {"hamzaeditz"}


def _dl_key_ok(qs):
    """True when the request's key parameter matches a DL_API_KEYS entry."""
    given = (qs.get("key") or [""])[0].strip()
    if not given:
        return False
    return any(hmac.compare_digest(given, k) for k in DL_API_KEYS)


def _dl_stamp_key(res, key):
    """Append the dl key to this site's own relay URLs inside a
    mode=dl response, so the downloads/photos/cover the JSON points
    at also pass the origin lock for the key holder. Absolute and
    other URLs are left untouched."""
    suffix = "&key=" + urllib.parse.quote(key, safe="")

    def fix(u):
        if isinstance(u, str) and u.startswith("/api/tools?"):
            return u + suffix
        return u

    for d in res.get("downloads") or []:
        if isinstance(d, dict) and "url" in d:
            d["url"] = fix(d["url"])
    for p in res.get("photos") or []:
        if isinstance(p, dict):
            for f in ("view", "url"):
                if f in p:
                    p[f] = fix(p[f])
    for d in res.get("subtitles") or []:
        if isinstance(d, dict) and "url" in d:
            d["url"] = fix(d["url"])
    if res.get("cover"):
        res["cover"] = fix(res["cover"])
    return res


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


_HZ_RL = {}

def _hz_rate(h):
    """Best-effort per-IP rate limit: 600 requests/minute per IP.
    Stops aggressive scraping; normal visitors never reach it."""
    import time
    ip = (h.headers.get("x-forwarded-for") or "local").split(",")[0].strip()
    now = time.time()
    hits = [t for t in _HZ_RL.get(ip, []) if now - t < 60]
    if len(hits) >= 600:
        body = b'{"success":false,"error":"Too many requests"}'
        try:
            h.send_response(429)
            h.send_header("Content-Type", "application/json")
            h.send_header("Content-Length", str(len(body)))
            h.end_headers()
            h.wfile.write(body)
        except Exception:
            pass
        return True
    hits.append(now)
    _HZ_RL[ip] = hits
    return False


# ---- API Hub (mode=knight): whitelisted routes on the upstream API
# service, key added server-side so visitors only talk to this domain.
KNIGHT_UP = "https://knightbotapi.stream"
KNIGHT_KEY = "knight"

# Telegram downloader service (from the user's API capture, 2026-12-08).
# parse-v2 accepts any device id, but the anonymous download
# authorization only accepts a device id the service already knows -
# the one from the capture. If it ever stops working, mode=dl simply
# falls back to the generic fetcher for Telegram links.
TG_DID = "ddd50e36-3800-4e79-a111-099964d1113f"
TG_UA = ("Mozilla/5.0 (Linux; Android 15; CPH2577 Build/AP3A.240617.008) "
         "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/160.0.8195.6 "
         "Mobile Safari/537.36")
TG_API = "https://tg-download-api.telegramdownloadmedia.com"
TG_NODES = (
    "https://us-e-dl1.telegramdownloadmedia.com",
    "https://us-e-dl2.telegramdownloadmedia.com",
    TG_API,
)
SPOT_API = "https://spotsaver.net/api/"
KNIGHT_ALLOWED = {
    "/api/ai/chat",
    "/api/ai/gemini",
    "/api/ai/gpt",
    "/api/ai/image",
    "/api/ai/mistral",
    "/api/anime/awoo",
    "/api/anime/char-quotes",
    "/api/anime/husbando",
    "/api/anime/kitsune",
    "/api/anime/konachan",
    "/api/anime/maid",
    "/api/anime/megumin",
    "/api/anime/neko",
    "/api/anime/quotes",
    "/api/anime/random",
    "/api/anime/show-quotes",
    "/api/anime/waifu",
    "/api/card/goodbye",
    "/api/card/jail",
    "/api/card/quote",
    "/api/card/rank",
    "/api/card/wanted",
    "/api/card/welcome",
    "/api/download",
    "/api/download/facebook",
    "/api/download/instagram",
    "/api/download/instagramdl",
    "/api/download/pinterest",
    "/api/download/tiktok",
    "/api/download/tiktokdl",
    "/api/download/twitter",
    "/api/download/ytaudio",
    "/api/download/ytmp4",
    "/api/download/ytsearch",
    "/api/fake/tweet",
    "/api/fake/ytcomment",
    "/api/fun/compliment",
    "/api/fun/flirt",
    "/api/fun/insult",
    "/api/fun/joke",
    "/api/fun/meme",
    "/api/fun/roast",
    "/api/game/dare",
    "/api/game/riddle",
    "/api/game/trivia",
    "/api/game/truth",
    "/api/gif",
    "/api/gif/angry",
    "/api/gif/bite",
    "/api/gif/blush",
    "/api/gif/bonk",
    "/api/gif/bored",
    "/api/gif/confused",
    "/api/gif/cry",
    "/api/gif/cuddle",
    "/api/gif/dance",
    "/api/gif/facepalm",
    "/api/gif/feed",
    "/api/gif/handhold",
    "/api/gif/happy",
    "/api/gif/highfive",
    "/api/gif/hug",
    "/api/gif/kiss",
    "/api/gif/laugh",
    "/api/gif/pat",
    "/api/gif/poke",
    "/api/gif/punch",
    "/api/gif/shrug",
    "/api/gif/slap",
    "/api/gif/sleep",
    "/api/gif/smile",
    "/api/gif/smug",
    "/api/gif/tickle",
    "/api/gif/wave",
    "/api/gif/wink",
    "/api/gif/yeet",
    "/api/img/ascii",
    "/api/img/blur",
    "/api/img/circle",
    "/api/img/colors",
    "/api/img/grayscale",
    "/api/img/meme",
    "/api/img/pixelate",
    "/api/img/removebg",
    "/api/img/upscale",
    "/api/lyrics",
    "/api/qr",
    "/api/religion/bible",
    "/api/religion/quran",
    "/api/spotify",
    "/api/ssweb",
    "/api/stalk/github",
    "/api/stalk/instagram",
    "/api/stalk/tiktok",
    "/api/tools/calc",
    "/api/tools/country",
    "/api/tools/currency",
    "/api/tools/define",
    "/api/tools/npm",
    "/api/tools/nsfw",
    "/api/tools/nsfw/status",
    "/api/tools/shorturl",
    "/api/tools/time",
    "/api/tools/translate",
    "/api/tools/upload",
    "/api/tools/weather",
    "/api/tools/wiki",
    "/api/tts",
    "/api/yt/card",
    "/api/ytmp3",
    "/api/ytmp4"
}


class handler(BaseHTTPRequestHandler):
    # ---------- helpers ----------
    def _send(self, code, obj):
        body = obj if isinstance(obj, (bytes, str)) else json.dumps(obj)
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, code, text, ctype="text/plain; charset=utf-8"):
        body = text.encode() if isinstance(text, str) else text
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _relay(self, url, dl_name=None):
        # probe=1 (downloader page checks before starting a real
        # download): answer JSON ok/error only, never media bytes,
        # so a dead relay can never be saved as a tools.json file.
        probe = getattr(self, "_probe", False)
        headers = {"User-Agent": UA, "Accept": "*/*"}
        rng = self.headers.get("Range")
        if probe:
            headers["Range"] = "bytes=0-0"
        elif rng:
            headers["Range"] = rng
        try:
            resp = _fetch(url, headers, timeout=30)
        except urllib.error.HTTPError as e:
            if probe:
                return self._send(502, {"success": False,
                    "error": "This download is unavailable right now. "
                             "Try another quality or link."})
            return self._send(e.code, {"error": "Media unavailable"})
        except Exception:
            if probe:
                return self._send(502, {"success": False,
                    "error": "This download is unavailable right now. "
                             "Try another quality or link."})
            return self._send(502, {"error": "Media unavailable"})
        with resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            is_sub = bool(dl_name) and dl_name.lower().endswith(
                (".srt", ".vtt"))
            # An upstream JSON/HTML error body is not media: never
            # stream it as a download (that was the tools.json bug).
            if dl_name and not is_sub and (
                    "application/json" in ctype or "text/html" in ctype):
                if probe:
                    return self._send(502, {"success": False,
                        "error": "This download is unavailable right "
                                 "now. Try another quality or link."})
                return self._send(502, {"error": "Media unavailable"})
            if probe:
                try:
                    first = resp.read(1)
                except Exception:
                    first = b""
                if resp.status in (200, 206) and first:
                    return self._send(200, {"success": True})
                return self._send(502, {"success": False,
                    "error": "This download is unavailable right now. "
                             "Try another quality or link."})
            self.send_response(resp.status)
            for name in ("Content-Type", "Content-Length", "Content-Range",
                         "Accept-Ranges", "ETag", "Last-Modified"):
                v = resp.headers.get(name)
                if v:
                    self.send_header(name, v)
            if dl_name:
                self.send_header("Content-Disposition",
                                 'attachment; filename="' + dl_name + '"')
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

    def _read_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        raw = self.rfile.read(min(n, 65536)) if n > 0 else b""
        if not raw:
            return {}
        try:
            obj = json.loads(raw.decode("utf-8", "ignore"))
        except Exception:
            return None
        return obj if isinstance(obj, dict) else None

    # ---------- GET ----------
    def do_GET(self):
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        mode = (qs.get("mode") or [""])[0].strip().lower()
        action = (qs.get("action") or [""])[0].strip().lower()
        self._probe = (qs.get("probe") or [""])[0] == "1"
        # Download relays (dlfile, media&dl=1, nsdl, mp3dl, tgdl,
        # spotdl, hub /files/): taps on them may carry no Referer
        # (rel=noopener strips it, Android download managers and
        # webviews drop it too), so they skip the origin lock — the
        # per-IP rate limit still applies. Without this the browser
        # saved the 403 JSON as "tools.json" instead of the video.
        # All other actions and modes stay locked.
        _dl_relay = (
            mode in ("nsdl", "mp3dl", "tgdl", "spotdl")
            or (mode == "media" and (qs.get("dl") or [""])[0] == "1")
            or (mode in ("knight", "hub")
                and (qs.get("path") or [""])[0].startswith("/files/")))
        if action == "dlfile" or _dl_relay:
            if _hz_rate(self): return
        elif _dl_key_ok(qs) and (mode in ("dl", "media", "nsdl", "mp3dl", "ytsearch") or
                (mode == "hub" and (qs.get("path") or [""])[0]
                    .startswith("/files/"))):
            # Key holders may call the downloader - and the relay
            # URLs its response points at - from anywhere; the per-IP
            # rate limit still applies to them.
            if _hz_rate(self): return
        elif _hz_blocked(self) or _hz_rate(self): return
        try:
            if mode == "media":
                return self._mode_media(qs)
            if mode == "dl":
                return self._mode_dl(qs)
            if mode == "nsdl":
                return self._mode_nsdl(qs)
            if mode == "mp3dl":
                return self._mode_mp3dl(qs)
            if mode == "ytsearch":
                return self._mode_ytsearch(qs)
            if mode == "tgdl":
                return self._mode_tgdl(qs)
            if mode == "spotdl":
                return self._mode_spotdl(qs)
            if mode == "appconfig":
                return self._send(200, APP_CONFIG)
            if mode == "saavn":
                return self._mode_saavn(qs)
            if mode == "tts":
                return self._mode_tts(qs)
            if mode in ("knight", "hub"):
                return self._mode_knight(qs)
            if action == "vehicle":
                return self._action_vehicle(qs)
            if action == "vpnpayload":
                return self._action_vpnpayload()
            if action == "alldl":
                return self._action_alldl(qs)
            if action == "dlfile":
                return self._action_dlfile(qs)
            if action == "style":
                return self._action_style(qs)
            if action == "tempmail_new":
                return self._action_tempmail_new(qs)
            if action == "tempmail_inbox":
                return self._action_tempmail_inbox(qs)
            if action == "tempmail_msg":
                return self._action_tempmail_msg(qs)
            if action == "ttsvoices":
                return self._action_ttsvoices()
            if action:
                return self._send(400, {"error": "Unknown action"})
            return self._catalog()
        except Exception:
            return self._send(502, {"error": "Service unavailable"})

    # ---------- Saavn (mode=saavn): own music API for Dhunn ----------
    # Upstream instances stay server-side; responses are reshaped to
    # HamzaEditz's own fields and stream/art URLs point back here.
    _SAAVN_UPS = ("https://jiosaavn-api.oksurya-in.workers.dev",
                  "https://saavn.sumit.co",
                  "https://saavn.dev")
    # Hamza's own jiosaavn-api deployment (ODSkyler shape,
    # v2.53.29): PRIMARY Saavn source behind this API so the
    # upstream stays hidden from Dhunn. Swap the domain here
    # (or set SAAVN_API_BASE in Vercel env) when his deploy is
    # confirmed; until then the same-shape public instance
    # below answers, then the saavn.dev-shape instances above.
    _SAAVN_OWN_BASE = os.environ.get(
        "SAAVN_API_BASE", "https://hamza-saavn-api.vercel.app").rstrip("/")
    _SAAVN_OD_BASES = (_SAAVN_OWN_BASE, "https://1280-nine.vercel.app")

    def _saavn_get(self, path):
        for base in self._SAAVN_UPS:
            try:
                with _fetch(base + path, {"User-Agent": UA,
                            "Accept": "application/json"}, timeout=20) as r:
                    if r.status != 200:
                        continue
                    j = json.loads(r.read().decode("utf-8", "ignore"))
                if isinstance(j, dict) and j.get("success") and j.get("data") is not None:
                    return j["data"]
            except Exception:
                continue
        return None

    @staticmethod
    def _saavn_img(images):
        if isinstance(images, list) and images:
            u = (images[-1] or {}).get("url") or ""
            if u:
                return _media_url(u)
        return ""

    def _saavn_song(self, s):
        if not isinstance(s, dict):
            return None
        arts = ((s.get("artists") or {}).get("primary") or [])
        artists = [{"id": str(a.get("id") or ""), "name": a.get("name") or "",
                    "image": self._saavn_img(a.get("image"))}
                   for a in arts if isinstance(a, dict) and a.get("name")]
        alb = s.get("album") or {}
        sid = str(s.get("id") or "")
        quals = [d.get("quality") for d in (s.get("downloadUrl") or [])
                 if isinstance(d, dict)]
        return {
            "id": sid, "title": s.get("name") or "",
            "artist": ", ".join(a["name"] for a in artists),
            "artists": artists,
            "album": {"id": str(alb.get("id") or ""), "name": alb.get("name") or ""},
            "image": self._saavn_img(s.get("image")),
            "duration": s.get("duration") or 0,
            "year": s.get("year") or "", "language": s.get("language") or "",
            "plays": s.get("playCount") or 0,
            "hasLyrics": bool(s.get("hasLyrics")),
            "quality": "320kbps" if "320kbps" in quals else (quals[-1] if quals else ""),
            "stream": "/api/tools?mode=saavn&op=stream&id=" + urllib.parse.quote(sid),
        }

    def _saavn_card(self, c, kind):
        if not isinstance(c, dict):
            return None
        return {"id": str(c.get("id") or ""), "kind": kind,
                "title": c.get("name") or c.get("title") or "",
                "subtitle": c.get("description") or c.get("subtitle") or
                            (c.get("artists") or {}).get("primary", [{}])[0].get("name", "")
                            if isinstance(c.get("artists"), dict) else
                            (c.get("description") or c.get("subtitle") or ""),
                "image": self._saavn_img(c.get("image")),
                "year": c.get("year") or "", "language": c.get("language") or "",
                "songCount": c.get("songCount") or 0}

    def _saavn_songs(self, items):
        return [x for x in (self._saavn_song(s) for s in (items or [])) if x and x["id"]]


    # ----- ODSkyler-shape adapter (own hosted API) -----
    def _od_get(self, path):
        for i, base in enumerate(self._SAAVN_OD_BASES):
            if not base:
                continue
            try:
                with _fetch(base + path, {"User-Agent": UA,
                            "Accept": "application/json"},
                            timeout=8 if i == 0 else 15) as r:
                    if r.status != 200:
                        continue
                    j = json.loads(r.read().decode("utf-8", "ignore"))
                if isinstance(j, (dict, list)) and j:
                    return j
            except Exception:
                continue
        return None

    @staticmethod
    def _od_img(url):
        u = str(url or "").replace("150x150", "500x500")
        return _media_url(u) if u.startswith("https://") else ""

    def _od_song(self, m):
        if not isinstance(m, dict):
            return None
        info = m.get("more_info") or {}
        sid = str(m.get("id") or "")
        token = str(m.get("token") or "")
        # Artist topSongs rows carry the token in id.
        if not token and info.get("album_id") and m.get("encrypted_media_url"):
            token, sid = sid, ""
        if not sid and not token:
            return None
        # Composite id carries the token so stream/download can
        # resolve through the own API; app treats it as opaque.
        cid = sid + "~" + token if sid and token else (token or sid)
        arts = ((info.get("artists") or m.get("artists") or {})
                .get("primary") or [])
        artists = [{"id": str(a.get("id") or ""), "name": a.get("name") or "",
                    "image": self._od_img(a.get("image"))}
                   for a in arts if isinstance(a, dict) and a.get("name")]
        subtitle = str(m.get("subtitle") or "")
        artist = ", ".join(a["name"] for a in artists)
        if not artist and " - " in subtitle:
            artist = subtitle.split(" - ")[0].strip()
        try:
            duration = int(float(info.get("duration") or m.get("duration") or 0))
        except Exception:
            duration = 0
        return {
            "id": cid, "title": m.get("title") or m.get("name") or "",
            "artist": artist, "artists": artists,
            "album": {"id": str(info.get("album_token") or
                                info.get("album_id") or ""),
                      "name": info.get("album") or ""},
            "image": self._od_img(m.get("image")),
            "duration": duration,
            "year": m.get("year") or "", "language": m.get("language") or "",
            "plays": m.get("play_count") or 0, "hasLyrics": False,
            "quality": "320kbps",
            "stream": "/api/tools?mode=saavn&op=stream&id=" +
                      urllib.parse.quote(cid),
        }

    def _od_songs(self, items):
        return [x for x in (self._od_song(m) for m in (items or []))
                if x and x["id"]]

    def _od_card(self, m, kind):
        if not isinstance(m, dict):
            return None
        info = m.get("more_info") or {}
        cid = str(m.get("token") or m.get("id") or "")
        if not cid:
            return None
        return {"id": cid, "kind": kind,
                "title": m.get("title") or m.get("name") or "",
                "subtitle": m.get("subtitle") or "",
                "image": self._od_img(m.get("image")),
                "year": m.get("year") or "",
                "language": m.get("language") or info.get("language") or "",
                "songCount": info.get("song_count") or
                             m.get("song_count") or 0}

    @staticmethod
    def _des_decrypt_b64(data_b64, key=b"38346591"):
        # Pure-python DES-ECB decrypt (FIPS 46-3 tables) for
        # encrypted_media_url; no third-party crypto on Vercel.
        IP = [58,50,42,34,26,18,10,2,60,52,44,36,28,20,12,4,62,54,46,38,30,22,14,6,64,56,48,40,32,24,16,8,57,49,41,33,25,17,9,1,59,51,43,35,27,19,11,3,61,53,45,37,29,21,13,5,63,55,47,39,31,23,15,7]
        FP = [40,8,48,16,56,24,64,32,39,7,47,15,55,23,63,31,38,6,46,14,54,22,62,30,37,5,45,13,53,21,61,29,36,4,44,12,52,20,60,28,35,3,43,11,51,19,59,27,34,2,42,10,50,18,58,26,33,1,41,9,49,17,57,25]
        E = [32,1,2,3,4,5,4,5,6,7,8,9,8,9,10,11,12,13,12,13,14,15,16,17,16,17,18,19,20,21,20,21,22,23,24,25,24,25,26,27,28,29,28,29,30,31,32,1]
        P = [16,7,20,21,29,12,28,17,1,15,23,26,5,18,31,10,2,8,24,14,32,27,3,9,19,13,30,6,22,11,4,25]
        PC1 = [57,49,41,33,25,17,9,1,58,50,42,34,26,18,10,2,59,51,43,35,27,19,11,3,60,52,44,36,63,55,47,39,31,23,15,7,62,54,46,38,30,22,14,6,61,53,45,37,29,21,13,5,28,20,12,4]
        PC2 = [14,17,11,24,1,5,3,28,15,6,21,10,23,19,12,4,26,8,16,7,27,20,13,2,41,52,31,37,47,55,30,40,51,45,33,48,44,49,39,56,34,53,46,42,50,36,29,32]
        SH = [1,1,2,2,2,2,2,2,1,2,2,2,2,2,2,1]
        S = [
         [14,4,13,1,2,15,11,8,3,10,6,12,5,9,0,7,0,15,7,4,14,2,13,1,10,6,12,11,9,5,3,8,4,1,14,8,13,6,2,11,15,12,9,7,3,10,5,0,15,12,8,2,4,9,1,7,5,11,3,14,10,0,6,13],
         [15,1,8,14,6,11,3,4,9,7,2,13,12,0,5,10,3,13,4,7,15,2,8,14,12,0,1,10,6,9,11,5,0,14,7,11,10,4,13,1,5,8,12,6,9,3,2,15,13,8,10,1,3,15,4,2,11,6,7,12,0,5,14,9],
         [10,0,9,14,6,3,15,5,1,13,12,7,11,4,2,8,13,7,0,9,3,4,6,10,2,8,5,14,12,11,15,1,13,6,4,9,8,15,3,0,11,1,2,12,5,10,14,7,1,10,13,0,6,9,8,7,4,15,14,3,11,5,2,12],
         [7,13,14,3,0,6,9,10,1,2,8,5,11,12,4,15,13,8,11,5,6,15,0,3,4,7,2,12,1,10,14,9,10,6,9,0,12,11,7,13,15,1,3,14,5,2,8,4,3,15,0,6,10,1,13,8,9,4,5,11,12,7,2,14],
         [2,12,4,1,7,10,11,6,8,5,3,15,13,0,14,9,14,11,2,12,4,7,13,1,5,0,15,10,3,9,8,6,4,2,1,11,10,13,7,8,15,9,12,5,6,3,0,14,11,8,12,7,1,14,2,13,6,15,0,9,10,4,5,3],
         [12,1,10,15,9,2,6,8,0,13,3,4,14,7,5,11,10,15,4,2,7,12,9,5,6,1,13,14,0,11,3,8,9,14,15,5,2,8,12,3,7,0,4,10,1,13,11,6,4,3,2,12,9,5,15,10,11,14,1,7,6,0,8,13],
         [4,11,2,14,15,0,8,13,3,12,9,7,5,10,6,1,13,0,11,7,4,9,1,10,14,3,5,12,2,15,8,6,1,4,11,13,12,3,7,14,10,15,6,8,0,5,9,2,6,11,13,8,1,4,10,7,9,5,0,15,14,2,3,12],
         [13,2,8,4,6,15,11,1,10,9,3,14,5,0,12,7,1,15,13,8,10,3,7,4,12,5,6,11,0,14,9,2,7,11,4,1,9,12,14,2,0,6,10,13,15,3,5,8,2,1,14,7,4,10,8,13,15,12,9,0,3,5,6,11]]
        def perm(v, table, bits):
            out = 0
            for pos in table:
                out = (out << 1) | ((v >> (bits - pos)) & 1)
            return out
        k = int.from_bytes(key, "big")
        pc1 = perm(k, PC1, 64)
        c, d = (pc1 >> 28) & 0x0FFFFFFF, pc1 & 0x0FFFFFFF
        sub = []
        for sh in SH:
            c = ((c << sh) | (c >> (28 - sh))) & 0x0FFFFFFF
            d = ((d << sh) | (d >> (28 - sh))) & 0x0FFFFFFF
            sub.append(perm((c << 28) | d, PC2, 56))
        raw = base64.b64decode(data_b64)
        out = bytearray()
        for off in range(0, len(raw) - 7, 8):
            block = perm(int.from_bytes(raw[off:off+8], "big"), IP, 64)
            l, r = (block >> 32) & 0xFFFFFFFF, block & 0xFFFFFFFF
            for sk in reversed(sub):
                x = perm(r, E, 32) ^ sk
                f = 0
                for i in range(8):
                    chunk = (x >> (42 - i * 6)) & 0x3F
                    row = ((chunk & 0x20) >> 4) | (chunk & 1)
                    f = (f << 4) | S[i][row * 16 + ((chunk >> 1) & 0xF)]
                l, r = r, l ^ perm(f, P, 32)
            out += perm((r << 32) | l, FP, 64).to_bytes(8, "big")
        if out and 1 <= out[-1] <= 8:
            out = out[:-out[-1]]
        return out.decode("utf-8", "ignore").strip()

    def _od_stream(self, sid, quality):
        # sid: composite id~token (own-API rows) or bare token.
        token = sid.split("~", 1)[1] if "~" in sid else sid
        if not token:
            return None, ""
        data = self._od_get("/api/song?token=" + urllib.parse.quote(token))
        if not isinstance(data, dict):
            return None, ""
        info = data.get("more_info") or {}
        enc = info.get("encrypted_media_url") or data.get("encrypted_media_url") or ""
        if not enc:
            return None, ""
        try:
            url = self._des_decrypt_b64(enc)
        except Exception:
            return None, ""
        if not url.startswith("https://"):
            return None, ""
        q = quality.replace("kbps", "")
        if q in ("12", "48", "96", "160", "320"):
            url = re.sub(r"_(12|48|96|160|320)\.mp4", "_" + q + ".mp4", url)
        return url, data.get("title") or "song"

    def _mode_saavn(self, qs):
        op = (qs.get("op") or ["search"])[0].strip().lower()
        q = (qs.get("q") or [""])[0].strip()
        sid = (qs.get("id") or [""])[0].strip()
        page = (qs.get("page") or ["0"])[0].strip()
        limit = (qs.get("limit") or ["25"])[0].strip()
        enc = urllib.parse.quote
        if op in ("stream", "download"):
            if not sid:
                return self._send(400, {"success": False, "error": "Missing id"})
            want0 = (qs.get("quality") or ["320kbps"])[0].strip().lower()
            if "~" in sid:
                od_url, od_name = self._od_stream(sid, want0)
                if od_url:
                    nm = re.sub(r"[^\w\- ]+", "", od_name).strip()
                    return self._relay(od_url,
                                       (nm or "song") + ".mp3"
                                       if op == "download" else None)
            data = self._saavn_get("/api/songs/" + enc(sid.split("~")[0]))
            song = data[0] if isinstance(data, list) and data else data
            urls = (song or {}).get("downloadUrl") or []
            want = (qs.get("quality") or ["320kbps"])[0].strip().lower()
            order = ["12kbps", "48kbps", "96kbps", "160kbps", "320kbps"]
            avail = [d for d in urls if d.get("url")]
            pick = next((d for d in avail if d.get("quality") == want), None)
            if pick is None and avail:
                wi = order.index(want) if want in order else len(order) - 1
                lower = [d for d in avail
                         if d.get("quality") in order[:wi + 1]]
                pick = lower[-1] if lower else avail[0]
            if not pick or not pick.get("url"):
                od_url, od_name = self._od_stream(sid, want)
                if od_url:
                    nm = re.sub(r"[^\w\- ]+", "", od_name).strip()
                    return self._relay(od_url,
                                       (nm or "song") + ".mp3"
                                       if op == "download" else None)
                return self._send(502, {"success": False, "error": "Song unavailable"})
            name = re.sub(r"[^\w\- ]+", "", (song or {}).get("name") or "song").strip()
            return self._relay(pick["url"],
                               (name or "song") + ".mp3" if op == "download" else None)
        if op == "search":
            if not q:
                return self._send(400, {"success": False, "error": "Missing q"})
            typ = (qs.get("type") or ["songs"])[0].strip().lower()
            if typ in ("songs", "albums", "artists", "playlists"):
                try:
                    pg = max(1, int(page or 1))
                except Exception:
                    pg = 1
                od = self._od_get("/api/%s?q=%s&n=%s&p=%s"
                                  % (typ, enc(q), enc(limit), pg))
                if isinstance(od, dict) and od.get("results"):
                    if typ == "songs":
                        items = self._od_songs(od.get("results"))
                    else:
                        items = [x for x in (self._od_card(c, typ[:-1])
                                 for c in od.get("results") or [])
                                 if x and x["id"]]
                    if items:
                        return self._send(200, {"success": True, "data": {
                            "total": od.get("total") or len(items),
                            "results": items}})
            if typ == "all":
                # Own API first: four typed searches in parallel.
                try:
                    from concurrent.futures import ThreadPoolExecutor
                    def _one(t):
                        return t, self._od_get(
                            "/api/%s?q=%s&n=%s&p=1" % (t, enc(q), enc(limit)))
                    with ThreadPoolExecutor(max_workers=4) as ex:
                        got = dict(ex.map(_one, ("songs", "albums",
                                                  "artists", "playlists")))
                    if any(isinstance(v, dict) and v.get("results")
                           for v in got.values()):
                        def _cards(t, kind):
                            v = got.get(t) or {}
                            return [x for x in (self._od_card(c, kind)
                                    for c in v.get("results") or [])
                                    if x and x["id"]]
                        return self._send(200, {"success": True, "data": {
                            "songs": self._od_songs(
                                (got.get("songs") or {}).get("results")),
                            "albums": _cards("albums", "album"),
                            "artists": _cards("artists", "artist"),
                            "playlists": _cards("playlists", "playlist")}})
                except Exception:
                    pass
                data = self._saavn_get("/api/search?query=" + enc(q))
                if data is None:
                    return self._send(502, {"success": False, "error": "Service unavailable"})
                def cards(key, kind):
                    sec = data.get(key) or {}
                    return [x for x in (self._saavn_card(c, kind)
                            for c in (sec.get("results") or [])) if x and x["id"]]
                songs = []
                for s in ((data.get("songs") or {}).get("results") or []):
                    c = self._saavn_card(s, "song")
                    if c:
                        c["artist"] = c.pop("subtitle")
                        c["stream"] = ("/api/tools?mode=saavn&op=stream&id=" +
                                       enc(c["id"]))
                        songs.append(c)
                return self._send(200, {"success": True, "data": {
                    "songs": songs, "albums": cards("albums", "album"),
                    "artists": cards("artists", "artist"),
                    "playlists": cards("playlists", "playlist")}})
            if typ not in ("songs", "albums", "artists", "playlists"):
                return self._send(400, {"success": False, "error": "Unknown type"})
            data = self._saavn_get("/api/search/%s?query=%s&page=%s&limit=%s"
                                   % (typ, enc(q), enc(page), enc(limit)))
            if data is None:
                return self._send(502, {"success": False, "error": "Service unavailable"})
            if typ == "songs":
                items = self._saavn_songs(data.get("results"))
            else:
                kind = typ[:-1]
                items = [x for x in (self._saavn_card(c, kind)
                         for c in (data.get("results") or [])) if x and x["id"]]
            return self._send(200, {"success": True, "data": {
                "total": data.get("total") or len(items), "results": items}})
        if op == "song":
            if "~" in sid:
                od = self._od_get("/api/song?token=" +
                                  enc(sid.split("~", 1)[1]))
                out = self._od_song(od) if isinstance(od, dict) else None
                if out:
                    return self._send(200, {"success": True, "data": out})
            data = self._saavn_get("/api/songs/" + enc(sid.split("~")[0]))
            song = data[0] if isinstance(data, list) and data else data
            out = self._saavn_song(song) if song else None
            if not out:
                return self._send(502, {"success": False, "error": "Song unavailable"})
            return self._send(200, {"success": True, "data": out})
        if op == "suggestions":
            data = self._saavn_get("/api/songs/%s/suggestions?limit=%s"
                                   % (enc(sid.split("~")[0]), enc(limit)))
            if data is None:
                # Upstream suggestions sometimes 500s; related songs
                # by the same artist keep autoplay alive.
                base = self._saavn_get("/api/songs/" + enc(sid.split("~")[0]))
                song = base[0] if isinstance(base, list) and base else base
                arts = ((song or {}).get("artists") or {}).get("primary") or []
                name = arts[0].get("name") if arts else (song or {}).get("name")
                if name:
                    rel = self._saavn_get(
                        "/api/search/songs?query=%s&page=0&limit=%s"
                        % (enc(name), enc(limit)))
                    if rel:
                        items = [x for x in self._saavn_songs(rel.get("results"))
                                 if x["id"].split("~")[0] != sid.split("~")[0]]
                        return self._send(200, {"success": True, "data": {
                            "results": items}})
                return self._send(502, {"success": False, "error": "Service unavailable"})
            items = data if isinstance(data, list) else data.get("results")
            return self._send(200, {"success": True, "data": {
                "results": self._saavn_songs(items)}})
        if op in ("home", "new"):
            lang = (qs.get("lang") or ["hindi"])[0].strip() or "hindi"
            od = self._od_get("/api/%s?lang=%s&page=%s"
                              % (op, enc(lang), enc(page or "1")))
            if isinstance(od, dict):
                mods = []
                for mod in od.get("modules") or []:
                    items = []
                    for it in mod.get("items") or []:
                        kind = str(it.get("type") or "")
                        if kind == "song":
                            c = self._od_song(it)
                        elif kind in ("album", "artist", "playlist"):
                            c = self._od_card(it, kind)
                        else:
                            continue
                        if c:
                            items.append(c)
                    if items:
                        mods.append({"title": mod.get("title") or "",
                                     "items": items})
                return self._send(200, {"success": True,
                                        "data": {"modules": mods}})
            return self._send(502, {"success": False,
                                    "error": "Service unavailable"})
        if op == "album":
            if not sid.isdigit():
                od = self._od_get("/api/album?token=" + enc(sid))
                if isinstance(od, dict) and od.get("songs") is not None:
                    card = self._od_card(od, "album")
                    card["songs"] = self._od_songs(od.get("songs"))
                    return self._send(200, {"success": True, "data": card})
            data = self._saavn_get("/api/albums?id=" + enc(sid))
            if not data:
                return self._send(502, {"success": False, "error": "Album unavailable"})
            card = self._saavn_card(data, "album")
            card["songs"] = self._saavn_songs(data.get("songs"))
            return self._send(200, {"success": True, "data": card})
        if op == "playlist":
            if not sid.isdigit():
                try:
                    pg = max(1, int(page or 1))
                except Exception:
                    pg = 1
                od = self._od_get("/api/playlist?token=%s&n=%s&p=%s"
                                  % (enc(sid), enc(limit), pg))
                if isinstance(od, dict) and (od.get("list") is not None
                                             or od.get("songs") is not None):
                    card = self._od_card(od, "playlist")
                    card["songs"] = self._od_songs(
                        od.get("list") or od.get("songs"))
                    return self._send(200, {"success": True, "data": card})
            data = self._saavn_get("/api/playlists?id=%s&page=%s&limit=%s"
                                   % (enc(sid), enc(page), enc(limit)))
            if not data:
                return self._send(502, {"success": False, "error": "Playlist unavailable"})
            card = self._saavn_card(data, "playlist")
            card["songs"] = self._saavn_songs(data.get("songs"))
            return self._send(200, {"success": True, "data": card})
        if op == "artist":
            if not sid.isdigit():
                od = self._od_get("/api/artist?token=%s&page=0" % enc(sid))
                if isinstance(od, dict) and od.get("topSongs") is not None:
                    card = self._od_card(od, "artist")
                    card["title"] = od.get("name") or card["title"]
                    card["songs"] = self._od_songs(od.get("topSongs"))
                    card["albums"] = [x for x in
                                      (self._od_card(c, "album") for c in
                                       (od.get("topAlbums") or []) +
                                       (od.get("singles") or []))
                                      if x and x["id"]]
                    return self._send(200, {"success": True, "data": card})
            data = self._saavn_get("/api/artists/%s?songCount=25&albumCount=25"
                                   % enc(sid))
            if not data:
                return self._send(502, {"success": False, "error": "Artist unavailable"})
            card = self._saavn_card(data, "artist")
            card["title"] = data.get("name") or card["title"]
            card["followers"] = data.get("followerCount") or 0
            card["songs"] = self._saavn_songs(
                (data.get("topSongs") or data.get("songs") or []))
            card["albums"] = [x for x in (self._saavn_card(c, "album")
                              for c in (data.get("topAlbums") or
                                        data.get("albums") or [])) if x and x["id"]]
            return self._send(200, {"success": True, "data": card})
        if op == "artist_songs":
            if not sid.isdigit():
                try:
                    pg = max(0, int(page or 1) - 1)
                except Exception:
                    pg = 0
                od = self._od_get("/api/artist?token=%s&page=%s"
                                  % (enc(sid), pg))
                if isinstance(od, dict) and od.get("topSongs"):
                    return self._send(200, {"success": True, "data": {
                        "results": self._od_songs(od.get("topSongs"))}})
            data = self._saavn_get(
                "/api/artists/%s/songs?page=%s&sortBy=popularity&sortOrder=desc"
                % (enc(sid), enc(page)))
            if data is None:
                return self._send(502, {"success": False, "error": "Service unavailable"})
            items = data.get("songs") if isinstance(data, dict) else data
            return self._send(200, {"success": True, "data": {
                "results": self._saavn_songs(items)}})
        return self._send(400, {"success": False, "error": "Unknown op"})

    def _catalog(self):
        tools = []
        for t in TOOLS:
            item = dict(t)
            item["url"] = BASE + t["page"]
            if t["api"]:
                item["api"] = BASE.rstrip("/") + t["api"]
            tools.append(item)
        body = json.dumps({
            "success": True,
            "app": {"name": "HamzaEditz", "version": 1},
            "count": len(tools),
            "tools": tools,
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "public, max-age=3600")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _mode_media(self, qs):
        u64 = (qs.get("u") or [""])[0].strip()
        try:
            pad = "=" * (-len(u64) % 4)
            u = base64.urlsafe_b64decode((u64 + pad).encode()).decode()
        except Exception:
            return self._send(400, {"error": "Bad request"})
        parts = urllib.parse.urlparse(u)
        if parts.scheme != "https" or not _media_host_ok(parts.hostname):
            return self._send(400, {"error": "Bad request"})
        dl_name = None
        if (qs.get("dl") or [""])[0] == "1":
            raw = (qs.get("name") or [""])[0]
            dl_name = "".join(c for c in raw
                              if c.isalnum() or c in "._-")[:80] or "download"
        return self._relay(u, dl_name=dl_name)

    # ---------- unified downloader (mode=dl) ----------
    def _dl_clean_url(self, u, name=None):
        """Map one upstream media URL to a same-site relay URL, or
        return None when it cannot be proxied - a raw upstream URL
        must never reach the page."""
        if not u or not isinstance(u, str):
            return None
        if u.startswith("/api/"):
            return u
        try:
            parts = urllib.parse.urlparse(u)
        except Exception:
            return None
        host = (parts.hostname or "").lower()
        if host.endswith("knightbotapi.stream") and "/files/" in parts.path:
            return "/api/tools?mode=hub&path=" + parts.path
        if u.startswith("/files/"):
            return "/api/tools?mode=hub&path=" + u
        if parts.scheme == "https" and _media_host_ok(host):
            out = _media_url(u)
            if name:
                out += "&dl=1&name=" + urllib.parse.quote(name)
            return out
        return None

    # ---------- unified downloader (mode=dl) ----------
    # ONE endpoint for downloader.html: any public link goes in, the
    # platform is detected from the host and its sources are tried in
    # fallback order (platform primary -> hub downloader -> generic
    # page fetcher) until one returns media. Every helper returns the
    # same normalized shape or None:
    #   {success, platform, title, author, duration, cover,
    #    downloads: [{label, url, kind}], photos: [{label, view, url}]}
    # Media URLs are always rewritten to this site's own relay first,
    # so upstream hosts, payloads and error text never reach the page.

    def _dl_platform(self, url):
        try:
            host = (urllib.parse.urlparse(url).hostname or "").lower()
        except Exception:
            host = ""

        def isd(*doms):
            return any(host == d or host.endswith("." + d) for d in doms)

        if isd("tiktok.com"):
            return "tiktok", "TikTok"
        if isd("youtube.com", "youtu.be", "youtube-nocookie.com"):
            return "youtube", "YouTube"
        if isd("instagram.com"):
            return "instagram", "Instagram"
        if isd("facebook.com", "fb.watch", "fb.com"):
            return "facebook", "Facebook"
        if isd("twitter.com", "x.com"):
            return "x", "Twitter / X"
        if isd("pinterest.com") or host == "pin.it":
            return "pinterest", "Pinterest"
        if isd("reddit.com"):
            return "reddit", "Reddit"
        if isd("vimeo.com"):
            return "vimeo", "Vimeo"
        if isd("dailymotion.com") or host == "dai.ly":
            return "dailymotion", "Dailymotion"
        if isd("twitch.tv"):
            return "twitch", "Twitch"
        if isd("snapchat.com"):
            return "snapchat", "Snapchat"
        if isd("threads.net", "threads.com"):
            return "threads", "Threads"
        if host == "t.me" or isd("telegram.me", "telegram.org"):
            return "telegram", "Telegram"
        if isd("spotify.com"):
            return "spotify", "Spotify"
        return "web", "Web"

    def _dl_media(self, u, name=None):
        """Relay one media URL through this site's own media mode
        (allowlisted hosts only); None when it cannot be proxied -
        a raw upstream URL must never reach the page."""
        if not u or not isinstance(u, str):
            return None
        try:
            parts = urllib.parse.urlparse(u)
        except Exception:
            return None
        if parts.scheme != "https" or not _media_host_ok(parts.hostname):
            return None
        out = _media_url(u)
        if name:
            out += "&dl=1&name=" + urllib.parse.quote(name)
        return out

    def _dl_tikwm(self, url):
        """Primary TikTok source: same clean contract as
        /api/tiktok?mode=dl, relayed through this file's media mode."""
        api = ("https://www.tikwm.com/api/?url="
               + urllib.parse.quote(url, safe="") + "&hd=1")
        try:
            with _fetch(api, timeout=12) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
        except Exception:
            return None
        d = data.get("data") if isinstance(data, dict) else None
        if not isinstance(d, dict) or data.get("code") != 0:
            return None
        vid = "".join(c for c in str(d.get("id") or "video")
                      if c.isalnum())[:24] or "video"
        base = "tiktok-" + vid
        downloads = []
        hd = self._dl_media(d.get("hdplay"), base + "-hd.mp4")
        if hd:
            downloads.append({"label": "Video HD", "kind": "video",
                              "url": hd})
        sd = self._dl_media(d.get("play"), base + ".mp4")
        if sd:
            downloads.append({"label": "Video SD", "kind": "video",
                              "url": sd})
        mp3 = self._dl_media(d.get("music"), base + ".mp3")
        if mp3:
            downloads.append({"label": "MP3 Audio", "kind": "audio",
                              "url": mp3})
        photos = []
        for i, im in enumerate(d.get("images") or []):
            view = self._dl_media(im)
            save = self._dl_media(im, "%s-photo-%d.jpg" % (base, i + 1))
            if view and save:
                photos.append({"label": "Photo %d" % (i + 1),
                               "view": view, "url": save})
        if not downloads and not photos:
            return None
        author = d.get("author")
        if isinstance(author, dict):
            author = author.get("nickname") or (
                "@" + author["unique_id"]
                if author.get("unique_id") else "")
        return {"success": True, "platform": "TikTok",
                "title": str(d.get("title") or "TikTok video").strip(),
                "author": str(author or ""),
                "duration": d.get("duration") or 0,
                "cover": self._dl_media(d.get("cover")) or "",
                "downloads": downloads, "photos": photos}

    def _dl_youtube(self, url):
        """Primary YouTube source: the site's own formats endpoint,
        called server-side with the site's Origin so the origin lock
        passes. Its download links already point at the YouTube
        relay, so they pass through unchanged. Title, author and
        cover come from YouTube's oEmbed (cover relayed like all
        other media)."""
        api = ("https://hamzaeditz.tech/api/youtube?url="
               + urllib.parse.quote(url, safe=""))
        try:
            req = urllib.request.Request(api, headers={
                "User-Agent": UA,
                "Origin": "https://hamzaeditz.tech",
                "Referer": "https://hamzaeditz.tech/downloader"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
        except Exception:
            return None
        if not isinstance(data, dict) or not data.get("success"):
            return None
        downloads = []
        for f in data.get("formats") or []:
            if not isinstance(f, dict) or not f.get("download"):
                continue
            label = str(f.get("label") or "Video")
            if f.get("size"):
                label += " · " + str(f["size"])
            kind = ("audio"
                    if str(f.get("kind") or "").strip().lower() == "audio"
                    else "video")
            downloads.append({"label": label, "kind": kind,
                              "url": str(f["download"])})
        if not downloads:
            return None
        title, author, cover = "YouTube video", "", ""
        try:
            oe = self._json_get(
                "https://www.youtube.com/oembed?url="
                + urllib.parse.quote(url, safe="") + "&format=json",
                timeout=8)
            title = str(oe.get("title") or title).strip() or title
            author = str(oe.get("author_name") or "")
            cover = self._dl_media(oe.get("thumbnail_url")) or ""
        except Exception:
            pass
        return {"success": True, "platform": "YouTube", "title": title,
                "author": author, "duration": 0, "cover": cover,
                "downloads": downloads, "photos": []}



    def _ns_fetch(self, url):
        """Signed extractor call; returns parsed JSON or None."""
        import hashlib, time
        locale = "en"
        ts = str(int(time.time() * 1000))
        key = b"a5wU-SVyy5gXIyMbPQIfIz7UP7rCBp76U8Z8i-FtDMU"
        sig = hmac.new(key, (url + locale + ts).encode(),
                       hashlib.sha256).hexdigest()
        headers = {
            "Content-Type": "application/json",
            "Origin": "https://snapany.com",
            "Referer": "https://snapany.com/",
            "User-Agent": UA,
            "Accept-Language": locale,
            "G-Timestamp": ts,
            "G-Footer": sig,
            "G-Api-Version": "2",
            "G-Timezone": "Asia/Karachi",
        }
        try:
            req = urllib.request.Request(
                "https://api.snapany.com/v1/extract/post",
                data=json.dumps({"link": url}).encode(),
                headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=25) as r:
                try:
                    raw = r.read()
                except Exception as e:
                    raw = getattr(e, "partial", b"") or b""
                data = json.loads(raw.decode("utf-8", "ignore"))
        except Exception:
            return None
        return data if isinstance(data, dict) and data.get("medias") else None

    def _mode_nsdl(self, qs):
        """New Server click-time relay: media URLs from the extractor
        are IP-bound, so re-extract inside this request and stream
        from the same egress. Params: url, kind=video|audio,
        quality=<label>, lang=<tag>."""
        url = (qs.get("url") or [""])[0].strip()[:2000]
        kind = (qs.get("kind") or ["video"])[0].strip().lower()
        quality = (qs.get("quality") or [""])[0].strip()
        lang = (qs.get("lang") or [""])[0].strip()
        if not url.startswith(("http://", "https://")):
            return self._send(400, {"error": "Bad request"})
        data = self._ns_fetch(url)
        if not data:
            return self._send(502, {"error": "Media unavailable"})
        for m in data.get("medias") or []:
            if not isinstance(m, dict):
                continue
            mtype = str(m.get("media_type") or "").lower()
            for v in m.get("variants") or []:
                if not isinstance(v, dict):
                    continue
                if kind == "audio":
                    if mtype != "audio" and v.get("video_url"):
                        continue
                    if lang and str(v.get("language_tag") or "") != lang:
                        continue
                    raw = v.get("audio_proxy_url") or v.get("audio_url")
                    ext = str(v.get("audio_ext") or "m4a")
                else:
                    if mtype != "video":
                        continue
                    if quality and str(v.get("quality_label") or "") != quality:
                        continue
                    raw = v.get("video_proxy_url") or v.get("video_url")
                    ext = str(v.get("video_ext") or "mp4")
                if raw:
                    return self._relay(raw, dl_name="media." + ext)
            if not m.get("variants") and mtype == kind and m.get("resource_url"):
                ext = "mp3" if kind == "audio" else "mp4"
                return self._relay(m["resource_url"], dl_name="media." + ext)
        return self._send(502, {"error": "Media unavailable"})

    def _mode_mp3dl(self, qs):
        """MP3/MP4 converter click-time relay (YouTube): start the
        conversion, poll its status, stream the finished file.
        Upstream host/token never reach the page."""
        import time
        url = (qs.get("url") or [""])[0].strip()[:2000]
        fmt = (qs.get("fmt") or ["mp3"])[0].strip().lower()
        if not url.startswith(("http://", "https://")) or fmt not in ("mp3", "mp4"):
            return self._send(400, {"error": "Bad request"})
        headers = {"Content-Type": "application/json",
                   "Origin": "https://media.ytmp3.gg",
                   "Referer": "https://media.ytmp3.gg/",
                   "User-Agent": TG_UA, "Accept": "application/json",
                   "Accept-Language": "en-GB,en-US;q=0.9,en;q=0.8"}
        if fmt == "mp3":
            body = {"url": url, "os": "android",
                    "output": {"type": "audio", "format": "mp3"},
                    "audio": {"bitrate": "320k"}}
        else:
            body = {"url": url, "os": "android",
                    "output": {"type": "video", "format": "mp4",
                               "quality": "720p"},
                    "audio": {"bitrate": "320k"}}
        try:
            req = urllib.request.Request(
                "https://hub.convert1s.com/api/download",
                data=json.dumps(body).encode(), headers=headers,
                method="POST")
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
            status_url = data.get("statusUrl")
            if not status_url:
                return self._send(502, {"error": "Media unavailable"})
            for _ in range(18):
                with urllib.request.urlopen(
                        urllib.request.Request(status_url, headers=headers),
                        timeout=30) as r:
                    st = json.loads(r.read().decode("utf-8", "ignore"))
                if st.get("downloadUrl"):
                    return self._relay(st["downloadUrl"],
                                       dl_name="media." + fmt)
                if str(st.get("status") or "").lower() in (
                        "failed", "error"):
                    break
                time.sleep(3)
        except Exception:
            pass
        return self._send(502, {"error": "Media unavailable"})

    def _mode_ytsearch(self, qs):
        """YouTube search for the downloader search flow. Clean
        shape only; thumbnails relayed like all other media."""
        q = (qs.get("q") or [""])[0].strip()[:200]
        if not q:
            return self._send(200, {"success": False, "error": "Type something to search."})
        api = ("https://yt-meta.convert1s.com/search?q="
               + urllib.parse.quote(q, safe=""))
        headers = {"Origin": "https://media.ytmp3.gg",
                   "Referer": "https://media.ytmp3.gg/",
                   "User-Agent": UA, "Accept": "application/json"}
        try:
            with urllib.request.urlopen(
                    urllib.request.Request(api, headers=headers),
                    timeout=30) as r:
                try:
                    raw = r.read()
                except Exception as e:
                    raw = getattr(e, "partial", b"") or b""
                data = json.loads(raw.decode("utf-8", "ignore"))
        except Exception:
            return self._send(200, {"success": False,
                                    "error": "Search is unavailable right now."})
        items = []
        for it in (data.get("items") or [])[:20]:
            if not isinstance(it, dict) or not it.get("id"):
                continue
            items.append({
                "title": str(it.get("title") or "Video"),
                "url": str(it["id"]),
                "author": str(it.get("uploaderName") or ""),
                "duration": it.get("duration") or 0,
                "views": it.get("viewCount") or 0,
                "thumb": self._dl_media(it.get("thumbnailUrl")) or "",
            })
        return self._send(200, {"success": True, "items": items})

    def _dl_newserver(self, url, plat):
        """New Server source: signed extractor API (signature scheme
        read from the service's own public web client). Returns the
        unified shape plus languages/subtitles when the source
        provides them. Upstream name/URLs never reach the page:
        every media link is rewritten to this site's relay."""
        data = self._ns_fetch(url)
        if not data:
            return None
        if not isinstance(data, dict) or not data.get("medias"):
            return None

        def size(n):
            try:
                n = float(n)
            except Exception:
                return ""
            if n <= 0:
                return ""
            for unit in ("B", "KB", "MB", "GB"):
                if n < 1024 or unit == "GB":
                    return " · %.1f %s" % (n, unit) if unit != "B" else ""
                n /= 1024
            return ""

        downloads, photos, subtitles = [], [], []
        languages = {}
        cover = ""
        duration = 0
        for m in data.get("medias") or []:
            if not isinstance(m, dict):
                continue
            duration = duration or m.get("duration") or 0
            thumb = self._dl_media(m.get("preview_url"))
            if thumb and not cover:
                cover = thumb
            if thumb:
                save = self._dl_media(m.get("preview_url"),
                                      "thumbnail.jpg")
                if save and not any(d.get("kind") == "image"
                                    for d in downloads):
                    downloads.append({"label": "Thumbnail",
                                      "kind": "image", "url": save,
                                      "group": "Thumbnail"})
            mtype = str(m.get("media_type") or "").lower()
            variants = [v for v in (m.get("variants") or [])
                        if isinstance(v, dict)]
            if mtype == "image" or (not variants and mtype != "audio"
                                    and m.get("resource_url")
                                    and str(m.get("resource_url"))
                                    .lower().split("?")[0]
                                    .endswith((".jpg", ".jpeg",
                                               ".png", ".webp"))):
                view = self._dl_media(m.get("resource_url"))
                save = self._dl_media(m.get("resource_url"),
                                      "photo.jpg")
                if view and save:
                    photos.append({"label": "Photo %d" % (len(photos) + 1),
                                   "view": view, "url": save})
                continue
            if not variants:
                raw = m.get("resource_url")
                ext = "mp3" if mtype == "audio" else "mp4"
                link = ("/api/tools?mode=nsdl&kind=" + mtype
                        + "&url=" + urllib.parse.quote(url, safe=""))
                if link:
                    downloads.append({
                        "label": "Audio" if mtype == "audio" else "Video",
                        "kind": "audio" if mtype == "audio" else "video",
                        "url": link,
                        "group": "Audio" if mtype == "audio" else "Video"})
                continue
            for v in variants:
                lang = str(v.get("language_tag") or "")
                lang_name = str(v.get("language_name") or "")
                if lang and lang_name:
                    languages[lang] = lang_name
                if mtype == "audio" or (v.get("audio_url")
                                        and not v.get("video_url")):
                    ext = str(v.get("audio_ext") or "m4a")
                    link = ("/api/tools?mode=nsdl&kind=audio&lang="
                            + urllib.parse.quote(lang, safe="")
                            + "&url=" + urllib.parse.quote(url, safe=""))
                    if link:
                        label = "Audio"
                        if lang_name:
                            label += " · " + lang_name
                        label += size(v.get("audio_filesize"))
                        downloads.append({"label": label, "kind": "audio",
                                          "url": link, "group": "Audio",
                                          "lang": lang})
                    continue
                # video variant
                q = str(v.get("quality_label") or
                        (str(v.get("quality")) + "p"
                         if v.get("quality") else "Video"))
                fps = v.get("fps")
                label = "Video " + q
                if fps and int(fps) > 30:
                    label += " " + str(int(fps)) + "fps"
                ext = str(v.get("video_ext") or "mp4")
                link = ("/api/tools?mode=nsdl&kind=video&quality="
                        + urllib.parse.quote(q, safe="")
                        + "&url=" + urllib.parse.quote(url, safe=""))
                if link:
                    # Adaptive streams carry no sound; the paired
                    # audio is offered separately under Audio.
                    note = " (no sound)" if v.get("audio_url") else ""
                    downloads.append({
                        "label": label + note +
                                 size(v.get("video_filesize")),
                        "kind": "video", "url": link, "group": "Video",
                        "lang": lang})
            for sub in m.get("subtitles") or []:
                if not isinstance(sub, dict):
                    continue
                stag = str(sub.get("language_tag") or "")
                sname = str(sub.get("language_name") or stag or "Subtitle")
                if stag:
                    languages.setdefault(stag, sname)
                for u in sub.get("urls") or []:
                    if not isinstance(u, dict):
                        continue
                    fmt = str(u.get("format") or "").lower()
                    if fmt not in ("srt", "vtt"):
                        continue
                    link = self._dl_media(
                        u.get("url"),
                        "subtitles-%s.%s" % (stag or "sub", fmt))
                    if link:
                        subtitles.append({
                            "label": "%s · %s" % (sname, fmt.upper()),
                            "url": link, "lang": stag})
        # de-dupe downloads/subtitles by label+url
        seen, uniq = set(), []
        for d in downloads:
            k = (d["label"], d["url"])
            if k not in seen:
                seen.add(k); uniq.append(d)
        downloads = uniq
        if not downloads and not photos:
            return None
        author = data.get("author")
        if isinstance(author, dict):
            author = author.get("display_name") or author.get("username") or ""
        return {"success": True, "platform": plat, "server": "New Server",
                "title": str(data.get("title") or plat + " media").strip(),
                "author": str(author or ""), "duration": duration,
                "cover": cover, "downloads": downloads, "photos": photos,
                "subtitles": subtitles,
                "languages": [{"tag": t, "name": n}
                              for t, n in languages.items()]}

    def _dl_alldl(self, url, plat):
        """Generic page fetcher as a unified-shape source: the last
        resort for every platform and the primary for the rest."""
        try:
            got = self._alldl_fetch(url)
        except Exception:
            return None
        if not got:
            return None
        title, formats = got
        downloads = []
        for f in formats:
            label = re.sub(
                r"\s+", " ",
                re.sub(r"[^A-Za-z0-9 ()\-.+]", " ",
                       str(f["quality"]))).strip() or "Video"
            downloads.append({
                "label": label,
                "kind": "audio" if f["type"] == "audio" else "video",
                "url": f["dl"]})
        if not downloads:
            return None
        return {"success": True, "platform": plat, "title": title,
                "author": "", "duration": 0, "cover": "",
                "downloads": downloads, "photos": []}

    def _dl_hub(self, url, path, plat):
        """One hub downloader endpoint, normalized: title, cover and
        labelled download links, all on this site's own relay URLs.
        Returns None when the hub has no media for the link."""
        try:
            api = (KNIGHT_UP + path + "?" + urllib.parse.urlencode(
                {"apikey": KNIGHT_KEY, "url": url}))
            with _fetch(api, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
        except Exception:
            return None
        res = data.get("result") if isinstance(data, dict) else None
        if not isinstance(res, dict) or not data.get("success"):
            return None
        slug = plat.split()[0].lower()
        title = str(res.get("title") or (plat + " media")).strip()
        cover = self._dl_clean_url(res.get("thumbnail")) or ""
        downloads, images, seen = [], [], set()

        def add_image(raw):
            if not raw or not isinstance(raw, str) or raw in seen:
                return
            seen.add(raw)
            view = self._dl_clean_url(raw)
            save = self._dl_clean_url(
                raw, "%s-photo-%d.jpg" % (slug, len(images) + 1))
            if view and save:
                images.append({"label": "Photo %d" % (len(images) + 1),
                               "view": view, "url": save})

        def add_dl(raw, label, kind):
            if not raw or not isinstance(raw, str) or raw in seen:
                return
            seen.add(raw)
            name = None
            if kind == "audio":
                name = slug + "-audio.mp3"
            elif kind == "video":
                name = slug + "-video.mp4"
            clean = self._dl_clean_url(raw, name)
            if clean:
                downloads.append({"label": label, "kind": kind,
                                  "url": clean})

        media = res.get("media")
        if isinstance(media, list):
            for m in media:
                if not isinstance(m, dict):
                    continue
                t = str(m.get("type") or "").lower()
                raw = m.get("download") or m.get("dl_url") or m.get("url")
                if t == "image":
                    add_image(raw)
                elif t == "audio":
                    add_dl(raw, "Audio", "audio")
                else:
                    add_dl(raw, "Video", "video")
        rtype = str(res.get("type") or "").lower()
        main = res.get("download") or res.get("dl_url") or res.get("dl")
        if rtype == "image":
            add_image(main)
        elif main:
            add_dl(main, "Audio" if rtype == "audio" else "Video",
                   "audio" if rtype == "audio" else "video")
        vids = res.get("videos")
        if isinstance(vids, list):
            for v in vids:
                if isinstance(v, str):
                    add_dl(v, "Video", "video")
                elif isinstance(v, dict):
                    add_dl(v.get("url") or v.get("download"),
                           "Video", "video")
        imgs = res.get("images")
        if isinstance(imgs, list):
            for im in imgs:
                if isinstance(im, str):
                    add_image(im)
                elif isinstance(im, dict):
                    add_image(im.get("url") or im.get("download"))
        if not downloads and not images:
            return None
        # Number duplicate labels (Video -> Video 1, Video 2, ...)
        counts = {}
        for dwn in downloads:
            counts[dwn["label"]] = counts.get(dwn["label"], 0) + 1
        if any(n > 1 for n in counts.values()):
            idx = {}
            for dwn in downloads:
                if counts[dwn["label"]] > 1:
                    idx[dwn["label"]] = idx.get(dwn["label"], 0) + 1
                    dwn["label"] = "%s %d" % (dwn["label"],
                                              idx[dwn["label"]])
        return {"success": True, "platform": plat,
                "title": title, "author": "", "duration": 0,
                "cover": cover, "downloads": downloads,
                "photos": images}

    # ---------- Telegram source (dedicated download service) ----------
    def _tg_headers(self, did):
        return {"User-Agent": TG_UA, "Content-Type": "application/json",
                "Accept": "*/*", "Accept-Language": "en-US",
                "X-Device-Id": did, "X-Client-Product": "web",
                "Origin": "https://telegramdownloadmedia.com",
                "Referer": "https://telegramdownloadmedia.com/",
                "sec-ch-ua": ('"Chromium";v="160", "Android WebView";v="160", '
                              '"Not)A;Brand";v="99"'),
                "sec-ch-ua-platform": '"Android"',
                "sec-ch-ua-mobile": "?1"}

    def _tg_post(self, base, path, payload, did, timeout=45):
        req = urllib.request.Request(
            base + path, data=json.dumps(payload).encode(),
            headers=self._tg_headers(did), method="POST")
        return urllib.request.urlopen(req, timeout=timeout)

    def _tg_parse(self, url):
        """parse-v2 on the service's nodes in order: returns
        (post, resources) for a public Telegram post, or None."""
        for base in TG_NODES:
            try:
                with self._tg_post(base, "/api/client/media/parse-v2",
                                   {"link": url},
                                   str(uuid.uuid4())) as r:
                    data = json.loads(r.read().decode("utf-8", "ignore"))
            except Exception:
                continue
            d = data.get("data") if isinstance(data, dict) else None
            if (isinstance(d, dict) and data.get("code") == 10000
                    and isinstance(d.get("resources"), list)
                    and d["resources"]):
                return d.get("post") or {}, d["resources"]
        return None

    def _dl_telegram(self, url):
        """Primary Telegram source. The result only carries this
        site's own tgdl relay links: the upstream download token is
        IP-bound and short-lived, so the file itself is resolved by
        _mode_tgdl inside the click request."""
        got = self._tg_parse(url)
        if not got:
            return None
        post, resources = got
        title = re.sub(r"\s+", " ", str(post.get("title") or "")).strip()
        if len(title) > 140:
            title = title[:137].rstrip() + "..."
        if not title:
            title = "Telegram post"
        owner = post.get("owner") or {}
        author = str(owner.get("title") or "").strip()
        if not author and owner.get("id"):
            author = "@" + str(owner["id"])
        q = urllib.parse.quote(url, safe="")
        downloads, photos, cover = [], [], ""
        for i, res in enumerate(resources):
            if not isinstance(res, dict):
                continue
            rtype = str(res.get("type") or "").lower()
            link = "/api/tools?mode=tgdl&url=%s&i=%d" % (q, i)
            if rtype == "image":
                photos.append({"label": "Photo %d" % (len(photos) + 1),
                               "view": link, "url": link + "&dl=1"})
                if not cover:
                    cover = link
            elif rtype == "video":
                label = "Video"
                if res.get("height"):
                    label = "Video \u00b7 %sp" % res["height"]
                downloads.append({"label": label, "kind": "video",
                                  "url": link + "&dl=1"})
            elif rtype == "audio":
                downloads.append({"label": "Audio", "kind": "audio",
                                  "url": link + "&dl=1"})
            else:
                downloads.append({
                    "label": str(res.get("filename") or "File"),
                    "kind": "file", "url": link + "&dl=1"})
        if not downloads and not photos:
            return None
        return {"success": True, "platform": "Telegram", "title": title,
                "author": author, "duration": 0, "cover": cover,
                "downloads": downloads, "photos": photos}

    def _mode_tgdl(self, qs):
        """Telegram media relay: runs the whole upstream flow (parse
        -> anonymous authorization -> download) inside this single
        request and returns the file through this site. The upstream
        host and token never reach the browser. The download endpoint
        sometimes closes the connection mid-body, so when the size is
        known the file is fetched with Range resumes until complete
        (bounded), then sent in one response."""
        url = (qs.get("url") or [""])[0].strip()[:2000]
        try:
            idx = int((qs.get("i") or ["0"])[0])
        except ValueError:
            idx = 0
        dl = (qs.get("dl") or [""])[0] == "1"
        got = self._tg_parse(url)
        if not got:
            return self._send(404, {"error": "Media unavailable"})
        _post, resources = got
        if idx < 0 or idx >= len(resources):
            return self._send(404, {"error": "Media unavailable"})
        res = resources[idx]
        rtok = res.get("resource_token")
        if not rtok:
            return self._send(404, {"error": "Media unavailable"})
        if getattr(self, "_probe", False):
            return self._send(200, {"success": True})
        token = None
        nodes = []
        for did in (TG_DID, str(uuid.uuid4())):
            try:
                with self._tg_post(
                        TG_API,
                        "/api/client/media/download-anonymous-pre-v2",
                        {"resource_token": rtok, "preferred_node_id": None},
                        did) as r:
                    data = json.loads(r.read().decode("utf-8", "ignore"))
            except Exception:
                continue
            d = data.get("data") if isinstance(data, dict) else None
            if isinstance(d, dict) and d.get("token"):
                token = d["token"]
                for n in d.get("nodes") or []:
                    if isinstance(n, dict) and n.get("url"):
                        nodes.append(str(n["url"]))
                break
        if not token:
            return self._send(502, {"error": "Media unavailable"})
        bases = []
        for n in nodes:
            b = n.split("/api/client/media/")[0]
            if b.startswith("https://") and b not in bases:
                bases.append(b)
        for b in TG_NODES:
            if b not in bases:
                bases.append(b)
        fname = "".join(c for c in str(res.get("filename")
                                       or "telegram-file")
                        if c.isalnum() or c in "._-")[:100] \
            or "telegram-file"
        ctype = str(res.get("mime_type")
                    or "application/octet-stream")
        attach = dl or str(res.get("type") or "") != "image"

        try:
            expected = int(res.get("size") or 0)
        except (TypeError, ValueError):
            expected = 0

        def send_file(body, ctype_in):
            self.send_response(200)
            self.send_header("Content-Type", ctype_in)
            self.send_header("Content-Length", str(len(body)))
            if attach:
                self.send_header("Content-Disposition",
                                 'attachment; filename="' + fname + '"')
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def mint_token():
            """Fresh anonymous download token for this resource."""
            for did in (TG_DID, str(uuid.uuid4())):
                try:
                    with self._tg_post(
                            TG_API,
                            "/api/client/media/download-anonymous-pre-v2",
                            {"resource_token": rtok,
                             "preferred_node_id": None}, did) as r:
                        data = json.loads(
                            r.read().decode("utf-8", "ignore"))
                except Exception:
                    continue
                d = data.get("data") if isinstance(data, dict) else None
                if isinstance(d, dict) and d.get("token"):
                    return d["token"]
            return None

        if 0 < expected <= 25 * 1024 * 1024:
            # Buffered fetch with Range resumes until complete.
            buf = bytearray()
            node_i = 0
            for _attempt in range(16):
                if len(buf) >= expected:
                    break
                base = bases[node_i % len(bases)]
                node_i += 1
                headers = self._tg_headers(TG_DID)
                if buf:
                    headers["Range"] = "bytes=%d-" % len(buf)
                try:
                    req = urllib.request.Request(
                        base + "/api/client/media/download-v2",
                        data=json.dumps({"token": token}).encode(),
                        headers=headers, method="POST")
                    resp = urllib.request.urlopen(req, timeout=60)
                except Exception:
                    continue
                with resp:
                    ct = resp.headers.get("Content-Type") or ""
                    if "json" in ct:
                        continue
                    if buf and resp.status == 200:
                        buf = bytearray()  # Range ignored: restart
                    if resp.headers.get("Content-Type"):
                        ctype = resp.headers["Content-Type"]
                    try:
                        while True:
                            chunk = resp.read(CHUNK)
                            if not chunk:
                                break
                            buf.extend(chunk)
                            if len(buf) >= expected:
                                break
                    except http.client.IncompleteRead as e:
                        buf.extend(e.partial or b"")
                    except Exception:
                        pass
            if len(buf) >= expected:
                return send_file(bytes(buf[:expected]), ctype)
            return self._send(502, {"error": "Media unavailable"})

        if expected > 25 * 1024 * 1024:
            # Large file: stream it in upstream segments so a dropped
            # connection only costs one segment, and honour the
            # client's own Range header so download managers can
            # resume across requests.
            start_b, end_b, partial = 0, expected - 1, False
            m = re.match(r"bytes=(\d*)-(\d*)$",
                         (self.headers.get("Range") or "").strip())
            if m:
                a, b = m.group(1), m.group(2)
                if a == "" and b:
                    start_b = max(0, expected - int(b))
                elif a:
                    start_b = int(a)
                    if b:
                        end_b = min(int(b), expected - 1)
                if start_b > end_b or start_b >= expected:
                    self.send_response(416)
                    self.send_header("Content-Range",
                                     "bytes */%d" % expected)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                partial = True
            total = end_b - start_b + 1
            self.send_response(206 if partial else 200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(total))
            self.send_header("Accept-Ranges", "bytes")
            if partial:
                self.send_header("Content-Range",
                                 "bytes %d-%d/%d"
                                 % (start_b, end_b, expected))
            if attach:
                self.send_header("Content-Disposition",
                                 'attachment; filename="' + fname + '"')
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            SEG = 4 * 1024 * 1024
            pos = start_b
            node_i = 0
            while pos <= end_b:
                seg_end = min(pos + SEG - 1, end_b)
                want = seg_end - pos + 1
                data = bytearray()
                tries = 0
                while len(data) < want and tries < 8:
                    tries += 1
                    base = bases[node_i % len(bases)]
                    node_i += 1
                    headers = self._tg_headers(TG_DID)
                    headers["Range"] = "bytes=%d-%d" % (
                        pos + len(data), seg_end)
                    try:
                        req = urllib.request.Request(
                            base + "/api/client/media/download-v2",
                            data=json.dumps({"token": token}).encode(),
                            headers=headers, method="POST")
                        resp = urllib.request.urlopen(req, timeout=60)
                    except Exception:
                        continue
                    with resp:
                        ct = resp.headers.get("Content-Type") or ""
                        if "json" in ct:
                            fresh = mint_token()
                            if fresh:
                                token = fresh
                            continue
                        if resp.status == 200 and (pos + len(data)) > 0:
                            # Range ignored: this response restarts at
                            # byte 0 - skip forward to our position.
                            skip = pos + len(data)
                            try:
                                while skip > 0:
                                    chunk = resp.read(
                                        min(CHUNK, skip))
                                    if not chunk:
                                        break
                                    skip -= len(chunk)
                                while len(data) < want:
                                    chunk = resp.read(CHUNK)
                                    if not chunk:
                                        break
                                    data.extend(chunk)
                            except http.client.IncompleteRead as e:
                                data.extend(e.partial or b"")
                            except Exception:
                                pass
                            continue
                        try:
                            while len(data) < want:
                                chunk = resp.read(CHUNK)
                                if not chunk:
                                    break
                                data.extend(chunk)
                        except http.client.IncompleteRead as e:
                            data.extend(e.partial or b"")
                        except Exception:
                            pass
                if not data:
                    return  # cannot continue the stream
                try:
                    self.wfile.write(bytes(data[:want]))
                except (BrokenPipeError, ConnectionResetError):
                    return
                pos += len(data[:want])
            return

        # Unknown size: single streaming attempt.
        for base in bases:
            try:
                resp = self._tg_post(base, "/api/client/media/download-v2",
                                     {"token": token}, TG_DID, timeout=60)
            except Exception:
                continue
            with resp:
                ct = resp.headers.get("Content-Type") or ""
                if "json" in ct:
                    continue
                self.send_response(resp.status)
                self.send_header("Content-Type", ct or ctype)
                clen = resp.headers.get("Content-Length")
                if clen:
                    self.send_header("Content-Length", clen)
                if attach:
                    self.send_header(
                        "Content-Disposition",
                        'attachment; filename="' + fname + '"')
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                while True:
                    try:
                        chunk = resp.read(CHUNK)
                    except Exception:
                        break
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        break
                return
        return self._send(502, {"error": "Media unavailable"})

    # ---------- Spotify source (spotsaver flow) ----------
    def _spot_call(self, method, path, payload=None, params=None):
        u = SPOT_API + path
        if params:
            u += "?" + urllib.parse.urlencode(params)
        data = (json.dumps(payload).encode()
                if payload is not None else None)
        req = urllib.request.Request(
            u, data=data, method=method,
            headers={"Content-Type": "application/json",
                     "Accept": "application/json",
                     "User-Agent": "Mozilla/5.0 (HamzaEditz)"})
        try:
            with urllib.request.urlopen(req, timeout=50) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read().decode("utf-8", "ignore"))
            except Exception:
                return None
        except Exception:
            return None

    def _spot_meta(self, url):
        data = self._spot_call("GET", "spotify/", params={"url": url})
        items = data.get("items") if isinstance(data, dict) else None
        if isinstance(items, list) and items \
                and isinstance(items[0], dict):
            return items[0]
        return None

    def _dl_spotify(self, url):
        """Primary Spotify source: track metadata now; the MP3 itself
        is resolved by _mode_spotdl at click time because the tunnel
        links expire within minutes."""
        if "/track/" not in url:
            return None
        item = self._spot_meta(url)
        if not item:
            return None
        link = ("/api/tools?mode=spotdl&url="
                + urllib.parse.quote(url, safe=""))
        return {"success": True, "platform": "Spotify",
                "title": str(item.get("title")
                             or "Spotify track").strip(),
                "author": str(item.get("artist") or "").strip(),
                "duration": item.get("duration") or 0,
                "cover": self._dl_media(item.get("thumbnail")) or "",
                "downloads": [{"label": "MP3 Audio", "kind": "audio",
                               "url": link}],
                "photos": []}

    def _mode_spotdl(self, qs):
        """Spotify MP3 relay: metadata -> candidate id -> tunnel URL,
        then the file streams back as an attachment."""
        url = (qs.get("url") or [""])[0].strip()[:2000]
        item = self._spot_meta(url)
        if not item:
            return self._send(404, {"error": "Media unavailable"})
        title = str(item.get("title") or "").strip()
        artist = str(item.get("artist") or "").strip()
        got = self._spot_call("POST", "get-id/",
                              {"title": title, "artist": artist})
        vid = got.get("videoId") if isinstance(got, dict) else None
        if not vid:
            return self._send(502, {"error": "Media unavailable"})
        out = self._spot_call("POST", "download/", {
            "videoId": vid, "candidateIds": [], "format": "mp3",
            "title": title, "licenseKey": None})
        dl = None
        if isinstance(out, dict):
            dl = (out.get("downloadUrl") or out.get("mediaUrl")
                  or out.get("url") or out.get("dlink"))
        if not dl:
            return self._send(502, {"error": "Media unavailable"})
        name = (title + (" - " + artist if artist else "")).strip() \
            or "spotify-track"
        name = "".join(c for c in name
                       if c.isalnum() or c in " ._-")[:90].strip() \
            or "spotify-track"
        return self._relay(dl, dl_name=name + ".mp3")

    def _mode_dl(self, qs):
        """Unified downloader for downloader.html: ONE endpoint for
        every network. The platform is detected from the link and its
        sources are tried in order - primary first, then the hub
        downloader, then the generic page fetcher - until one returns
        media. The response is always the same normalized shape; on
        total failure a single clean error (never upstream text)."""
        url = (qs.get("url") or [""])[0].strip()[:2000]
        if not url.startswith(("http://", "https://")):
            return self._send(200, {"success": False,
                                    "error": "Please paste a valid link."})
        key, plat = self._dl_platform(url)
        chains = {
            "tiktok": [
                lambda: self._dl_tikwm(url),
                lambda: self._dl_hub(url, "/api/download/tiktok", plat),
                lambda: self._dl_hub(url, "/api/download/tiktokdl", plat),
                lambda: self._dl_alldl(url, plat)],
            "youtube": [
                lambda: self._dl_youtube(url),
                lambda: self._dl_alldl(url, plat),
                lambda: self._dl_hub(url, "/api/download/ytmp4", plat)],
            "instagram": [
                lambda: self._dl_hub(url, "/api/download/instagram", plat),
                lambda: self._dl_hub(url, "/api/download/instagramdl", plat),
                lambda: self._dl_alldl(url, plat)],
            "facebook": [
                lambda: self._dl_hub(url, "/api/download/facebook", plat),
                lambda: self._dl_alldl(url, plat)],
            "x": [
                lambda: self._dl_hub(url, "/api/download/twitter", plat),
                lambda: self._dl_alldl(url, plat)],
            "pinterest": [
                lambda: self._dl_hub(url, "/api/download/pinterest", plat),
                lambda: self._dl_alldl(url, plat)],
            "telegram": [
                lambda: self._dl_telegram(url),
                lambda: self._dl_alldl(url, plat),
                lambda: self._dl_hub(url, "/api/download", plat)],
            "spotify": [
                lambda: self._dl_spotify(url),
                lambda: self._dl_hub(url, "/api/spotify", plat),
                lambda: self._dl_alldl(url, plat)],
        }
        chain = chains.get(key) or [
            lambda: self._dl_alldl(url, plat),
            lambda: self._dl_hub(url, "/api/download", plat)]
        if (qs.get("server") or [""])[0].strip().lower() == "new":
            # New Server first; existing sources stay as fallback.
            chain = [lambda: self._dl_newserver(url, plat)] + chain
        deadline = time.time() + 48
        for step in chain:
            if time.time() > deadline:
                break
            try:
                res = step()
            except Exception:
                res = None
            if res and (res.get("downloads") or res.get("photos")):
                if _dl_key_ok(qs):
                    _dl_stamp_key(res, (qs.get("key") or [""])[0].strip())
                return self._send(200, res)
        return self._send(200, {
            "success": False,
            "error": "We could not fetch that link. It may be private "
                     "or removed - check the link and try again."})


    def _action_vehicle(self, qs):
        rc = (qs.get("rc") or [""])[0].strip().upper()[:20]
        if not rc:
            return self._send(400, {"error": "Missing rc"})
        try:
            with _fetch(VEHICLE_API + urllib.parse.quote(rc, safe=""),
                        timeout=30) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            # The upstream reports "not found" as HTTP 500 with a JSON
            # error body — pass that body through (the old proxy route
            # delivered it as a 200, and the page reads data.error).
            try:
                raw = e.read()
            except Exception:
                raw = b""
        except Exception:
            return self._send(502, {"error": "Service unavailable"})
        try:
            data = json.loads(raw.decode("utf-8", "ignore"))
        except Exception:
            return self._send(502, {"error": "Service unavailable"})
        if isinstance(data, dict) and isinstance(data.get("error"), str) \
                and "http" in data["error"]:
            # The upstream's error text names its own backend — never
            # relay source URLs; the page shows this message as-is.
            data["error"] = "No details found for this RC number."
        return self._send(200, data)

    def _action_vpnpayload(self):
        try:
            with _fetch(VPN_PAYLOAD, timeout=25) as r:
                body = r.read().decode("utf-8", "ignore")
            return self._send_text(200, body)
        except Exception:
            return self._send(502, {"error": "Service unavailable"})

    # ---------- POST ----------
    def do_POST(self):
        if _hz_blocked(self) or _hz_rate(self): return
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        action = (qs.get("action") or [""])[0].strip().lower()
        body = self._read_json()
        if body is None:
            return self._send(400, {"error": "Bad request"})
        try:
            if action == "numinfo":
                return self._action_numinfo(body)
            if action == "ig":
                return self._action_ig(body)
            if action == "earnrun":
                return self._action_earnrun(body)
            if action == "aichat":
                return self._action_aichat(body)
            return self._send(400, {"error": "Unknown action"})
        except Exception:
            return self._send(502, {"error": "Service unavailable"})

    def _action_numinfo(self, body):
        number = re.sub(r"\D", "", str(body.get("number") or ""))[:15]
        if not number:
            return self._send(400, {"success": False,
                                    "message": "Missing number"})
        try:
            req = urllib.request.Request(
                NUMINFO_API,
                data=json.dumps({"number": number}).encode(),
                headers={"Content-Type": "application/json",
                         "User-Agent": UA}, method="POST")
            with urllib.request.urlopen(req, timeout=45) as r:
                try:
                    raw = r.read()
                except Exception as e:
                    raw = getattr(e, "partial", b"") or b""
                data = json.loads(raw.decode("utf-8", "ignore"))
            return self._send(200, data)
        except Exception:
            return self._send(502, {"success": False,
                                    "message": "Lookup service unavailable"})

    def _action_ig(self, body):
        url = str(body.get("url") or "").strip()
        if not url or "instagram.com" not in url:
            return self._send(400, {"success": False,
                                    "message": "Please paste an Instagram link."})
        try:
            with _fetch(IG_TOOL + urllib.parse.quote(url, safe=""),
                        timeout=40) as r:
                html = r.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            try:
                html = e.read().decode("utf-8", "ignore")
            except Exception:
                html = ""
        except Exception:
            return self._send(502, {"success": False,
                                    "message": "Service unavailable"})
        vm = re.search(r'<a[^>]+href="([^"]+\.mp4[^"]*)"[^>]+download[^>]*>',
                       html)
        tm = re.search(r'<img[^>]+class="[^"]*img-thumbnail[^"]*"[^>]+src="([^"]+)"',
                       html)
        if not vm:
            return self._send(200, {"success": False,
                                    "message": "Unable to extract video. The URL might be private or invalid."})
        video = vm.group(1).replace("&amp;", "&").replace("&#038;", "&")
        thumb = (tm.group(1).replace("&amp;", "&").replace("&#038;", "&")
                 if tm else None)
        return self._send(200, {
            "success": True,
            "video": _media_url(video),
            "thumb": _media_url(thumb) if thumb else None,
        })

    def _action_earnrun(self, body):
        mobile = str(body.get("mobile") or "").strip()[:20]
        password = str(body.get("password") or "")[:100]
        if not mobile or not password:
            return self._send(400, {"ok": False, "step": "login",
                                    "msg": "Missing mobile or password"})
        cj = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(cj))

        def post(path, form, referer):
            req = urllib.request.Request(
                EARN_BASE + path,
                data=urllib.parse.urlencode(form).encode(), method="POST",
                headers={"User-Agent": UA,
                         "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                         "X-Requested-With": "XMLHttpRequest",
                         "Origin": EARN_BASE, "Referer": EARN_BASE + referer})
            with opener.open(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8", "ignore"))

        try:
            with opener.open(urllib.request.Request(
                    EARN_BASE + "/login/index", headers={"User-Agent": UA}),
                    timeout=30) as r:
                r.read()
        except Exception:
            pass  # session cookie is best-effort; the login POST decides
        try:
            login = post("/login/index",
                         {"mobile": mobile, "password": password,
                          "_token": EARN_TOKEN}, "/login/index")
        except Exception:
            return self._send(502, {"ok": False, "step": "login",
                                    "msg": "Service unavailable"})
        if login.get("code") != 200:
            return self._send(200, {"ok": False, "step": "login",
                                    "code": login.get("code"),
                                    "msg": login.get("msg") or "Login failed"})
        try:
            task = post("/task/dayreceive", {"level_id": 1}, "/task/mytask")
        except Exception:
            return self._send(502, {"ok": False, "step": "task",
                                    "msg": "Service unavailable"})
        if task.get("code") != 200:
            return self._send(200, {"ok": False, "step": "task",
                                    "code": task.get("code"),
                                    "msg": task.get("msg") or "Task request failed"})
        tdata = task.get("data") or {}
        task_id = tdata.get("task_id")
        if not task_id:
            return self._send(200, {"ok": False, "step": "task",
                                    "msg": "No task ID returned."})
        title = (tdata.get("trailer") or {}).get("title", "")
        try:
            fin = post("/task/finish", {"id": task_id}, "/task/mytask")
        except Exception:
            return self._send(502, {"ok": False, "step": "finish",
                                    "msg": "Service unavailable"})
        if fin.get("code") != 200:
            return self._send(200, {"ok": False, "step": "finish",
                                    "code": fin.get("code"),
                                    "msg": fin.get("msg") or "Finish failed"})
        return self._send(200, {"ok": True, "task_id": task_id,
                                "title": title})

    # ---------- Ramzan / Mail123 / TTS tools (added 2026-11-30) ----------
    def _json_get(self, url, timeout=40):
        with _fetch(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "ignore"))

    def _alldl_fetch(self, url):
        """Generic page fetcher core, shared by action=alldl and the
        unified mode=dl fallback: returns (title, formats) with every
        download already on this site's own dlfile relay, or None
        when the fetcher found no media. Transport errors raise."""
        data = self._json_get(RAMZAN_API + "/downloader/fetch?url=" +
                              urllib.parse.quote(url, safe=""), timeout=20)
        info = data.get("video_info") or {}
        formats = []
        for f in info.get("available_formats") or []:
            dl = str(f.get("download_url") or "")
            q = urllib.parse.parse_qs(urllib.parse.urlparse(dl).query)
            fmt = (q.get("format") or ["best"])[0]
            ext = (q.get("ext") or [f.get("extension") or "mp4"])[0]
            own = ("/api/tools?action=dlfile&u=" +
                   urllib.parse.quote(url, safe="") +
                   "&format=" + urllib.parse.quote(fmt, safe="") +
                   "&ext=" + urllib.parse.quote(ext, safe=""))
            formats.append({"quality": str(f.get("quality") or "Video"),
                            "type": str(f.get("type") or "video"),
                            "ext": ext, "dl": own})
        if not formats:
            return None
        return str(info.get("title") or "Media File"), formats

    def _action_alldl(self, qs):
        url = (qs.get("url") or [""])[0].strip()[:2000]
        if not url.startswith(("http://", "https://")):
            return self._send(400, {"success": False,
                                    "message": "Please paste a video link."})
        try:
            got = self._alldl_fetch(url)
        except Exception:
            return self._send(502, {"success": False,
                                    "message": "Downloader is busy. Please try again."})
        if not got:
            return self._send(200, {"success": False,
                                    "message": "No download found for this link. Check the link and try again."})
        title, formats = got
        return self._send(200, {"success": True,
                                "title": title,
                                "formats": formats})

    def _action_dlfile(self, qs):
        url = (qs.get("u") or [""])[0].strip()[:2000]
        fmt = re.sub(r"[^A-Za-z0-9_-]", "", (qs.get("format") or ["best"])[0])[:30] or "best"
        ext = re.sub(r"[^A-Za-z0-9]", "", (qs.get("ext") or ["mp4"])[0])[:10] or "mp4"
        if not url.startswith(("http://", "https://")):
            return self._send(400, {"error": "Bad request"})
        upstream = (RAMZAN_API + "/downloader/download-file?url=" +
                    urllib.parse.quote(url, safe="") +
                    "&format=" + fmt + "&ext=" + ext)
        raw = (qs.get("name") or [""])[0]
        dl_name = re.sub(r"[^A-Za-z0-9._-]", "_", raw)[:90].strip("._") \
            or ("download." + ext)
        if "." not in dl_name:
            dl_name += "." + ext
        return self._relay(upstream, dl_name=dl_name)

    def _action_style(self, qs):
        text = (qs.get("text") or [""])[0].strip()[:60]
        if not text:
            return self._send(400, {"success": False,
                                    "message": "Please type a name or text."})
        try:
            data = self._json_get(RAMZAN_API + "/style?text=" +
                                  urllib.parse.quote(text, safe=""), timeout=40)
        except Exception:
            return self._send(502, {"success": False,
                                    "message": "Style service is busy. Please try again."})
        styles = [{"name": str(x.get("name") or ""),
                   "category": str(x.get("category") or ""),
                   "result": str(x.get("result") or "")}
                  for x in (data.get("data") or []) if x.get("result")]
        if not styles:
            return self._send(200, {"success": False,
                                    "message": "No styles returned. Try another text."})
        return self._send(200, {"success": True, "total": len(styles),
                                "styles": styles})

    # ----- temp mail: 3 services, one normalized shape -----
    def _tempmail_svc(self, qs):
        svc = (qs.get("svc") or ["mail123"])[0]
        return svc if svc in ("mail123", "catchmail", "grabmail") else "mail123"

    def _tempmail_local(self):
        import random
        words = ("swift", "bright", "magic", "happy", "clever", "rapid",
                 "silent", "golden", "cosmic", "gentle")
        animals = ("fox", "loup", "tiger", "eagle", "whale", "panda",
                   "wolf", "lion", "bear", "hawk")
        return "%s-%s-%d" % (random.choice(words), random.choice(animals),
                             random.randint(1000, 9999))

    def _otp_from(self, text):
        if not text:
            return None
        m = re.search(r"\b(\d{4,8})\b", str(text))
        return m.group(1) if m else None

    def _action_tempmail_new(self, qs):
        svc = self._tempmail_svc(qs)
        if svc == "catchmail":
            return self._send(200, {"success": True, "svc": svc,
                                    "address": self._tempmail_local() +
                                    "@catchmail.io",
                                    "expires_in_days": 7})
        if svc == "grabmail":
            import random
            return self._send(200, {"success": True, "svc": svc,
                                    "address": self._tempmail_local() + "@" +
                                    random.choice(GRAB_DOMAINS),
                                    "expires_in_days": 5})
        try:
            data = self._json_get(MAIL_API + "/new", timeout=30)
        except Exception:
            return self._send(502, {"success": False,
                                    "message": "Temp mail is busy. Please try again."})
        if not data.get("address"):
            return self._send(502, {"success": False,
                                    "message": "Could not create an address. Please try again."})
        return self._send(200, {"success": True, "svc": svc,
                                "address": data["address"],
                                "expires_in_days": data.get("expires_in_days")})

    def _tempmail_email(self, qs):
        email = (qs.get("email") or [""])[0].strip()[:120]
        if "@" not in email or "/" in email or ".." in email:
            return None
        return email

    def _action_tempmail_inbox(self, qs):
        email = self._tempmail_email(qs)
        if not email:
            return self._send(400, {"success": False, "message": "Bad email"})
        svc = self._tempmail_svc(qs)
        if svc in ("catchmail", "grabmail"):
            base = CATCH_API if svc == "catchmail" else GRAB_API
            try:
                data = self._json_get(base + "/mailbox?address=" +
                                      urllib.parse.quote(email, safe=""),
                                      timeout=30)
            except Exception:
                return self._send(502, {"success": False,
                                        "message": "Inbox is busy. Please try again."})
            msgs = []
            for m in (data.get("messages") or []):
                frm = m.get("from") or ""
                if isinstance(frm, dict):
                    frm = frm.get("address") or frm.get("name") or ""
                msgs.append({"id": m.get("id"), "from": frm,
                             "subject": m.get("subject") or "(no subject)",
                             "date": m.get("date"),
                             "otp_code": self._otp_from(m.get("subject"))})
            return self._send(200, {"success": True, "svc": svc,
                                    "count": len(msgs), "messages": msgs})
        try:
            data = self._json_get(MAIL_API + "/" +
                                  urllib.parse.quote(email, safe="@") +
                                  "/messages", timeout=30)
        except Exception:
            return self._send(502, {"success": False,
                                    "message": "Inbox is busy. Please try again."})
        return self._send(200, {"success": True, "svc": svc,
                                "count": data.get("count", 0),
                                "messages": data.get("messages") or []})

    def _action_tempmail_msg(self, qs):
        email = self._tempmail_email(qs)
        mid = re.sub(r"[^A-Za-z0-9_.-]", "", (qs.get("id") or [""])[0])[:80]
        if not email or not mid:
            return self._send(400, {"success": False, "message": "Bad request"})
        svc = self._tempmail_svc(qs)
        if svc in ("catchmail", "grabmail"):
            base = CATCH_API if svc == "catchmail" else GRAB_API
            try:
                data = self._json_get(base + "/message/" + mid +
                                      "?mailbox=" +
                                      urllib.parse.quote(email, safe=""),
                                      timeout=30)
            except Exception:
                return self._send(502, {"success": False,
                                        "message": "Message is busy. Please try again."})
            body = data.get("body") if isinstance(data.get("body"), dict) else {}
            frm = data.get("from") or ""
            if isinstance(frm, dict):
                frm = frm.get("address") or frm.get("name") or ""
            return self._send(200, {
                "success": True, "svc": svc, "from": frm,
                "subject": data.get("subject") or "(no subject)",
                "date": data.get("date"),
                "text": body.get("text") or data.get("text") or "",
                "html": body.get("html") or data.get("html") or ""})
        try:
            data = self._json_get(MAIL_API + "/" +
                                  urllib.parse.quote(email, safe="@") +
                                  "/messages/" +
                                  urllib.parse.quote(mid, safe=""),
                                  timeout=30)
        except Exception:
            return self._send(502, {"success": False,
                                    "message": "Message is busy. Please try again."})
        # mail123 wraps the message: {success, message: {text, html, ...}}
        m = data.get("message") if isinstance(data, dict) else None
        if not isinstance(m, dict):
            m = data if isinstance(data, dict) else {}
        frm = m.get("from") or ""
        if isinstance(frm, dict):
            frm = frm.get("address") or frm.get("name") or ""
        return self._send(200, {
            "success": True, "svc": svc, "from": frm,
            "subject": m.get("subject") or "(no subject)",
            "date": m.get("date"),
            "text": m.get("text") or "",
            "html": m.get("html") or "",
            "otp_code": m.get("otp_code")})

    def _action_ttsvoices(self):
        try:
            data = self._json_get(TTS_API + "voices", timeout=30)
        except Exception:
            return self._send(502, {"success": False,
                                    "message": "Voices are busy. Please try again."})
        voices = [{"name": v.get("name"),
                   "display": v.get("display_name") or v.get("name"),
                   "locale": v.get("locale_name") or "",
                   "gender": v.get("gender") or "",
                   "label": "%s — %s (%s)" % (v.get("display_name") or v.get("name"),
                                              v.get("locale_name") or "",
                                              v.get("gender") or "")}
                  for v in (data.get("voices") or []) if v.get("name")]
        return self._send(200, {"success": True, "voices": voices})

    def _mode_tts(self, qs):
        text = (qs.get("text") or [""])[0].strip()[:600]
        voice = (qs.get("voice") or ["en-US-Olivia:MAI-Voice-2-Flash"])[0].strip()[:80]
        if not text:
            return self._send(400, {"error": "Missing text"})
        upstream = (TTS_API + "?text=" + urllib.parse.quote(text, safe="") +
                    "&voice=" + urllib.parse.quote(voice, safe=""))
        return self._relay(upstream)

    def _mode_knight(self, qs):
        path = (qs.get("path") or [""])[0].strip()
        flat = {}
        for k, v in qs.items():
            if k in ("mode", "path", "apikey"):
                continue
            if v:
                flat[k] = v[0]
        if path.startswith("/files/"):
            _bn = path.rsplit("/", 1)[-1]
            _bn = "".join(c for c in _bn
                          if c.isalnum() or c in "._-")[:80]
            return self._relay(KNIGHT_UP + path,
                               dl_name=_bn or "download.mp4")
        if path not in KNIGHT_ALLOWED:
            return self._send(400, {"success": False, "error": "Unknown endpoint"})
        flat["apikey"] = KNIGHT_KEY
        url = KNIGHT_UP + path + "?" + urllib.parse.urlencode(flat)
        try:
            resp = _fetch(url, {"User-Agent": UA, "Accept": "*/*"}, timeout=55)
            with resp:
                body = resp.read()
                ctype = resp.headers.get("Content-Type") or "application/octet-stream"
                code = resp.status
        except urllib.error.HTTPError as e:
            try:
                body = e.read()
            except Exception:
                body = b""
            ctype = (e.headers.get("Content-Type") if e.headers else None) or "application/octet-stream"
            code = e.code
        except Exception:
            return self._send(502, {"success": False, "error": "Upstream failed"})
        if "json" in ctype or "text" in ctype:
            text = body.decode("utf-8", "ignore")
            text = text.replace("https://knightbotapi.stream/files/",
                                "/api/tools?mode=hub&path=/files/")
            text = text.replace('"/files/', '"/api/tools?mode=hub&path=/files/')
            text = text.replace("https://knightbotapi.stream", "")
            text = text.replace("KnightBot", "HamzaEditz")
            text = text.replace("knightbot", "hamzaeditz")
            body = text.encode()
        return self._send_text(code, body, ctype)

    def _action_aichat(self, body):
        model = str(body.get("model") or "").strip()
        if model != "worm-ai" and model not in AI_MODELS:
            model = AI_MODELS[0]
        raw = body.get("messages")
        if not isinstance(raw, list) or not raw:
            return self._send(400, {"success": False,
                                    "message": "Please type a message."})
        messages = []
        for m in raw[-12:]:
            if not isinstance(m, dict):
                continue
            role = str(m.get("role") or "user").strip().lower()
            if role not in ("user", "assistant", "system"):
                role = "user"
            content = str(m.get("content") or "").strip()[:4000]
            if content:
                messages.append({"role": role, "content": content})
        if not messages or messages[-1]["role"] != "user":
            return self._send(400, {"success": False,
                                    "message": "Please type a message."})
        if model == "worm-ai":
            try:
                data = self._json_get(
                    RAMZAN_API + "/ai/chat?text=" +
                    urllib.parse.quote(messages[-1]["content"], safe=""),
                    timeout=50)
                reply = str(data.get("text_response") or "").strip()
            except Exception:
                reply = ""
            if not reply:
                return self._send(502, {"success": False,
                                        "message": "AI is busy right now. Please try again in a moment."})
            return self._send(200, {"success": True, "model": model,
                                    "reply": reply})
        payload = {"model": model, "messages": messages, "stream": False,
                   "options": {"num_predict": 512, "temperature": 0.7}}
        try:
            req = urllib.request.Request(
                AI_BASE + "/api/chat",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json",
                         "User-Agent": UA}, method="POST")
            with urllib.request.urlopen(req, timeout=55) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
        except Exception:
            return self._send(502, {"success": False,
                                    "message": "AI is busy right now. Please try again in a moment."})
        reply = str((data.get("message") or {}).get("content") or "").strip()
        if not reply:
            return self._send(502, {"success": False,
                                    "message": "AI returned no answer. Please try again."})
        return self._send(200, {"success": True, "model": model,
                                "reply": reply})

    def do_OPTIONS(self):
        self._send(204, {})

    def log_message(self, *args):
        pass
