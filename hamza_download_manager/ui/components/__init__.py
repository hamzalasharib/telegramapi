from PySide6.QtWidgets import QWidget, QFrame, QVBoxLayout, QLabel
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtCore import Qt
from collections import deque

class StatCard(QFrame):
    def __init__(self, label):
        super().__init__(); self.setObjectName("Card")
        lay = QVBoxLayout(self); self.value = QLabel("0"); self.value.setObjectName("StatValue")
        lab = QLabel(label); lab.setObjectName("StatLabel"); lay.addWidget(self.value); lay.addWidget(lab)
    def set(self, v): self.value.setText(str(v))

class SpeedGraph(QWidget):
    def __init__(self):
        super().__init__(); self.data = deque(maxlen=60); self.setMinimumHeight(120)
    def push(self, v): self.data.append(v); self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(0,0,0,0))
        if len(self.data) < 2: 
            p.setPen(QColor("#8FA3C0")); p.drawText(10, 20, "Waiting for downloads…"); return
        mx = max(self.data) * 1.2 or 1
        pen = QPen(QColor("#1E88FF"), 2); p.setPen(pen)
        pts = [(i*(w-10)/59 + 5, h-10 - (v/mx)*(h-25)) for i, v in enumerate(self.data)]
        for a, b in zip(pts, pts[1:]): p.drawLine(int(a[0]), int(a[1]), int(b[0]), int(b[1]))
