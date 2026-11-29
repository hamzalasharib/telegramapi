"""Engine: owns live Downloader workers in a thread pool."""
import threading
from concurrent.futures import ThreadPoolExecutor
from .downloader import Downloader
from .connection_manager import ConnectionManager

class DownloadEngine:
    def __init__(self, db, on_update=None):
        self.db = db; self.on_update = on_update or (lambda d: None)
        s = db.all_settings()
        self.cm = ConnectionManager(int(s.get("speed_limit_kbps", "0") or 0))
        self.proxy = s.get("proxy", "")
        self.workers: dict[str, Downloader] = {}
        self._lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=32, thread_name_prefix="hdm")
    def active_count(self):
        with self._lock: return len(self.workers)
    def is_active(self, did):
        with self._lock: return did in self.workers
    def start(self, did):
        d = self.db.get_download(did)
        if not d or self.is_active(did): return
        w = Downloader(d, self.db, self.cm.limiter, on_update=self._wrap(did), proxy=self.proxy)
        with self._lock: self.workers[did] = w
        self.pool.submit(self._run, did, w)
    def _wrap(self, did):
        def cb(d): self.on_update(d)
        return cb
    def _run(self, did, w):
        try: w.run()
        finally:
            with self._lock: self.workers.pop(did, None)
    def pause(self, did):
        with self._lock: w = self.workers.get(did)
        if w: w.pause()
        else:
            d = self.db.get_download(did)
            if d and d.status in ("downloading","queued"): d.status = "paused"; self.db.upsert_download(d); self.on_update(d)
    def resume(self, did):
        d = self.db.get_download(did)
        if not d: return
        if d.status == "completed": return
        d.status = "queued"; self.db.upsert_download(d); self.on_update(d)
        self.start(did)
    def cancel(self, did):
        with self._lock: w = self.workers.get(did)
        if w: w.cancel()
        else:
            d = self.db.get_download(did)
            if d: d.status = "cancelled"; self.db.upsert_download(d); self.on_update(d)
    def shutdown(self):
        with self._lock: ws = list(self.workers.values())
        for w in ws: w.pause()
        self.pool.shutdown(wait=False, cancel_futures=True)
