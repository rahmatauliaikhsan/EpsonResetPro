# ============================================================
#  Build EpsonResetPro.exe (GUI) dan EpsonResetPro-CLI.exe
#  Jalankan: powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
# ============================================================
# PyInstaller menulis INFO ke stderr; dengan ErrorActionPreference 'Stop'
# PowerShell menganggapnya error. Kita cek $LASTEXITCODE secara eksplisit.
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot

$py = ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "[X] .venv belum ada. Jalankan setup.ps1 dulu." -ForegroundColor Red
    exit 1
}

& $py -m pip install --quiet pyinstaller

$common = @(
    '--noconfirm', '--clean', '--onefile',
    '--paths', 'vendor',
    '--add-data', 'vendor;vendor',
    '--collect-all', 'libusb_package',
    '--hidden-import', 'reinkpy',
    '--hidden-import', 'reinkpy.epson',
    '--hidden-import', 'reinkpy.usb',
    '--hidden-import', 'reinkpy.d4'
)

Write-Host "Membuat EpsonResetPro.exe (GUI) ..." -ForegroundColor Cyan
& $py -m PyInstaller @common --windowed --name EpsonResetPro gui_launcher.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Membuat EpsonResetPro-CLI.exe ..." -ForegroundColor Cyan
& $py -m PyInstaller @common --console --name EpsonResetPro-CLI cli_launcher.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "Selesai. Hasil ada di folder dist\" -ForegroundColor Green
Write-Host "  dist\EpsonResetPro.exe       (GUI)"
Write-Host "  dist\EpsonResetPro-CLI.exe   (command line)"
exit 0
