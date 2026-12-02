# Dubbelklik dit bestand om DualPad te starten (zonder zwart venster).
import importlib.util
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

REQUIRED = {"PySide6": "PySide6-Essentials", "hid": "hidapi", "vgamepad": "vgamepad",
            "pyaudiowpatch": "PyAudioWPatch", "numpy": "numpy", "scipy": "scipy"}
frozen = getattr(sys, "frozen", False)          # the .exe already contains everything
missing = [] if frozen else [pkg for mod, pkg in REQUIRED.items() if importlib.util.find_spec(mod) is None]

if missing:
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    if messagebox.askyesno("DualPad", "Deze onderdelen ontbreken nog:\n\n  " + "\n  ".join(missing) +
                           "\n\nNu installeren? Dit duurt ongeveer een minuut."):
        res = subprocess.run([sys.executable, "-m", "pip", "install"] + missing,
                             capture_output=True, text=True, creationflags=0x08000000)
        if res.returncode != 0:
            messagebox.showerror("DualPad", "Installeren is mislukt:\n\n" + (res.stderr or res.stdout)[-1500:])
            sys.exit(1)
        os.execv(sys.executable, [sys.executable] + sys.argv)
    sys.exit(0)

from dualpad.app import main  # noqa: E402

sys.exit(main())
