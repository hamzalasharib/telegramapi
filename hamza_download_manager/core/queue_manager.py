import threading, time
class QueueManager:
    """Runs at most N downloads at once; starts queued ones as slots free up."""
    def __init__(self, engine, max_simultaneous=3):
        self.engine = engine; self.max_simultaneous = max(1, max_simultaneous)
    def set_max(self, n): self.max_simultaneous = max(1, n)
    def tick(self):
        active = self.engine.active_count()
        if active >= self.max_simultaneous: return
        for d in self.engine.db.all_downloads():
            if active >= self.max_simultaneous: break
            if d.status == "queued" and (not d.scheduled_at or d.scheduled_at <= time.time()):
                self.engine.start(d.id); active += 1
