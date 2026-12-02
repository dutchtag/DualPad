# PyInstaller spec for DualPad. Build with:  powershell -File packaging\build.ps1
# Produces dist\DualPad.exe: one file, no console window, no Python needed on the user's PC.

import os
from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

datas, binaries, hiddenimports = [], [], []
for pkg in ("vgamepad", "pyaudiowpatch"):          # ViGEmClient.dll and PortAudio ship inside these packages
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h
hiddenimports += ["dualpad.core.i18n_core", "dualpad.core.i18n_ui", "dualpad.core.i18n_solutions",
                  "scipy.signal", "hid"]

a = Analysis(
    [os.path.join(ROOT, "DualPad.pyw")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    # NB: keep 'unittest' and 'pydoc': scipy imports them at runtime (found by DualPad.exe --selftest)
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtPdf", "matplotlib", "IPython"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="DualPad",
    icon=os.path.join(ROOT, "assets", "icon.ico"),
    version=os.path.join(SPECPATH, "version_info.txt"),
    console=False,
    upx=False,
    runtime_tmpdir=None,
)
