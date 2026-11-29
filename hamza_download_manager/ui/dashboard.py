from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame
from .components import StatCard, SpeedGraph
from ..utils.file_utils import human_size, human_speed

class Dashboard(QWidget):
    def __init__(self, db):
        super().__init__(); self.db = db
        lay = QVBoxLayout(self)
        t = QLabel("Dashboard"); t.setObjectName("Title"); lay.addWidget(t)
        row = QHBoxLayout()
        self.c_total = StatCard("Total Downloads"); self.c_active = StatCard("Active Downloads")
        self.c_done = StatCard("Completed"); self.c_data = StatCard("Total Data Downloaded")
        self.c_speed = StatCard("Current Speed")
        for c in (self.c_total, self.c_active, self.c_done, self.c_data, self.c_speed): row.addWidget(c)
        lay.addLayout(row)
        card = QFrame(); card.setObjectName("Card"); cl = QVBoxLayout(card)
        cl.addWidget(QLabel("Download Speed")); self.graph = SpeedGraph(); cl.addWidget(self.graph); lay.addWidget(card)
        lay.addWidget(QLabel("Recent Downloads")); self.recent = QLabel("—"); self.recent.setObjectName("Muted"); lay.addWidget(self.recent)
        lay.addStretch()
    def refresh(self):
        s = self.db.stats(); act = [d for d in self.db.all_downloads() if d.status == "downloading"]
        speed = sum(d.speed for d in act)
        self.c_total.set(s["total"]); self.c_active.set(s["active"]); self.c_done.set(s["completed"])
        self.c_data.set(human_size(s["data"])); self.c_speed.set(human_speed(speed)); self.graph.push(speed)
        rec = self.db.all_downloads()[:5]
        self.recent.setText("\n".join(f"• {d.filename or d.url}  —  {d.status}" for d in rec) or "No downloads yet")
        return act
