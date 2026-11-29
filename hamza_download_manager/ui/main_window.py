import sys
from pathlib import Path
from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem,
    QStackedWidget, QLineEdit, QPushButton, QFrame, QLabel, QSystemTrayIcon, QMenu, QMessageBox, QApplication, QFileDialog)
from PySide6.QtCore import QTimer, Signal, QObject, Qt
from PySide6.QtGui import QIcon, QAction, QClipboard
from .dashboard import Dashboard
from .downloads import DownloadsView, AddUrlDialog
from .settings import SettingsView
from ..utils.notifications import notify

NAV = ["Home","All Downloads","In Progress","Completed","Queued","Videos","Music","Documents","Programs","Compressed","Settings"]
ASSETS = Path(__file__).resolve().parent.parent / "assets"
ICON = ASSETS / "icons" / "app_icon.png"

class Bridge(QObject):
    updated = Signal(str)

class MainWindow(QMainWindow):
    def __init__(self, db, manager):
        super().__init__(); self.db = db; self.manager = manager
        self.setWindowTitle("Hamza Download Manager"); self.resize(1180, 720)
        if ICON.exists(): self.setWindowIcon(QIcon(str(ICON)))
        self.bridge = Bridge(); self.bridge.updated.connect(lambda _id: self.refresh())
        manager.engine.on_update = lambda d: self.bridge.updated.emit(d.id)
        central = QWidget(); root = QHBoxLayout(central); root.setContentsMargins(0,0,0,0)
        side = QFrame(); side.setObjectName("Sidebar"); side.setFixedWidth(210)
        sl = QVBoxLayout(side)
        if ICON.exists():
            logo = QLabel(); from PySide6.QtGui import QPixmap
            logo.setPixmap(QPixmap(str(ICON)).scaled(56,56, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            logo.setAlignment(Qt.AlignmentFlag.AlignCenter); sl.addWidget(logo)
        name = QLabel("HDM"); name.setObjectName("Title"); name.setAlignment(Qt.AlignmentFlag.AlignCenter); sl.addWidget(name)
        sub = QLabel("Hamza Download Manager"); sub.setObjectName("Muted"); sub.setAlignment(Qt.AlignmentFlag.AlignCenter); sl.addWidget(sub)
        self.nav = QListWidget(); self.nav.addItems(NAV); self.nav.currentRowChanged.connect(self._nav); sl.addWidget(self.nav)
        root.addWidget(side)
        main = QWidget(); ml = QVBoxLayout(main)
        top = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("Search downloads…"); self.search.textChanged.connect(self._search)
        add = QPushButton("+ Add URL"); add.setObjectName("Primary"); add.clicked.connect(self.add_url)
        imp = QPushButton("Import"); imp.clicked.connect(self._import)
        exp = QPushButton("Export"); exp.clicked.connect(self._export)
        theme = QPushButton("Theme"); theme.clicked.connect(self._toggle_theme)
        for w in (self.search, add, imp, exp, theme): top.addWidget(w)
        ml.addLayout(top)
        self.stack = QStackedWidget()
        self.dashboard = Dashboard(db); self.downloads = DownloadsView(manager, db)
        self.settings = SettingsView(db, manager, self.apply_theme)
        self.stack.addWidget(self.dashboard); self.stack.addWidget(self.downloads); self.stack.addWidget(self.settings)
        ml.addWidget(self.stack); root.addWidget(main)
        self.setCentralWidget(central)
        # tray
        self.tray = QSystemTrayIcon(QIcon(str(ICON)) if ICON.exists() else QIcon(), self)
        tm = QMenu(); tm.addAction("Show", self.show); tm.addAction("Add URL", self.add_url); tm.addAction("Quit", self._quit)
        self.tray.setContextMenu(tm); self.tray.activated.connect(lambda r: self.show() if r == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        self.tray.show()
        self._last_clip = ""
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick); self.timer.start(1000)
        self._completed_seen = {d.id for d in db.all_downloads() if d.status == "completed"}
        self.apply_theme(db.get_setting("theme","dark"))
        self.nav.setCurrentRow(0)
    def apply_theme(self, name):
        qss = ASSETS / "styles" / f"{name}.qss"
        if qss.exists(): QApplication.instance().setStyleSheet(qss.read_text())
        self.db.set_setting("theme", name)
    def _toggle_theme(self):
        self.apply_theme("light" if self.db.get_setting("theme","dark") == "dark" else "dark")
    def _nav(self, row):
        name = NAV[row]
        if name == "Home": self.stack.setCurrentWidget(self.dashboard)
        elif name == "Settings": self.stack.setCurrentWidget(self.settings)
        else: self.downloads.set_filter(name); self.stack.setCurrentWidget(self.downloads)
        self.refresh()
    def _search(self, text): self.downloads.search = text; self.downloads.refresh()
    def add_url(self):
        clip = QApplication.clipboard().text().strip()
        dlg = AddUrlDialog(self, clip if clip.startswith("http") else "")
        if dlg.exec():
            url = dlg.url.text().strip()
            if not url: return
            try:
                d, dup = self.manager.add_url(url, dlg.filename.text().strip(), dlg.connections.value())
                if dup: QMessageBox.information(self, "Duplicate", "This URL is already in your downloads.")
            except ValueError as e: QMessageBox.warning(self, "Invalid URL", str(e))
            self.refresh()
    def _import(self):
        p, _ = QFileDialog.getOpenFileName(self, "Import downloads", "", "JSON (*.json)")
        if p: self.manager.import_list(p); self.refresh()
    def _export(self):
        p, _ = QFileDialog.getSaveFileName(self, "Export downloads", "hdm-downloads.json", "JSON (*.json)")
        if p: self.manager.export_list(p)
    def _tick(self):
        # clipboard URL detection
        try:
            txt = QApplication.clipboard().text().strip()
            if txt != self._last_clip:
                self._last_clip = txt
                if txt.startswith(("http://","https://")) and "." in txt and " " not in txt and not self.db.find_by_url(txt):
                    if QMessageBox.question(self, "HDM — URL detected", f"Download this URL?\n{txt[:120]}") == QMessageBox.StandardButton.Yes:
                        self.manager.add_url(txt)
        except Exception: pass
        self.refresh()
    def refresh(self):
        act = self.dashboard.refresh(); self.downloads.refresh()
        for d in self.db.all_downloads():
            if d.status == "completed" and d.id not in self._completed_seen:
                self._completed_seen.add(d.id)
                if self.db.get_setting("notifications","1") == "1": notify("Download complete", d.filename, self.tray)
    def closeEvent(self, e):
        e.ignore(); self.hide()
        notify("HDM", "Still running in the system tray — downloads continue.", self.tray)
    def _quit(self):
        self.manager.shutdown(); QApplication.instance().quit()
