"""Single-download worker: multi-connection Range downloading with pause/resume/retry.

How it works:
- HEAD (fallback: ranged GET) probes size + Accept-Ranges.
- If ranges supported and size known: file is pre-allocated in a `.part` file and
  N segment workers each write their byte range at the correct offset (pwrite-style
  via seek under a lock). Segment progress is persisted, so a crash/restart resumes
  exactly where it stopped.
- If ranges are NOT supported: single stream to `.part`, resume only if the server
  honours a Range request on resume; otherwise it restarts that file cleanly.
- On completion the `.part` file is atomically renamed and SHA-256 recorded.
"""
import os, time, threading, requests
from pathlib import Path
from ..database.models import Download, Segment
from ..utils.file_utils import filename_from_url, categorize, safe_path, unique_path, sha256_file
from ..utils.speed_calculator import SpeedCalculator

CHUNK = 64 * 1024
HEADERS = {"User-Agent": "HamzaDownloadManager/1.0"}

class Downloader:
    def __init__(self, download: Download, db, limiter, on_update=None, proxy=""):
        self.d = download; self.db = db; self.limiter = limiter
        self.on_update = on_update or (lambda d: None)
        self.proxy = {"http": proxy, "https": proxy} if proxy else None
        self._pause = threading.Event(); self._cancel = threading.Event()
        self.calc = SpeedCalculator(); self.segments: list[Segment] = []
        self._file_lock = threading.Lock(); self._fh = None

    # control
    def pause(self): self._pause.set()
    def resume_flag(self): self._pause.clear()
    def cancel(self): self._cancel.set(); self._pause.clear()
    @property
    def paused(self): return self._pause.is_set()
    @property
    def cancelled(self): return self._cancel.is_set()

    def probe(self):
        """Fill total_size / filename / supports_range. Returns True on success."""
        try:
            r = requests.head(self.d.url, headers=HEADERS, allow_redirects=True, timeout=20, proxies=self.proxy)
            if r.status_code >= 400 or "Content-Length" not in r.headers:
                r = requests.get(self.d.url, headers={**HEADERS, "Range": "bytes=0-0"}, stream=True, timeout=20, proxies=self.proxy)
                if r.status_code in (200, 206):
                    cr = r.headers.get("Content-Range", "")
                    if "/" in cr:
                        try: self.d.total_size = int(cr.rsplit("/", 1)[1])
                        except ValueError: pass
                    self.d.supports_range = r.status_code == 206
                    if not self.d.filename: self.d.filename = filename_from_url(self.d.url, r.headers)
                r.close(); return r.status_code < 400
            self.d.total_size = int(r.headers.get("Content-Length", 0))
            self.d.supports_range = "bytes" in r.headers.get("Accept-Ranges", "").lower()
            if not self.d.filename: self.d.filename = filename_from_url(self.d.url, r.headers)
            return True
        except requests.RequestException as e:
            self.d.error = str(e); return False

    def _prepare(self):
        download_dir = str(Path(self.d.filepath).parent) if self.d.filepath else ""
        if not self.d.filepath:
            base = Path(self.db.get_setting("download_dir")); base.mkdir(parents=True, exist_ok=True)
            target = safe_path(str(base), self.d.filename)
            if target.exists() and self.d.downloaded == 0: target = unique_path(target)
            self.d.filepath = str(target)
        self.d.category = categorize(self.d.filename)
        part = Path(self.d.filepath + ".part")
        part.parent.mkdir(parents=True, exist_ok=True)
        existing = self.db.get_segments(self.d.id)
        if existing and self.d.supports_range and part.exists():
            self.segments = existing
            self.d.downloaded = sum(s.downloaded for s in self.segments)
        else:
            self.db.clear_segments(self.d.id); self.segments = []
            n = max(1, self.d.connections) if (self.d.supports_range and self.d.total_size > 0) else 1
            if self.d.total_size > 0 and n > 1:
                step = self.d.total_size // n
                for i in range(n):
                    start = i * step; end = (start + step - 1) if i < n - 1 else self.d.total_size - 1
                    self.segments.append(Segment(self.d.id, i, start, end, 0))
            else:
                self.segments.append(Segment(self.d.id, 0, 0, self.d.total_size - 1 if self.d.total_size else -1, 0))
            self.db.save_segments(self.segments)
            with open(part, "wb") as f:
                if self.d.total_size > 0 and self.d.supports_range: f.truncate(self.d.total_size)
            self.d.downloaded = 0
        self.db.upsert_download(self.d)

    def _write_at(self, offset, data):
        with self._file_lock:
            self._fh.seek(offset); self._fh.write(data); self._fh.flush()

    def _segment_worker(self, seg: Segment):
        retries = 0; max_retries = int(self.db.get_setting("max_retries", "5"))
        while not self._cancel.is_set():
            if self._pause.is_set(): return
            pos = seg.start + seg.downloaded
            if seg.end >= 0 and pos > seg.end: return
            headers = dict(HEADERS)
            if self.d.supports_range or seg.downloaded > 0 or seg.start > 0:
                headers["Range"] = f"bytes={pos}-{seg.end if seg.end>=0 else ''}"
            try:
                with requests.get(self.d.url, headers=headers, stream=True, timeout=30, proxies=self.proxy) as r:
                    if r.status_code not in (200, 206):
                        raise requests.HTTPError(f"HTTP {r.status_code}")
                    if "Range" in headers and r.status_code == 200 and (seg.start > 0 or seg.downloaded > 0):
                        raise requests.HTTPError("Server ignored Range request")
                    for chunk in r.iter_content(CHUNK):
                        if self._cancel.is_set() or self._pause.is_set(): return
                        if not chunk: continue
                        if seg.end >= 0:
                            chunk = chunk[: max(0, seg.end - (seg.start + seg.downloaded) + 1)]
                            if not chunk: break
                        self.limiter.throttle(len(chunk))
                        self._write_at(seg.start + seg.downloaded, chunk)
                        seg.downloaded += len(chunk)
                        with self._file_lock: pass
                        self.d.downloaded = sum(s.downloaded for s in self.segments)
                        self.calc.add(self.d.downloaded)
                return  # segment finished or stream ended cleanly
            except (requests.RequestException, OSError) as e:
                retries += 1; self.d.retries = retries
                if retries > max_retries or self.db.get_setting("auto_retry","1") != "1":
                    self.d.error = str(e); raise
                time.sleep(min(2 ** retries, 15))

    def run(self):
        self.d.status = "downloading"; self.d.error = ""
        if not self.probe():
            self.d.status = "error"; self.db.upsert_download(self.d); self.on_update(self.d); return
        self._prepare(); self.db.upsert_download(self.d); self.on_update(self.d)
        part = Path(self.d.filepath + ".part")
        self._fh = open(part, "r+b" if part.exists() else "wb")
        threads = []
        try:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=len(self.segments)) as ex:
                futs = [ex.submit(self._segment_worker, s) for s in self.segments]
                while any(not f.done() for f in futs):
                    if self._cancel.is_set(): break
                    self.d.speed = self.calc.speed()
                    self.d.eta = self.calc.eta(self.d.total_size - self.d.downloaded) if self.d.total_size else float("inf")
                    self.db.save_segments(self.segments); self.db.upsert_download(self.d); self.on_update(self.d)
                    time.sleep(0.5)
                for f in futs:
                    if f.exception(): raise f.exception()
        except Exception as e:
            self.d.error = str(e)
        finally:
            if self._fh: self._fh.close()
            self.db.save_segments(self.segments)
        if self._cancel.is_set():
            self.d.status = "cancelled"
            try: part.unlink(missing_ok=True)
            except OSError: pass
            self.db.clear_segments(self.d.id)
        elif self._pause.is_set():
            self.d.status = "paused"; self.d.speed = 0
        elif self.d.error:
            self.d.status = "paused" if self._pause.is_set() else "error"; self.d.speed = 0
        elif self.d.total_size and self.d.downloaded < self.d.total_size:
            self.d.status = "paused"; self.d.speed = 0  # incomplete (paused mid-stream)
        else:
            os.replace(part, self.d.filepath)
            self.d.status = "completed"; self.d.speed = 0; self.d.eta = 0
            self.d.downloaded = Path(self.d.filepath).stat().st_size
            if not self.d.total_size: self.d.total_size = self.d.downloaded
            try: self.d.checksum = sha256_file(self.d.filepath)
            except OSError: pass
            import time as _t; self.d.completed_at = _t.time()
            self.db.clear_segments(self.d.id); self.db.log_history(self.d.id, "completed", self.d.filepath)
        self.db.upsert_download(self.d); self.on_update(self.d)
