from PySide6.QtWidgets import QWidget, QFormLayout, QLineEdit, QSpinBox, QComboBox, QCheckBox, QPushButton, QFileDialog, QLabel
class SettingsView(QWidget):
    def __init__(self, db, manager, apply_theme):
        super().__init__(); self.db = db; self.manager = manager; self.apply_theme = apply_theme
        s = db.all_settings(); f = QFormLayout(self)
        title = QLabel("Settings"); title.setObjectName("Title"); f.addRow(title)
        self.dir = QLineEdit(s.get("download_dir",""))
        browse = QPushButton("Browse…"); browse.clicked.connect(lambda: self.dir.setText(QFileDialog.getExistingDirectory(self) or self.dir.text()))
        row = QWidget(); from PySide6.QtWidgets import QHBoxLayout; hl = QHBoxLayout(row); hl.addWidget(self.dir); hl.addWidget(browse); f.addRow("Default download folder", row)
        self.max_sim = QSpinBox(); self.max_sim.setRange(1,10); self.max_sim.setValue(int(s.get("max_simultaneous","3")))
        self.conns = QSpinBox(); self.conns.setRange(1,32); self.conns.setValue(int(s.get("connections_per_download","8")))
        self.limit = QSpinBox(); self.limit.setRange(0,1000000); self.limit.setValue(int(s.get("speed_limit_kbps","0"))); self.limit.setSuffix(" KB/s (0 = unlimited)")
        self.theme = QComboBox(); self.theme.addItems(["dark","light"]); self.theme.setCurrentText(s.get("theme","dark"))
        self.proxy = QLineEdit(s.get("proxy","")); self.proxy.setPlaceholderText("http://127.0.0.1:8080 (optional)")
        self.notif = QCheckBox("Show notifications"); self.notif.setChecked(s.get("notifications","1")=="1")
        self.startup = QCheckBox("Launch on Windows startup"); self.startup.setChecked(s.get("launch_on_startup","0")=="1")
        self.minimized = QCheckBox("Start minimized to tray"); self.minimized.setChecked(s.get("start_minimized","0")=="1")
        self.retry = QCheckBox("Automatic retry on failure"); self.retry.setChecked(s.get("auto_retry","1")=="1")
        for lab, w in [("Max simultaneous downloads", self.max_sim), ("Connections per download", self.conns),
                       ("Speed limit", self.limit), ("Theme", self.theme), ("Proxy", self.proxy)]:
            f.addRow(lab, w)
        for w in (self.notif, self.startup, self.minimized, self.retry): f.addRow(w)
        self.token = QLineEdit(s.get("bridge_token","")); self.token.setReadOnly(True)
        f.addRow(f"Browser bridge (127.0.0.1:{s.get('bridge_port','8765')}) token — paste into the HDM extension", self.token)
        save = QPushButton("Save Settings"); save.setObjectName("Primary"); save.clicked.connect(self.save); f.addRow(save)
    def save(self):
        vals = {"download_dir": self.dir.text(), "max_simultaneous": self.max_sim.value(), "connections_per_download": self.conns.value(),
                "speed_limit_kbps": self.limit.value(), "theme": self.theme.currentText(), "proxy": self.proxy.text(),
                "notifications": int(self.notif.isChecked()), "launch_on_startup": int(self.startup.isChecked()),
                "start_minimized": int(self.minimized.isChecked()), "auto_retry": int(self.retry.isChecked())}
        for k, v in vals.items(): self.db.set_setting(k, v)
        self.manager.queue.set_max(self.max_sim.value())
        self.manager.engine.cm.set_speed_limit_kbps(self.limit.value())
        self.manager.engine.proxy = self.proxy.text()
        self.apply_theme(self.theme.currentText())
        if self.startup.isChecked(): self._set_startup(True)
        else: self._set_startup(False)
    @staticmethod
    def _set_startup(enabled):
        try:
            import winreg, sys
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
            if enabled: winreg.SetValueEx(key, "HamzaDownloadManager", 0, winreg.REG_SZ, f'"{sys.executable}"')
            else:
                try: winreg.DeleteValue(key, "HamzaDownloadManager")
                except FileNotFoundError: pass
        except Exception: pass  # non-Windows: no-op
