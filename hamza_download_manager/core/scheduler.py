import threading, time
class Scheduler(threading.Thread):
    """Background thread: every 2s, lets the queue start due/scheduled downloads."""
    def __init__(self, queue_manager):
        super().__init__(daemon=True); self.qm = queue_manager; self._stop = threading.Event()
    def run(self):
        while not self._stop.is_set():
            try: self.qm.tick()
            except Exception: pass
            self._stop.wait(2)
    def stop(self): self._stop.set()
