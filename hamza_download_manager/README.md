# Hamza Download Manager (HDM)

A professional Windows download manager inspired by IDM — original branding, premium dark UI with blue accents, and a real multi-connection download engine.

![HDM icon](assets/icons/app_icon.png)

## Features
- **Real download engine** — HTTP/HTTPS, multi-connection acceleration using HTTP Range requests (only when the server advertises `Accept-Ranges`), pause/resume, automatic retry with backoff, speed limiter, queue + scheduler, resume after app restart (segment state persisted in SQLite).
- **Graceful fallback** — servers without Range support download in a single stream; if a server ignores a resume Range request, HDM detects it instead of corrupting the file.
- **Integrity** — SHA-256 checksum recorded for every completed file.
- **Dashboard** — totals, active/completed counts, total data, live speed + speed graph, recent downloads.
- **Categories** — Videos, Music, Documents, Programs, Compressed, Images, Other (by extension).
- **Browser integration** — Chrome/Edge extension: context menu “Download with HDM”, optional interception of browser downloads, popup. It talks only to `127.0.0.1:8765` and every request needs the per-install token shown in HDM → Settings.
- **Extras** — system tray (closing the window keeps downloads running), completion notifications, clipboard URL detection, duplicate detection, import/export of the download list (JSON), dark/light themes, proxy setting, launch-on-startup.
- HDM does **not** bypass DRM, logins, paywalls or any site access restrictions.

## Run from source (Windows 10/11, Python 3.12+)
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cd ..
python -m hamza_download_manager.main
```
> Run it as a package from the folder *above* the project (as shown) so relative imports resolve. On this repo layout the project folder itself is the package.

## Build the EXE
```
build_exe.bat
```
This runs PyInstaller (`--onefile --windowed`) with `assets/icons/app_icon.ico` as the application icon and bundles the `assets` folder (icon + dark/light styles). Output: `dist\HamzaDownloadManager.exe`.

Manual equivalent:
```
pyinstaller --noconfirm --onefile --windowed --name HamzaDownloadManager --icon assets\icons\app_icon.ico --add-data "assets;assets" main.py
```

## Browser extension (Chrome / Edge)
1. Open `chrome://extensions` (or `edge://extensions`), enable **Developer mode**.
2. **Load unpacked** → select the `browser_extension` folder.
3. In HDM → Settings, copy the **bridge token**, paste it into the extension popup, and optionally enable download interception.

## Data & recovery
- Database: `%APPDATA%\HamzaDownloadManager\hdm.db` (downloads, segments, settings, history).
- Partial files are stored as `<name>.part` next to the target and renamed atomically on completion. If HDM closes mid-download, the next launch marks those downloads **Paused** — press Resume and they continue from the exact byte offsets stored per segment.

## Tests
```
cd ..
python -m hamza_download_manager.tests.test_engine
```
Spins up a local Range-capable server and verifies: multi-connection byte-exact download + SHA-256, duplicate detection, pause mid-download with persisted segments, resume to a byte-exact file, and restart recovery.

## Project structure
See the spec layout: `core/` (engine, manager, downloader, connections, queue, scheduler, local bridge), `database/` (SQLite + models), `ui/` (main window, dashboard, downloads, settings, components), `browser_extension/`, `assets/` (your HDM icon in PNG + ICO, dark/light QSS), `utils/` (file utils, speed calculator/limiter, notifications).
