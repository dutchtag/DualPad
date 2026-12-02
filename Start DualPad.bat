@echo off
cd /d "%~dp0"
python -c "import PySide6, hid, vgamepad, pyaudiowpatch, numpy, scipy" 2>nul
if errorlevel 1 (
    echo Onderdelen installeren...
    python -m pip install -r requirements.txt
)
start "" pythonw "%~dp0DualPad.pyw"
