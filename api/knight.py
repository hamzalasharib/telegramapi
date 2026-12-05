"""API Hub proxy for api-hub.html.
Forwards whitelisted GET routes to the upstream API service with the
shared key added server-side, so the page (and its visitors) only ever
talk to hamzaeditz.tech. JSON file links that point at the upstream
host are rewritten back through this proxy.
"""
import json, urllib.request, urllib.parse, urllib.error
from http.server import BaseHTTPRequestHandler

UP = "https://knightbotapi.stream"
KEY = "knight"

ALLOWED = {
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


def _hz_blocked(h):
    """Origin lock: only pages on Hamza's own domains may call this API."""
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
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if _hz_blocked(self):
            return
        q = urllib.parse.urlparse(self.path).query
        params = urllib.parse.parse_qs(q)
        path = (params.pop("path", [""])[0] or "").strip()
        flat = {k: v[0] for k, v in params.items() if k != "apikey"}
        if path.startswith("/files/"):
            target = UP + path
        elif path in ALLOWED:
            flat["apikey"] = KEY
            target = UP + path + "?" + urllib.parse.urlencode(flat)
        else:
            self._send(400, b'{"success":false,"error":"Unknown endpoint"}',
                       "application/json")
            return
        req = urllib.request.Request(target, headers={"User-Agent": "HamzaEditz/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=55) as r:
                body = r.read()
                ctype = r.headers.get("Content-Type") or "application/octet-stream"
                code = r.status
        except urllib.error.HTTPError as e:
            body = e.read()
            ctype = e.headers.get("Content-Type") if e.headers else None
            ctype = ctype or "application/octet-stream"
            code = e.code
        except Exception:
            self._send(502, b'{"success":false,"error":"Upstream failed"}',
                       "application/json")
            return
        if "json" in ctype or "text" in ctype:
            text = body.decode("utf-8", "ignore")
            text = text.replace("https://knightbotapi.stream/files/",
                                "/api/knight?path=/files/")
            text = text.replace('"\/files\/', '"/api/knight?path=/files/')
            text = text.replace('"/files/', '"/api/knight?path=/files/')
            text = text.replace("https://knightbotapi.stream", "")
            body = text.encode()
        self._send(code, body, ctype)
