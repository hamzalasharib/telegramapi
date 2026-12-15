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

Merge fix (2026-12-02): YouTube serves every quality above 360p as a
separate silent video stream plus a separate audio stream, and the old
page handed the silent stream to the user as-is. Now the formats list
rewrites each video-only entry (up to ~100 MB) into a "mode=merge"
link: the function downloads the video stream and the matching audio
stream (M4A/AAC for MP4, Opus for WebM/AV1) and muxes them with ffmpeg
stream copy — no re-encode, so it stays fast. Video-only entries too
big to merge inside the function limit keep their direct link and get
an honest "no audio" tag in the label. The old "MP3" entries were raw
Opus/WebM bytes wearing an .mp3 name; they are replaced by one real
MP3 entry served by "mode=mp3", which transcodes the audio stream to
MP3 with libmp3lame. ffmpeg comes from the imageio-ffmpeg pip package
(requirements.txt), with the system ffmpeg as a fallback.
"""
import base64
import http.client
import json
import os
import re
import shutil
import subprocess
import tempfile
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
    ext = ("webm" if ("WEBM" in up or "OPUS" in up) else "mp3" if "MP3" in up
           else "m4a" if "M4A" in up else "mp4")
    slug = re.sub(r"[^A-Za-z0-9]+", "-", label).strip("-") or "video"
    return "%s-%s.%s" % (_video_id(video_url), slug, ext)


def _rewrite_downloads(video_url, formats):
    for f in formats:
        if f.get("download"):
            f["download"] = _dl_url(f["download"],
                                    _relay_name(video_url, f))
    return formats


# ---------------------------------------------------------------- merge/mp3

MERGE_MAX_MB = 100.0          # bigger video-only files keep a direct link
DL_CAP_VIDEO = 220 * 1024 * 1024
DL_CAP_AUDIO = 90 * 1024 * 1024
_FFMPEG = False               # False = not looked up yet, None = unavailable


def _ffmpeg_exe():
    global _FFMPEG
    if _FFMPEG is False:
        _FFMPEG = None
        try:
            import imageio_ffmpeg
            _FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            _FFMPEG = shutil.which("ffmpeg")
    return _FFMPEG


def _b64e(s):
    return base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")


def _b64d(s):
    return base64.urlsafe_b64decode(
        (s + "=" * (-len(s) % 4)).encode()).decode()


def _merge_url(v_raw, a_raw, fname):
    return ("/api/youtube?mode=merge&v=" + _b64e(v_raw) + "&a="
            + _b64e(a_raw) + "&name=" + urllib.parse.quote(fname))


def _mp3_url(a_raw, fname):
    return ("/api/youtube?mode=mp3&a=" + _b64e(a_raw)
            + "&name=" + urllib.parse.quote(fname))


def _raw_from_dl(dl):
    """Recover the original media URL hidden inside a mode=dl link."""
    if not dl or "mode=dl" not in dl:
        return None
    try:
        qs = parse_qs(urlparse(dl).query)
        return _b64d((qs.get("u", [""])[0] or "").strip())
    except Exception:
        return None


def _itag_from_raw(u):
    m = re.search(r"[?&](?:tg|itag)=(\d+)", u or "")
    return int(m.group(1)) if m else 0


def _size_mb(s):
    m = re.search(r"([\d.]+)\s*(GB|MB|KB)", (s or "").upper())
    if not m:
        return None
    v = float(m.group(1))
    return v * 1024 if m.group(2) == "GB" else v / 1024.0 \
        if m.group(2) == "KB" else v


def _merge_name(video_url, fmt, ext):
    label = fmt.get("label") or "video"
    slug = re.sub(r"[^A-Za-z0-9]+", "-", label).strip("-") or "video"
    return "%s-%s.%s" % (_video_id(video_url), slug, ext)


def _postprocess(video_url, formats):
    """Point video-only formats at the merge endpoint (with the best
    matching audio stream) and swap the fake MP3 entries for one real
    MP3. Any failure here must never break the plain formats list."""
    try:
        raws = {}
        audio = {}
        for f in formats:
            raw = _raw_from_dl(f.get("download"))
            if not raw:
                continue
            raws[id(f)] = raw
            itag = _itag_from_raw(raw)
            if itag in (140, 251) and itag not in audio:
                audio[itag] = raw
        out = []
        mp3_done = False
        for f in formats:
            up = (f.get("label") or "").upper()
            if up.startswith("MP3"):
                # snapyt's "MP3" rows are raw Opus bytes, not MP3.
                if not mp3_done and (251 in audio or 140 in audio):
                    src = audio.get(251) or audio.get(140)
                    out.append({
                        "fmt": 900,
                        "label": "MP3 Audio",
                        "size": "",
                        "kind": "audio",
                        "download": _mp3_url(
                            src, _video_id(video_url) + "-MP3-Audio.mp3"),
                    })
                    mp3_done = True
                continue
            raw = raws.get(id(f))
            if raw and (f.get("kind") or "") == "video-only":
                size = _size_mb(f.get("size"))
                is_mp4 = "MP4" in up and "WEBM" not in up
                is_av1 = "AV1" in up
                if size is not None and size > MERGE_MAX_MB:
                    # Direct MP4 streams 403 upstream; when the same
                    # quality exists as WEBM, drop the dead MP4 entry
                    # instead of offering a button that cannot work.
                    q = re.match(r"\s*(\d+p\d*)", f.get("label") or "")
                    if is_mp4 and not is_av1 and q and any(
                            (g.get("label") or "").startswith(q.group(1))
                            and "WEBM" in (g.get("label") or "").upper()
                            for g in formats):
                        continue
                    f["label"] = (f.get("label") or "Video") + " · no audio"
                elif is_mp4 and not is_av1 and 251 in audio:
                    # Upstream MP4 video streams currently 403 on
                    # download; the same quality merged as WEBM with
                    # Opus audio works, so offer that, honestly
                    # labelled, instead of a dead MP4 button.
                    f["label"] = (f.get("label") or "Video").replace(
                        "MP4", "WEBM")
                    f["download"] = _merge_url(
                        raw, audio[251],
                        _merge_name(video_url, f, "webm"))
                    f["kind"] = "video+audio"
                elif is_mp4 and not is_av1 and 140 in audio:
                    f["download"] = _merge_url(
                        raw, audio[140],
                        _merge_name(video_url, f, "mp4"))
                    f["kind"] = "video+audio"
                elif (not is_mp4 or is_av1) and 251 in audio:
                    f["download"] = _merge_url(
                        raw, audio[251],
                        _merge_name(video_url, f, "webm"))
                    f["kind"] = "video+audio"
            out.append(f)
        if not mp3_done and (251 in audio or 140 in audio):
            src = audio.get(251) or audio.get(140)
            out.append({
                "fmt": 900,
                "label": "MP3 Audio",
                "size": "",
                "kind": "audio",
                "download": _mp3_url(
                    src, _video_id(video_url) + "-MP3-Audio.mp3"),
            })
        return out
    except Exception:
        return formats


def _valid_media_url(u):
    """Same allow-list as the plain relay: snapyt force-download links
    and direct googlevideo streams, nothing else."""
    try:
        p = urlparse(u)
    except Exception:
        return False
    if p.scheme != "https":
        return False
    if (p.hostname == "www.snapyt.app"
            and p.path == "/wp-admin/admin-ajax.php"
            and "action=snapyt_force_download" in p.query):
        return True
    return ((p.hostname or "").endswith(".googlevideo.com")
            and p.path == "/videoplayback")


def _fetch_to_file(u, path, cap):
    """Download a media stream to disk. urllib reads can end early
    without an error when a connection is cut mid-body, which would
    silently produce a short file — so track the expected length and
    resume with Range requests until the file is complete."""
    headers = {"User-Agent": UA, "Referer": SITE, "Accept": "*/*"}
    total = 0
    expected = None
    with open(path, "wb") as fh:
        for _ in range(10):
            h = dict(headers)
            if total:
                h["Range"] = "bytes=%d-" % total
            req = urllib.request.Request(u, headers=h)
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    if total and resp.status != 206:
                        fh.seek(0)
                        fh.truncate()
                        total = 0
                        expected = None
                    cr = resp.headers.get("Content-Range") or ""
                    m = re.search(r"/(\d+)\s*$", cr)
                    if m:
                        expected = int(m.group(1))
                    elif resp.status == 200 \
                            and resp.headers.get("Content-Length"):
                        expected = int(resp.headers["Content-Length"])
                    while True:
                        chunk = resp.read(CHUNK)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > cap:
                            raise RuntimeError("file too large to merge")
                        fh.write(chunk)
            except RuntimeError:
                raise
            except Exception:
                pass  # cut connection: loop resumes from `total`
            if expected is None or total >= expected:
                break
            time.sleep(0.7)
    if expected is not None and total < expected:
        raise RuntimeError("download incomplete")
    return total


def _run_ffmpeg(args, timeout=50):
    exe = _ffmpeg_exe()
    if not exe:
        raise RuntimeError("ffmpeg unavailable")
    p = subprocess.run([exe, "-v", "error"] + args,
                       capture_output=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(
            "ffmpeg failed: "
            + p.stderr.decode("utf-8", "ignore")[:200])


def fetch_formats(video_url):
    last = None
    partial = None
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
            # The preview page stream often cuts off before the audio
            # options at the bottom; without an audio stream the HD
            # formats cannot be merged, so treat that as a failed try
            # and fetch the page again.
            if any((f.get("kind") or "").startswith("audio")
                   for f in formats):
                return formats
            partial = formats
        except Exception as e:  # connection drops are routine on snapyt
            last = e
            time.sleep(1.2)
    if partial:
        return partial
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

    def _probe_ok(self, u):
        """True when the upstream media URL answers a 1-byte Range
        request with real media (not a JSON/HTML error body)."""
        headers = {"User-Agent": UA, "Referer": SITE,
                   "Accept": "*/*", "Range": "bytes=0-0"}
        try:
            resp = urllib.request.urlopen(
                urllib.request.Request(u, headers=headers), timeout=20)
        except Exception:
            return False
        with resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "application/json" in ctype or "text/html" in ctype:
                return False
            try:
                return resp.status in (200, 206) and bool(resp.read(1))
            except Exception:
                return False

    def _probe_reply(self, ok):
        if ok:
            return self._send({"success": True})
        return self._send(
            {"success": False,
             "error": "This download is unavailable right now. "
                      "Try another quality or link."}, 502)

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
        if not _valid_media_url(u):
            return self._send({"success": False, "error": "Bad request"}, 400)
        if (qs.get("probe", [""])[0] or "") == "1":
            return self._probe_reply(self._probe_ok(u))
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

    def _clean_name(self, qs, default):
        raw = (qs.get("name", [""])[0] or "").strip()
        return "".join(c for c in raw if c.isalnum() or c in "._-")[:90] \
            or default

    def _param_url(self, qs, key):
        v = (qs.get(key, [""])[0] or "").strip()
        if not v:
            return None
        try:
            return _b64d(v)
        except Exception:
            return None

    def _stream_file(self, path, fname, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(os.path.getsize(path)))
        self.send_header("Content-Disposition",
                         'attachment; filename="' + fname + '"')
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        with open(path, "rb") as fh:
            while True:
                chunk = fh.read(CHUNK)
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    break

    def _mode_merge(self, qs):
        """Download the video stream + audio stream and mux them with
        ffmpeg stream copy, then send the combined file. Like mode=dl
        this is exempt from the origin lock: both URLs are signed
        capability links and download taps may carry no Referer."""
        v = self._param_url(qs, "v")
        a = self._param_url(qs, "a")
        if not v or not a or not _valid_media_url(v) \
                or not _valid_media_url(a):
            return self._send({"success": False, "error": "Bad request"}, 400)
        if (qs.get("probe", [""])[0] or "") == "1":
            return self._probe_reply(
                self._probe_ok(v) and self._probe_ok(a))
        fname = self._clean_name(qs, "youtube-video.mp4")
        ext = ".webm" if fname.lower().endswith(".webm") else ".mp4"
        tmp = tempfile.mkdtemp(prefix="ytmerge-")
        try:
            vp = os.path.join(tmp, "v" + ext)
            ap = os.path.join(tmp, "a.bin")
            op = os.path.join(tmp, "out" + ext)
            _fetch_to_file(v, vp, DL_CAP_VIDEO)
            _fetch_to_file(a, ap, DL_CAP_AUDIO)
            args = ["-i", vp, "-i", ap, "-map", "0:v:0", "-map", "1:a:0",
                    "-c", "copy"]
            if ext == ".mp4":
                args += ["-movflags", "+faststart"]
            args.append(op)
            _run_ffmpeg(args)
            self._stream_file(op, fname,
                              "video/webm" if ext == ".webm" else "video/mp4")
        except Exception:
            try:
                return self._send(
                    {"success": False,
                     "error": "Merge failed — please try again."}, 502)
            except Exception:
                pass
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _mode_mp3(self, qs):
        """Transcode the audio stream to a real MP3 (libmp3lame)."""
        a = self._param_url(qs, "a")
        if not a or not _valid_media_url(a):
            return self._send({"success": False, "error": "Bad request"}, 400)
        if (qs.get("probe", [""])[0] or "") == "1":
            return self._probe_reply(self._probe_ok(a))
        fname = self._clean_name(qs, "youtube-audio.mp3")
        if not fname.lower().endswith(".mp3"):
            fname += ".mp3"
        tmp = tempfile.mkdtemp(prefix="ytmp3-")
        try:
            ap = os.path.join(tmp, "a.bin")
            op = os.path.join(tmp, "out.mp3")
            _fetch_to_file(a, ap, DL_CAP_AUDIO)
            _run_ffmpeg(["-i", ap, "-vn", "-c:a", "libmp3lame",
                         "-b:a", "192k", op])
            self._stream_file(op, fname, "audio/mpeg")
        except Exception:
            try:
                return self._send(
                    {"success": False,
                     "error": "MP3 conversion failed — please try again."},
                    502)
            except Exception:
                pass
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def do_GET(self):
        qs = parse_qs(urlparse(self.path).query)
        mode = (qs.get("mode", [""])[0] or "").strip().lower()
        if mode == "dl":
            return self._mode_dl(qs)
        if mode == "merge":
            return self._mode_merge(qs)
        if mode == "mp3":
            return self._mode_mp3(qs)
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
                    if not any((f.get("kind") or "").startswith("audio")
                               for f in formats):
                        # No audio stream parsed (truncated page): borrow
                        # the backup source's audio so HD merging and the
                        # MP3 option still work.
                        try:
                            extra = fetch_formats_ytultra(video_url)
                            formats += [
                                f for f in extra
                                if (f.get("kind") or "") == "audio"]
                        except Exception:
                            pass
                except Exception:
                    formats = fetch_formats_ytultra(video_url)
            formats = _rewrite_downloads(video_url, formats)
            formats = _postprocess(video_url, formats)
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
