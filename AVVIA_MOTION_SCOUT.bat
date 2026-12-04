@echo off
cd /d "%~dp0"
echo === Avvio MOTION_SCOUT ===
".venv\Scripts\python.exe" -m src.main
echo.
echo === Scansione terminata! Premi un tasto per chiudere. ===
pause >nul
