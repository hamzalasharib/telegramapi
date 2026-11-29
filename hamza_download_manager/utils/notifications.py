"""Desktop notifications via Qt system tray when available, console fallback."""
def notify(title: str, message: str, tray=None):
    try:
        if tray is not None:
            from PySide6.QtWidgets import QSystemTrayIcon
            tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 5000)
            return
    except Exception:
        pass
    print(f"[HDM] {title}: {message}")
