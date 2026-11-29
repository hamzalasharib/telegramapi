import time
from collections import deque
class SpeedCalculator:
    """Sliding-window speed + ETA, thread-safe enough for single-writer use."""
    def __init__(self, window=5.0):
        self.window = window; self.samples = deque()  # (time, total_bytes)
    def add(self, total_bytes: int):
        now = time.monotonic(); self.samples.append((now, total_bytes))
        while self.samples and now - self.samples[0][0] > self.window:
            self.samples.popleft()
    def speed(self) -> float:
        if len(self.samples) < 2: return 0.0
        t0,b0 = self.samples[0]; t1,b1 = self.samples[-1]
        dt = t1-t0
        return (b1-b0)/dt if dt > 0 else 0.0
    def eta(self, remaining: int):
        s = self.speed()
        return remaining/s if s > 0 else float("inf")
    def reset(self): self.samples.clear()

class SpeedLimiter:
    """Global token-bucket limiter shared by all segment workers. limit_bps=0 means unlimited."""
    def __init__(self, limit_bps=0):
        import threading
        self.limit = limit_bps; self._lock = threading.Lock(); self._last = time.monotonic(); self._allowance = 0.0
    def set_limit(self, bps): self.limit = bps
    def throttle(self, nbytes: int):
        if not self.limit or self.limit <= 0: return
        with self._lock:
            now = time.monotonic(); elapsed = now - self._last; self._last = now
            self._allowance += elapsed * self.limit
            if self._allowance > self.limit: self._allowance = self.limit
            self._allowance -= nbytes
            wait = -self._allowance / self.limit if self._allowance < 0 else 0
        if wait > 0: time.sleep(min(wait, 1.0))
