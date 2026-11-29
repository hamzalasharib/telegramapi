from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QProgressBar, QPushButton, QMenu, QMessageBox, QApplication, QDialog, QFormLayout, QLineEdit, QSpinBox, QDialogButtonBox, QLabel)
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from ..utils.file_utils import human_size, human_speed, human_time

COLS = ["File", "Size", "Progress", "Speed", "ETA", "Status", "Category"]
class AddUrlDialog(QDialog):
    def __init__(self, parent=None, url=""):
        super().__init__(parent); self.setWindowTitle("Add Download"); self.setMinimumWidth(520)
        f = QFormLayout(self)
        self.url = QLineEdit(url); self.url.setPlaceholderText("https://example.com/file.zip")
        self.filename = QLineEdit(); self.filename.setPlaceholderText("(optional — auto from server)")
        self.connections = QSpinBox(); self.connections.setRange(1, 32); self.connections.setValue(8)
        f.addRow("URL", self.url); f.addRow("Save as", self.filename); f.addRow("Connections", self.connections)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

class DownloadsView(QWidget):
    def __init__(self, manager, db):
        super().__init__(); self.manager = manager; self.db = db; self.filter_name = "All Downloads"; self.search = ""
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        for text, fn in [("Pause", self._pause), ("Resume", self._resume), ("Restart", self._restart), ("Delete", self._delete)]:
            b = QPushButton(text); b.clicked.connect(fn); bar.addWidget(b)
        bar.addStretch(); lay.addLayout(bar)
        self.table = QTableWidget(0, len(COLS)); self.table.setHorizontalHeaderLabels(COLS)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        self.table.setColumnWidth(0, 300); lay.addWidget(self.table)
        self._rows = {}
    def set_filter(self, name): self.filter_name = name; self.refresh()
    def _match(self, d):
        f = self.filter_name
        if f == "In Progress" and d.status not in ("downloading","paused"): return False
        if f == "Completed" and d.status != "completed": return False
        if f == "Queued" and d.status != "queued": return False
        if f in ("Videos","Music","Documents","Programs","Compressed") and d.category != f: return False
        if self.search and self.search.lower() not in (d.filename + d.url).lower(): return False
        return True
    def refresh(self):
        ds = [d for d in self.db.all_downloads() if self._match(d)]
        self.table.setRowCount(len(ds)); self._rows = {}
        for i, d in enumerate(ds):
            self._rows[i] = d.id
            pct = int(d.downloaded * 100 / d.total_size) if d.total_size else (100 if d.status=="completed" else 0)
            vals = [d.filename or d.url, human_size(d.total_size) if d.total_size else "—", "", 
                    human_speed(d.speed) if d.status=="downloading" else "—",
                    human_time(d.eta) if d.status=="downloading" else "—", d.status, d.category]
            for j, v in enumerate(vals):
                if j == 2:
                    pb = QProgressBar(); pb.setValue(pct); self.table.setCellWidget(i, j, pb)
                else: self.table.setItem(i, j, QTableWidgetItem(v))
    def _selected_id(self):
        r = self.table.currentRow(); return self._rows.get(r)
    def _pause(self):
        if (i := self._selected_id()): self.manager.pause(i)
    def _resume(self):
        if (i := self._selected_id()): self.manager.resume(i)
    def _restart(self):
        if (i := self._selected_id()): self.manager.restart(i)
    def _delete(self):
        i = self._selected_id()
        if i and QMessageBox.question(self, "Delete", "Remove this download? (file on disk is kept)") == QMessageBox.StandardButton.Yes:
            self.manager.delete(i)
    def _menu(self, pos):
        i = self._selected_id()
        if not i: return
        d = self.db.get_download(i); m = QMenu(self)
        acts = {"Pause": lambda: self.manager.pause(i), "Resume": lambda: self.manager.resume(i),
                "Restart": lambda: self.manager.restart(i), "Cancel": lambda: self.manager.cancel(i),
                "Open File": lambda: self.manager.open_file(d.filepath),
                "Open Folder": lambda: self.manager.open_folder(d.filepath),
                "Copy URL": lambda: QApplication.clipboard().setText(d.url),
                "Details": lambda: QMessageBox.information(self, "Download Details",
                    f"File: {d.filename}\nURL: {d.url}\nSize: {human_size(d.total_size)}\nDownloaded: {human_size(d.downloaded)}\nStatus: {d.status}\nCategory: {d.category}\nRange support: {d.supports_range}\nSHA-256: {d.checksum or '—'}\nError: {d.error or '—'}"),
                "Delete": self._delete}
        for name, fn in acts.items():
            a = QAction(name, self); a.triggered.connect(fn); m.addAction(a)
        m.exec(self.table.viewport().mapToGlobal(pos))
