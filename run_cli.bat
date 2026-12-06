@echo off
setlocal
cd /d "%~dp0"
if exist "dist\EpsonResetPro-CLI.exe" (
  "dist\EpsonResetPro-CLI.exe" %*
  exit /b %ERRORLEVEL%
)
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m epsonreset %*
  exit /b %ERRORLEVEL%
)
echo [!] Aplikasi belum siap. Jalankan setup.ps1 atau build_exe.ps1 dulu.
exit /b 1
