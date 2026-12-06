@echo off
setlocal
cd /d "%~dp0"
if exist "dist\EpsonResetPro.exe" (
  start "" "dist\EpsonResetPro.exe"
  exit /b 0
)
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" -m epsonreset gui
  exit /b 0
)
echo [!] Aplikasi belum siap. Jalankan setup.ps1 atau build_exe.ps1 dulu.
pause
exit /b 1
