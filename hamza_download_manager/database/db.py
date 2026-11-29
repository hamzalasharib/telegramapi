import sqlite3, threading, json, os
from pathlib import Path
from .models import Download, Segment

SCHEMA = """
CREATE TABLE IF NOT EXISTS downloads(
 id TEXT PRIMARY KEY, url TEXT NOT NULL, filename TEXT, filepath TEXT,
 total_size INTEGER DEFAULT 0, downloaded INTEGER DEFAULT 0, status TEXT DEFAULT 'queued',
 category TEXT DEFAULT 'Other', connections INTEGER DEFAULT 8, supports_range INTEGER DEFAULT 0,
 error TEXT DEFAULT '', retries INTEGER DEFAULT 0, checksum TEXT DEFAULT '',
 scheduled_at REAL DEFAULT 0, created_at REAL, completed_at REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS segments(
 id INTEGER PRIMARY KEY AUTOINCREMENT, download_id TEXT, idx INTEGER,
 start INTEGER, end INTEGER, downloaded INTEGER DEFAULT 0,
 UNIQUE(download_id, idx));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS history(
 id INTEGER PRIMARY KEY AUTOINCREMENT, download_id TEXT, event TEXT, detail TEXT, at REAL);
CREATE TABLE IF NOT EXISTS categories(name TEXT PRIMARY KEY, extensions TEXT);
"""
DEFAULT_SETTINGS = {
    "download_dir": str(Path.home() / "Downloads" / "HDM"),
    "max_simultaneous": "3", "connections_per_download": "8",
    "speed_limit_kbps": "0", "theme": "dark",
    "notifications": "1", "start_minimized": "0", "launch_on_startup": "0",
    "proxy": "", "auto_retry": "1", "max_retries": "5",
    "bridge_token": "", "bridge_port": "8765",
}
class Database:
    def __init__(self, path=None):
        if path is None:
            base = Path(os.environ.get("APPDATA", Path.home())) / "HamzaDownloadManager"
            base.mkdir(parents=True, exist_ok=True); path = base / "hdm.db"
        self.path = str(path); self._lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self._lock:
            self.conn.executescript(SCHEMA)
            for k, v in DEFAULT_SETTINGS.items():
                self.conn.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
            self.conn.commit()
    # downloads
    def upsert_download(self, d: Download):
        with self._lock:
            self.conn.execute("""INSERT INTO downloads(id,url,filename,filepath,total_size,downloaded,status,category,connections,supports_range,error,retries,checksum,scheduled_at,created_at,completed_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
            filename=excluded.filename,filepath=excluded.filepath,total_size=excluded.total_size,downloaded=excluded.downloaded,
            status=excluded.status,category=excluded.category,connections=excluded.connections,supports_range=excluded.supports_range,
            error=excluded.error,retries=excluded.retries,checksum=excluded.checksum,scheduled_at=excluded.scheduled_at,completed_at=excluded.completed_at""",
            (d.id,d.url,d.filename,d.filepath,d.total_size,d.downloaded,d.status,d.category,d.connections,int(d.supports_range),d.error,d.retries,d.checksum,d.scheduled_at,d.created_at,d.completed_at))
            self.conn.commit()
    def get_download(self, did):
        with self._lock:
            r = self.conn.execute("SELECT * FROM downloads WHERE id=?", (did,)).fetchone()
            return Download.from_row(r) if r else None
    def all_downloads(self):
        with self._lock:
            return [Download.from_row(r) for r in self.conn.execute("SELECT * FROM downloads ORDER BY created_at DESC")]
    def delete_download(self, did):
        with self._lock:
            self.conn.execute("DELETE FROM downloads WHERE id=?", (did,))
            self.conn.execute("DELETE FROM segments WHERE download_id=?", (did,)); self.conn.commit()
    def find_by_url(self, url):
        with self._lock:
            r = self.conn.execute("SELECT * FROM downloads WHERE url=? AND status!='cancelled'", (url,)).fetchone()
            return Download.from_row(r) if r else None
    # segments
    def save_segments(self, segs):
        with self._lock:
            for s in segs:
                self.conn.execute("INSERT INTO segments(download_id,idx,start,end,downloaded) VALUES(?,?,?,?,?) ON CONFLICT(download_id,idx) DO UPDATE SET downloaded=excluded.downloaded",
                                  (s.download_id, s.index, s.start, s.end, s.downloaded))
            self.conn.commit()
    def get_segments(self, did):
        with self._lock:
            return [Segment(r["download_id"], r["idx"], r["start"], r["end"], r["downloaded"], r["id"])
                    for r in self.conn.execute("SELECT * FROM segments WHERE download_id=? ORDER BY idx", (did,))]
    def clear_segments(self, did):
        with self._lock:
            self.conn.execute("DELETE FROM segments WHERE download_id=?", (did,)); self.conn.commit()
    # settings / history
    def get_setting(self, k, default=None):
        with self._lock:
            r = self.conn.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone()
            return r["value"] if r else default
    def set_setting(self, k, v):
        with self._lock:
            self.conn.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v))); self.conn.commit()
    def all_settings(self): 
        with self._lock: return {r["key"]: r["value"] for r in self.conn.execute("SELECT * FROM settings")}
    def log_history(self, did, event, detail=""):
        import time
        with self._lock:
            self.conn.execute("INSERT INTO history(download_id,event,detail,at) VALUES(?,?,?,?)", (did, event, detail, time.time())); self.conn.commit()
    def history(self, limit=200):
        with self._lock: return [dict(r) for r in self.conn.execute("SELECT * FROM history ORDER BY at DESC LIMIT ?", (limit,))]
    def stats(self):
        ds = self.all_downloads()
        return {"total": len(ds), "completed": sum(1 for d in ds if d.status=="completed"),
                "active": sum(1 for d in ds if d.status=="downloading"),
                "queued": sum(1 for d in ds if d.status=="queued"),
                "data": sum(d.downloaded for d in ds if d.status=="completed")}
    def export_json(self, path):
        Path(path).write_text(json.dumps([d.to_dict() for d in self.all_downloads()], indent=2, default=str))
    def close(self):
        with self._lock: self.conn.close()
