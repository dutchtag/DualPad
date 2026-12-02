# Third-party software

`DualPad.exe` bundles the following open-source components. Each keeps its own license; DualPad's own code is MIT.

| Component | Version | License | Source |
|---|---|---|---|
| Python | 3.13 | PSF License | https://www.python.org |
| Qt for Python (PySide6, shiboken6) and Qt | 6.12 | LGPL-3.0 | https://www.qt.io/qt-for-python |
| hidapi (cython-hidapi) | 0.15 | BSD-3-Clause (one of its license options) | https://github.com/trezor/cython-hidapi |
| vgamepad (includes ViGEmClient) | 0.2 | MIT | https://github.com/yannbouteiller/vgamepad |
| PyAudioWPatch (includes PortAudio) | 0.2.12 | Apache-2.0 (PortAudio: MIT-style) | https://github.com/s0d3s/PyAudioWPatch |
| NumPy | 2.5 | BSD-3-Clause | https://numpy.org |
| SciPy | 1.18 | BSD-3-Clause | https://scipy.org |
| PyInstaller bootloader | 6.22 | GPL-2.0 with bootloader exception | https://pyinstaller.org |

**Qt / PySide6 (LGPL-3.0):** DualPad uses an unmodified PySide6. You can replace it with your own build by running
DualPad from source (see the README); the full source of Qt and PySide6 is available from the links above.

## Not bundled (downloaded at runtime from their official releases, only when you click install)

| Component | License | Source |
|---|---|---|
| ViGEmBus | BSD-3-Clause | https://github.com/nefarius/ViGEmBus |
| HidHide | MIT | https://github.com/nefarius/HidHide |
| hidusbf | see its repository | https://github.com/LordOfMice/hidusbf |
