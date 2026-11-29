"""Shared HTTP session + global speed limiter holder."""
import requests
from ..utils.speed_calculator import SpeedLimiter
class ConnectionManager:
    def __init__(self, speed_limit_kbps=0):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "HamzaDownloadManager/1.0"})
        self.limiter = SpeedLimiter(speed_limit_kbps * 1024 if speed_limit_kbps else 0)
    def set_speed_limit_kbps(self, kbps): self.limiter.set_limit(kbps * 1024 if kbps else 0)
