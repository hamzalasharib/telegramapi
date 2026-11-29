from dataclasses import dataclass, field, asdict
import time, uuid

STATUSES = ("queued","downloading","paused","completed","error","cancelled")

@dataclass
class Download:
    url: str
    filename: str = ""
    filepath: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    total_size: int = 0
    downloaded: int = 0
    status: str = "queued"
    category: str = "Other"
    connections: int = 8
    supports_range: bool = False
    speed: float = 0.0
    eta: float = float("inf")
    error: str = ""
    retries: int = 0
    checksum: str = ""
    scheduled_at: float = 0.0  # epoch, 0 = immediate
    created_at: float = field(default_factory=time.time)
    completed_at: float = 0.0
    def to_dict(self): return asdict(self)
    @classmethod
    def from_row(cls, row):
        d = dict(row); d.pop("eta", None); d.pop("speed", None)
        d["supports_range"] = bool(d.get("supports_range", 0))
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

@dataclass
class Segment:
    download_id: str
    index: int
    start: int
    end: int  # inclusive, -1 = to EOF for single-connection mode
    downloaded: int = 0
    id: int = 0
