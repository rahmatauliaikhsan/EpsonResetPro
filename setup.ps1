# ============================================================
#  EpsonResetPro - installer
#  Membuat virtualenv lokal dan memasang dependensi USB.
# ============================================================
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

Write-Host "== EpsonResetPro setup ==" -ForegroundColor Cyan

$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host "[X] Python tidak ditemukan. Pasang Python 3.11+ dari python.org" -ForegroundColor Red
    exit 1
}
Write-Host ("Python: " + (& python --version 2>&1))

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Membuat virtualenv .venv ..."
    & python -m venv .venv
}

Write-Host "Memperbarui pip ..."
& ".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet

Write-Host "Memasang dependensi (pyusb, libusb-package) ..."
& ".venv\Scripts\python.exe" -m pip install -r requirements.txt

Write-Host ""
Write-Host "Selesai." -ForegroundColor Green
Write-Host "  CLI : run_cli.bat status"
Write-Host "  GUI : run_gui.bat"
Write-Host "  Cek USB: run_cli.bat doctor"
