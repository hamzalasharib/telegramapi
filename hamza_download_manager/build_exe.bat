@echo off
REM Build Hamza Download Manager into a single Windows EXE with the HDM icon.
REM Run this file from inside the project folder; it steps up to the parent
REM folder so the hamza_download_manager package resolves correctly.
pip install PySide6-Essentials requests Pillow pyinstaller
cd /d %~dp0..
pyinstaller --noconfirm --onefile --windowed --name "HamzaDownloadManager" ^
  --paths . ^
  --icon "hamza_download_manager\assets\icons\app_icon.ico" ^
  --add-data "hamza_download_manager\assets;hamza_download_manager\assets" ^
  hamza_download_manager\main.py
echo.
echo Done: dist\HamzaDownloadManager.exe
pause
