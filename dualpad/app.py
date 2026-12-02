"""Application entry: logging, single instance, tray icon, main window."""

import logging
import logging.handlers
import os
import sys


def setup_logging():
    from .core.profiles import APP_DIR
    os.makedirs(APP_DIR, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(os.path.join(APP_DIR, "dualpad.log"),
                                                   maxBytes=512_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def selftest(out_path):
    """`DualPad.exe --selftest <file>`: check that every bundled native part loads. Writes a report."""
    lines, ok = [], True

    def check(name, fn):
        nonlocal ok
        try:
            lines.append(f"OK   {name}: {fn()}")
        except Exception as e:                      # report and continue with the next check
            ok = False
            lines.append(f"FAIL {name}: {type(e).__name__}: {e}")

    def vpad():
        import vgamepad as vg
        pad = vg.VX360Gamepad()
        del pad
        return "virtual Xbox controller created and removed"

    def audio():
        import pyaudiowpatch as pyaudio
        pa = pyaudio.PyAudio()
        try:
            return f"{pa.get_device_count()} audio devices"
        finally:
            pa.terminate()

    def filters():
        from .core.haptics import _sos
        return f"filter with {len(_sos('lowpass', 180))} sections"

    def controllers():
        from .core import ds4, dualsense
        return f"{len(dualsense.find_controllers())} DualSense, {len(ds4.find_controllers())} DualShock 4"

    def qt():
        from PySide6.QtWidgets import QApplication
        from .ui.branding import logo_image
        app = QApplication.instance() or QApplication(["selftest"])
        return f"Qt ok, logo {logo_image(64).width()} px ({app.platformName()})"

    def translations():
        from .core import i18n
        return f"{len(i18n._load())} texts in 3 languages"

    for name, fn in (("hid", controllers), ("vgamepad/ViGEmBus", vpad), ("audio", audio), ("scipy", filters),
                     ("qt", qt), ("i18n", translations)):
        check(name, fn)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n" + ("ALL OK" if ok else "FAILED") + "\n")
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        return selftest(sys.argv[i + 1] if len(sys.argv) > i + 1 else "dualpad-selftest.txt")
    setup_logging()
    log = logging.getLogger("dualpad")

    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DualPad.App")
    except Exception:
        pass

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAction, QActionGroup
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("DualPad")
    app.setQuitOnLastWindowClosed(False)

    # ---- single instance: a second start just brings the first window forward
    sock = QLocalSocket()
    sock.connectToServer("DualPad-single-instance")
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer("DualPad-single-instance")
    server = QLocalServer()
    server.listen("DualPad-single-instance")

    from .core import i18n, profiles
    from .core.engine import Engine
    from .core.i18n import t
    from .ui import theme
    from .ui.main_window import WindowManager, app_icon

    app.setStyleSheet(theme.STYLESHEET)
    app.setFont(theme.font(10))
    app.setWindowIcon(app_icon())

    engine = Engine()
    i18n.set_language(engine.settings.get("language") or i18n.system_language())
    tray = QSystemTrayIcon(app_icon())
    tray.setToolTip("DualPad")

    def notify(text):
        if tray.isVisible():
            tray.showMessage("DualPad", text, app_icon(), 2500)

    windows = WindowManager(engine, tray_hint=notify)    # replaces the window on a language switch

    def bring_up():
        w = windows.win
        w.showNormal()
        w.raise_()
        w.activateWindow()

    def quit_app():
        w = windows.win
        w.quitting = True
        w.ctx.flush()
        engine.save_settings()
        engine.shutdown()
        tray.hide()
        app.quit()

    # ---- tray menu, rebuilt each time it opens so the profile list and language are current
    menu = QMenu()

    def build_menu():
        menu.clear()
        menu.addAction(t("DualPad openen"), bring_up)
        menu.addSeparator()
        sub = menu.addMenu(t("Profiel"))
        group = QActionGroup(sub)
        for p in engine.profiles:
            a = QAction(profiles.display_name(p["name"]), sub, checkable=True, checked=p is engine.profile)
            a.triggered.connect(lambda _=False, n=p["name"]: engine.switch_profile(n, manual=True))
            group.addAction(a)
            sub.addAction(a)
        if engine.profile["emulation"] != "off":
            menu.addAction(t("Virtuele controller loskoppelen") if engine.vpad_wanted else
                           t("Virtuele controller nu verbinden"),
                           lambda: engine.set_vpad_override(not engine.vpad_wanted))
        menu.addSeparator()
        menu.addAction(t("Afsluiten"), quit_app)

    menu.aboutToShow.connect(build_menu)
    build_menu()
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: bring_up() if reason in (QSystemTrayIcon.Trigger,
                                                                    QSystemTrayIcon.DoubleClick) else None)
    tray.show()

    def on_connection():
        c = server.nextPendingConnection()
        if c:
            c.readyRead.connect(bring_up)
    server.newConnection.connect(on_connection)

    minimized = "--minimized" in sys.argv or engine.settings.get("start_minimized")
    if not minimized:
        windows.win.show()
    log.info("DualPad started")
    code = app.exec()
    if not windows.win.quitting:
        engine.shutdown()
    return code
