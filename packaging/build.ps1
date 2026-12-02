# Builds dist\DualPad.exe (and a zip for a GitHub release).
# Requirements: Python 3.11+ with the packages from requirements.txt, plus:  python -m pip install pyinstaller
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

python -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) { throw "Tests failed; not building." }

python tools\make_assets.py
python -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\DualPad.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

$version = (Select-String -Path dualpad\__init__.py -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
$zip = "dist\DualPad-$version-windows.zip"
Compress-Archive -Path dist\DualPad.exe, LICENSE, THIRD_PARTY_NOTICES.md -DestinationPath $zip -Force
Get-FileHash dist\DualPad.exe, $zip -Algorithm SHA256 | Format-Table -AutoSize
Write-Host "Done: dist\DualPad.exe and $zip"
