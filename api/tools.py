"""Tools catalog API + generic tool proxies for hamzaeditz.tech.

GET /api/tools (no action) returns every tool as clean JSON (name, short
description, page URL, icon, colours, whether it has its own API). A
future HamzaEditz app builds its home screen straight from this list;
the website and the app stay in sync because both read the same source
of truth.

Proxy actions (added 2026-11-29, "har tool main meri api" job): pages
that used to call third-party APIs straight from the browser now call
these actions instead, so upstream hosts/endpoints exist only here.
  GET  /api/tools?action=sms&number=<n>            -> SMS tool upstream
  GET  /api/tools?action=vehicle&rc=<plate>        -> vehicle details
  GET  /api/tools?action=vpnpayload                -> VPN payload (text)
  POST /api/tools?action=numinfo {number}          -> India number lookup
  POST /api/tools?action=ig {url}                  -> Instagram extractor
  POST /api/tools?action=earnrun {mobile,password} -> earn-site chain
  POST /api/tools?action=aichat {model,messages}   -> AI chat (own models)
  GET  /api/tools?mode=media&u=<base64url>         -> media relay
Error bodies are neutral: no upstream host or endpoint is ever named.
"""
import base64, http.cookiejar, json, re, urllib.request, urllib.parse, urllib.error
from http.server import BaseHTTPRequestHandler

BASE = "https://hamzaeditz.tech/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
CHUNK = 65536

TOOLS = [
    {"id": "dhunn", "name": "Dhunn Music Player", "desc": "Music player with synced lyrics, art designs and themes.",
     "page": "dhunn.html", "icon": "music", "colors": ["#f59e0b", "#8b5cf6"], "new": True, "api": None},
    {"id": "rdp-latest", "name": "New RDP — Latest Method", "desc": "Latest free RDP method — video guide and ready-made code.",
     "page": "rdp-latest.html", "icon": "monitor", "colors": ["#8b5cf6", "#ec4899"], "new": True, "api": None},
    {"id": "domicile", "name": "Domicile Verify", "desc": "Check a Punjab domicile record by CNIC.",
     "page": "domicile.html", "icon": "shield", "colors": ["#22c55e", "#84cc16"], "new": True, "api": "/api/verify"},
    {"id": "jazz-claimer", "name": "Jazz Shake N Win Claimer", "desc": "Claim daily Jazz Shake N Win rewards with OTP login.",
     "page": "jazz-claimer.html", "icon": "zap", "colors": ["#ef4444", "#f97316"], "new": True, "api": "/api/jazz"},
    {"id": "tiktok", "name": "TikTok Downloader", "desc": "Download TikTok videos without watermark.",
     "page": "tiktokmenu.html", "icon": "download", "colors": ["#ec4899", "#8b5cf6"], "new": False, "api": "/api/tiktok"},
    {"id": "youtube", "name": "YouTube Downloader", "desc": "Download YouTube videos in any quality.",
     "page": "youtube.html", "icon": "play", "colors": ["#ef4444", "#b91c1c"], "new": True, "api": "/api/youtube"},
    {"id": "spotify", "name": "Spotify Downloader", "desc": "Convert Spotify tracks to MP3.",
     "page": "spotify.html", "icon": "music", "colors": ["#22c55e", "#0ea5e9"], "new": False, "api": "/api/spot"},
    {"id": "image", "name": "AI Image Generator", "desc": "Generate AI images from a text prompt.",
     "page": "image.html", "icon": "image", "colors": ["#f43f5e", "#f59e0b"], "new": False, "api": "/api/image"},
    {"id": "aichat", "name": "AI Chat", "desc": "Chat with AI — pick a model and ask anything.",
     "page": "aichat.html", "icon": "message-circle", "colors": ["#6D28D9", "#7C3AED"], "new": True, "api": "/api/tools"},
    {"id": "tv", "name": "Jazz TV", "desc": "Watch live TV channels.",
     "page": "TvChannels.html", "icon": "tv", "colors": ["#10b981", "#84cc16"], "new": False, "api": "/api/tv"},
    {"id": "hadith", "name": "Hadith Collection", "desc": "Search Hadith by book and chapter.",
     "page": "hadith.html", "icon": "book", "colors": ["#eab308", "#f97316"], "new": False, "api": "/api/hadith"},
    {"id": "rdp", "name": "Free Windows RDP", "desc": "Step-by-step guide for a free Windows RDP.",
     "page": "RdpMethod.html", "icon": "monitor", "colors": ["#8b5cf6", "#ec4899"], "new": False, "api": None},
    {"id": "sms", "name": "SMS Tool", "desc": "Fast SMS utility.",
     "page": "smsbomber.html", "icon": "send", "colors": ["#f97316", "#ef4444"], "new": False, "api": None},
    {"id": "about", "name": "About the Creator", "desc": "About Hamza Shafiq.",
     "page": "about.html", "icon": "user", "colors": ["#0ea5e9", "#6366f1"], "new": False, "api": None},
]

# ---------------------------------------------------------------- proxies
SMS_API = "https://shadowscriptz.xyz/shadowapisv4/smsbomberapi.php?number="
VEHICLE_API = "https://vehicle-eight-vert.vercel.app/api?rc="
NUMINFO_API = "https://jsr-number-info.onrender.com/lookup"
IG_TOOL = "https://snapdownloader.com/tools/instagram-reels-downloader/download?url="
VPN_PAYLOAD = ("https://gist.githubusercontent.com/juanitoprosniff/"
               "c1e684fdbd79b6bd4345c7eeea126d5c/raw")
AI_BASE = "http://108.181.196.208:11434"
AI_MODELS = ("llama3.2:latest", "llava:7b", "llava:latest")
EARN_BASE = "https://bestvideo.shop"
EARN_TOKEN = "iQwIg9vxlAqBXd2XHQeMyMdxhgulZiZaHACpwHlm"
MEDIA_HOST_SUFFIXES = ("cdninstagram.com", "fbcdn.net", "snapdownloader.com",
                       "instagram.com")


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

    def _relay(self, url):
        headers = {"User-Agent": UA, "Accept": "*/*"}
        rng = self.headers.get("Range")
        if rng:
            headers["Range"] = rng
        try:
            resp = _fetch(url, headers, timeout=30)
        except urllib.error.HTTPError as e:
            return self._send(e.code, {"error": "Media unavailable"})
        except Exception:
            return self._send(502, {"error": "Media unavailable"})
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
        try:
            if mode == "media":
                return self._mode_media(qs)
            if action == "sms":
                return self._action_sms(qs)
            if action == "vehicle":
                return self._action_vehicle(qs)
            if action == "vpnpayload":
                return self._action_vpnpayload()
            if action:
                return self._send(400, {"error": "Unknown action"})
            return self._catalog()
        except Exception:
            return self._send(502, {"error": "Service unavailable"})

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
        return self._relay(u)

    def _action_sms(self, qs):
        number = re.sub(r"[^0-9+]", "", (qs.get("number") or [""])[0])[:20]
        if not number:
            return self._send(400, {"status": "error",
                                    "message": "Missing number"})
        try:
            with _fetch(SMS_API + urllib.parse.quote(number, safe="+"),
                        timeout=40) as r:
                body = r.read().decode("utf-8", "ignore")
            return self._send_text(200, body, "application/json")
        except Exception:
            return self._send(502, {"status": "error",
                                    "message": "Service unavailable"})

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
                data = json.loads(r.read().decode("utf-8", "ignore"))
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

    def _action_aichat(self, body):
        model = str(body.get("model") or "").strip()
        if model not in AI_MODELS:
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
