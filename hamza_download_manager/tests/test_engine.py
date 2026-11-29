"""End-to-end engine test against a local Range-capable HTTP server.
Run from the workspace parent:  python -m hamza_download_manager.tests.test_engine
(or: python tests/test_engine.py from inside the project)"""
import os, sys, time, hashlib, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from hamza_download_manager.database.db import Database
from hamza_download_manager.core.download_manager import DownloadManager

DATA = os.urandom(8 * 1024 * 1024)  # 8 MB so the pause window is comfortably observable
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _range(self):
        r = self.headers.get("Range","")
        if r.startswith("bytes="):
            s, _, e = r[6:].partition("-")
            start = int(s) if s else 0; end = int(e) if e else len(DATA)-1
            return start, min(end, len(DATA)-1)
        return None
    def do_HEAD(self):
        self.send_response(200); self.send_header("Content-Length", str(len(DATA)))
        self.send_header("Accept-Ranges", "bytes"); self.end_headers()
    def do_GET(self):
        rg = self._range()
        if rg:
            start, end = rg; body = DATA[start:end+1]
            self.send_response(206); self.send_header("Content-Range", f"bytes {start}-{end}/{len(DATA)}")
            self.send_header("Content-Length", str(len(body))); self.send_header("Accept-Ranges","bytes"); self.end_headers()
            # slow drip so pause can be observed
            for i in range(0, len(body), 65536):
                try: self.wfile.write(body[i:i+65536])
                except (BrokenPipeError, ConnectionResetError): return
                time.sleep(0.12)
        else:
            self.send_response(200); self.send_header("Content-Length", str(len(DATA))); self.end_headers(); self.wfile.write(DATA)

def wait_status(db, did, want, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = db.get_download(did)
        if d.status == want: return d
        time.sleep(0.2)
    raise AssertionError(f"status stuck at {db.get_download(did).status}, wanted {want}")

def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H); port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    tmp = Path(tempfile.mkdtemp())
    db = Database(tmp / "t.db"); db.set_setting("download_dir", str(tmp / "dl")); db.set_setting("connections_per_download","8")
    m = DownloadManager(db)
    url = f"http://127.0.0.1:{port}/bigfile.bin"
    # 1) full multi-connection download + integrity
    d, dup = m.add_url(url); assert not dup
    d = wait_status(db, d.id, "completed")
    got = Path(d.filepath).read_bytes()
    assert hashlib.sha256(got).hexdigest() == hashlib.sha256(DATA).hexdigest(), "content mismatch"
    assert d.supports_range and d.checksum, "range/checksum missing"
    print("PASS 1 multi-connection download, byte-exact, SHA-256 recorded, segments:", d.connections)
    # 2) duplicate detection
    d2, dup = m.add_url(url); assert dup; print("PASS 2 duplicate detection")
    # 3) pause + resume on a fresh download
    db.delete_download(d.id)
    d3, _ = m.add_url(url)
    wait_status(db, d3.id, "downloading"); m.pause(d3.id)
    d3 = wait_status(db, d3.id, "paused"); assert 0 < d3.downloaded < len(DATA), d3.downloaded
    print(f"PASS 3 pause mid-download at {d3.downloaded} bytes (segments persisted: {len(db.get_segments(d3.id))})")
    m.resume(d3.id); d3 = wait_status(db, d3.id, "completed")
    assert hashlib.sha256(Path(d3.filepath).read_bytes()).hexdigest() == hashlib.sha256(DATA).hexdigest()
    print("PASS 4 resume completed byte-exact")
    # 4) restart recovery: a 'downloading' row becomes paused/resumable in a new manager
    db.delete_download(d3.id)
    d4, _ = m.add_url(url, start=False); d4.status = "downloading"; db.upsert_download(d4)
    m2 = DownloadManager(db); assert db.get_download(d4.id).status == "paused"
    print("PASS 5 restart recovery (downloading -> paused)")
    m.shutdown(); m2.shutdown(); srv.shutdown()
    print("ALL TESTS PASSED")

if __name__ == "__main__": main()
