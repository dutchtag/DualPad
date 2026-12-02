"""Small Windows helpers: foreground process, running apps, autostart, dark title bars."""

import ctypes
import os
import subprocess
import sys
from ctypes import wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "DualPad"
NO_WINDOW = 0x08000000

CONFLICTING = {"ds4windows.exe": "DS4Windows", "dsx.exe": "DSX", "dualsensex.exe": "DualSenseX",
               "steam.exe": None}   # Steam is fine as long as Steam Input is off for the game


def process_path(pid):
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
    finally:
        kernel32.CloseHandle(h)
    return ""


def foreground_exe():
    try:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
        return os.path.basename(process_path(pid.value)).lower()
    except Exception:
        return ""


def windowed_apps():
    """(exe name, window title) for visible top-level windows, for the 'add game' picker."""
    result = {}
    own = os.getpid()
    EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lp):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):   # skip owned windows
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        title = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, title, n + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == own:
            return True
        exe = os.path.basename(process_path(pid.value)).lower()
        if exe and exe not in ("explorer.exe", "applicationframehost.exe", "textinputhost.exe",
                               "shellexperiencehost.exe", "searchhost.exe", "startmenuexperiencehost.exe"):
            result.setdefault(exe, title.value)
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return sorted(result.items(), key=lambda kv: kv[1].lower())


def running_exes():
    try:
        out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
                             creationflags=NO_WINDOW).stdout.lower()
    except Exception:
        return set()
    return {line.split(",")[0].strip('"') for line in out.splitlines() if line}


def running_conflicts(exes=None):
    """Names of other controller tools that are running right now."""
    exes = running_exes() if exes is None else exes
    return [label for exe, label in CONFLICTING.items() if label and exe in exes]


# ------------------------------------------------------------------ games

NOT_GAMES = {"explorer.exe", "steam.exe", "steamwebhelper.exe", "python.exe", "pythonw.exe",
             "python3.13.exe", "pythonw3.13.exe", "applicationframehost.exe", "searchhost.exe",
             "startmenuexperiencehost.exe", "shellexperiencehost.exe", "lockapp.exe"}


class RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]


def foreground_is_fullscreen():
    """True when the foreground window covers its whole monitor (exclusive or borderless fullscreen)."""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd"):
            return False
        r = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        mon = user32.MonitorFromWindow(hwnd, 2)
        mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return False
        m = mi.rcMonitor
        return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom
    except Exception:
        return False


def is_game_in_foreground(exe, known_games):
    """A game is in front when its exe is linked to a profile, or when a non-system app is fullscreen."""
    if not exe:
        return False
    if exe in known_games:
        return True
    return exe not in NOT_GAMES and foreground_is_fullscreen()


# ------------------------------------------------------------------ bluetooth

class BLUETOOTH_FIND_RADIO_PARAMS(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD)]


IOCTL_BTH_DISCONNECT_DEVICE = 0x41000C


def bt_disconnect(mac):
    """Disconnect a Bluetooth device by MAC ('AA:BB:CC:DD:EE:FF'). The controller switches itself off."""
    try:
        addr = ctypes.c_ulonglong(int(mac.replace(":", ""), 16))
    except ValueError:
        return False
    bth = ctypes.WinDLL("bthprops.cpl")
    # the find handle is a pointer: declare types so it is not truncated on 64-bit
    bth.BluetoothFindFirstRadio.restype = ctypes.c_void_p
    bth.BluetoothFindFirstRadio.argtypes = (ctypes.POINTER(BLUETOOTH_FIND_RADIO_PARAMS),
                                            ctypes.POINTER(wintypes.HANDLE))
    bth.BluetoothFindNextRadio.argtypes = (ctypes.c_void_p, ctypes.POINTER(wintypes.HANDLE))
    bth.BluetoothFindRadioClose.argtypes = (ctypes.c_void_p,)
    kernel32.DeviceIoControl.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                         ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                         ctypes.c_void_p)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    params = BLUETOOTH_FIND_RADIO_PARAMS(ctypes.sizeof(BLUETOOTH_FIND_RADIO_PARAMS))
    radio = wintypes.HANDLE()
    find = bth.BluetoothFindFirstRadio(ctypes.byref(params), ctypes.byref(radio))
    if not find:
        return False
    ok = False
    try:
        while True:
            ret = wintypes.DWORD()
            if kernel32.DeviceIoControl(radio, IOCTL_BTH_DISCONNECT_DEVICE, ctypes.byref(addr), 8,
                                        None, 0, ctypes.byref(ret), None):
                ok = True
            kernel32.CloseHandle(radio)
            if ok or not bth.BluetoothFindNextRadio(find, ctypes.byref(radio)):
                break
    finally:
        bth.BluetoothFindRadioClose(find)
    return ok


def stop_process(exe):
    subprocess.run(["taskkill", "/im", exe], capture_output=True, creationflags=NO_WINDOW)


# ------------------------------------------------------------------ autostart

def _launch_command():
    if getattr(sys, "frozen", False):              # DualPad.exe
        return f'"{sys.executable}" --minimized'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    script = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "DualPad.pyw"))
    return f'"{pyw}" "{script}" --minimized'


def autostart_enabled():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(on):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, _launch_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


# ------------------------------------------------------------------ window chrome

def dark_title_bar(hwnd):
    """Windows 10 2004+ / 11: dark title bar to match the app."""
    try:
        value = ctypes.c_int(1)
        dwm = ctypes.windll.dwmapi
        for attr in (20, 19):   # DWMWA_USE_IMMERSIVE_DARK_MODE (new / old id)
            if dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), attr, ctypes.byref(value), 4) == 0:
                break
        # Windows 11: caption colour matching the sidebar
        color = ctypes.c_uint(0x00181411)   # COLORREF 0x00BBGGRR -> #111418
        dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), 35, ctypes.byref(color), 4)
    except Exception:
        pass
