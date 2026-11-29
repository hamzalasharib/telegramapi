"""Facade used by the UI + browser bridge: add/delete/restart/import/export."""
import os, json, subprocess, sys
from pathlib import Path
from ..database.models import Download
from ..utils.file_utils import validate_url, categorize, filename_from_url
from .download_engine import DownloadEngine
from .queue_manager import QueueManager
from .scheduler import Scheduler

VIDEO_AUDIO_EXT = (".mp4",".mkv",".webm",".mp3",".m4a",".wav",".flac",".mov",".avi")
MEDIA_HOSTS = ("youtube.com","youtu.be","vimeo.com","dailymotion.com","soundcloud.com")

class DownloadManager:
    def __init__(self, db, on_update=None):
        self.db = db
        self.engine = DownloadEngine(db, on_update=on_update)
        self.queue = QueueManager(self.engine, int(db.get_setting("max_simultaneous","3")))
        self.scheduler = Scheduler(self.queue); self.scheduler.start()
        self.recover()
    def recover(self):
        """After restart: downloads that were mid-flight become paused (resumable)."""
        for d in self.db.all_downloads():
            if d.status == "downloading":
                d.status = "paused"; d.speed = 0; self.db.upsert_download(d)
    def add_url(self, url, filename="", connections=None, scheduled_at=0, start=True):
        if not validate_url(url): raise ValueError("Invalid URL (http/https only)")
        dup = self.db.find_by_url(url)
        if dup:
            return dup, True  # duplicate detected (any live/completed entry for this URL)
        d = Download(url=url, filename=filename or filename_from_url(url),
                     connections=connections or int(self.db.get_setting("connections_per_download","8")),
                     scheduled_at=scheduled_at)
        d.category = categorize(d.filename)
        self.db.upsert_download(d); self.db.log_history(d.id, "added", url)
        if start and not scheduled_at: self.engine.start(d.id)
        return d, False
    def pause(self, did): self.engine.pause(did)
    def resume(self, did): self.engine.resume(did)
    def cancel(self, did): self.engine.cancel(did)
    def restart(self, did):
        d = self.db.get_download(did)
        if not d: return
        self.engine.cancel(did)
        part = Path(d.filepath + ".part") if d.filepath else None
        if part and part.exists(): part.unlink()
        if d.filepath and Path(d.filepath).exists() and d.status != "completed": Path(d.filepath).unlink()
        self.db.clear_segments(did); d.downloaded = 0; d.status = "queued"; d.error = ""; d.completed_at = 0
        self.db.upsert_download(d); self.engine.start(did)
    def delete(self, did, delete_file=False):
        self.engine.cancel(did)
        d = self.db.get_download(did)
        if d and delete_file:
            for p in (d.filepath, d.filepath + ".part"):
                if p and Path(p).exists(): Path(p).unlink()
        self.db.delete_download(did)
    @staticmethod
    def open_file(filepath):
        if not filepath or not Path(filepath).exists(): return False
        if sys.platform.startswith("win"): os.startfile(filepath)  # noqa: S606
        elif sys.platform == "darwin": subprocess.Popen(["open", filepath])
        else: subprocess.Popen(["xdg-open", filepath])
        return True
    @staticmethod
    def open_folder(filepath):
        if not filepath: return False
        folder = str(Path(filepath).parent)
        if sys.platform.startswith("win"): subprocess.Popen(["explorer", "/select,", filepath])
        elif sys.platform == "darwin": subprocess.Popen(["open", folder])
        else: subprocess.Popen(["xdg-open", folder])
        return True
    @staticmethod
    def is_media_url(url):
        u = url.lower()
        return any(h in u for h in MEDIA_HOSTS) or u.split("?")[0].endswith(VIDEO_AUDIO_EXT)
    def import_list(self, path):
        data = json.loads(Path(path).read_text())
        out = []
        for item in data:
            url = item.get("url") if isinstance(item, dict) else str(item)
            if url and validate_url(url): out.append(self.add_url(url, item.get("filename","") if isinstance(item, dict) else "")[0])
        return out
    def export_list(self, path): self.db.export_json(path)
    def shutdown(self):
        self.scheduler.stop(); self.engine.shutdown()
