import sys
from pathlib import Path
# Allow running both as `python main.py` (inside project) and as a package
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from hamza_download_manager.database.db import Database
    from hamza_download_manager.core.download_manager import DownloadManager
    from hamza_download_manager.core.local_server import start_bridge
    from hamza_download_manager.ui.main_window import MainWindow
else:
    from .database.db import Database
    from .core.download_manager import DownloadManager
    from .core.local_server import start_bridge
    from .ui.main_window import MainWindow

def main():
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QIcon
    app = QApplication(sys.argv); app.setApplicationName("Hamza Download Manager"); app.setOrganizationName("HDM")
    icon = Path(__file__).resolve().parent / "assets" / "icons" / "app_icon.png"
    if icon.exists(): app.setWindowIcon(QIcon(str(icon)))
    app.setQuitOnLastWindowClosed(False)
    db = Database()
    manager = DownloadManager(db)
    win = MainWindow(db, manager)
    try: start_bridge(db, manager, on_added=lambda d: win.refresh())
    except OSError: pass  # bridge port busy (another instance) — app still works
    if db.get_setting("start_minimized","0") != "1": win.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
