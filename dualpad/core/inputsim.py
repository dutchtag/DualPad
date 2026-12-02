"""Keyboard and mouse output through the Windows SendInput API.

Keys are sent as scan codes so they also work in games that ignore virtual-key events.
"""

import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x0001, 0x0002, 0x0008
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP = 0x0020, 0x0040
MOUSEEVENTF_XDOWN, MOUSEEVENTF_XUP = 0x0080, 0x0100
MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0800, 0x1000
XBUTTON1, XBUTTON2 = 1, 2
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT

VK = {
    "SPACE": 0x20, "ENTER": 0x0D, "ESC": 0x1B, "TAB": 0x09, "BACKSPACE": 0x08,
    "SHIFT": 0xA0, "CTRL": 0xA2, "ALT": 0xA4, "CAPSLOCK": 0x14,
    "UP": 0x26, "DOWN": 0x28, "LEFT": 0x25, "RIGHT": 0x27,
    "HOME": 0x24, "END": 0x23, "PAGEUP": 0x21, "PAGEDOWN": 0x22, "INSERT": 0x2D, "DELETE": 0x2E,
    "PRINTSCREEN": 0x2C, "WIN": 0x5B,
    "VOLUME_UP": 0xAF, "VOLUME_DOWN": 0xAE, "MUTE": 0xAD, "PLAY_PAUSE": 0xB3,
}
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
    VK[_c] = ord(_c)
for _i in range(1, 13):
    VK[f"F{_i}"] = 0x6F + _i

# Keys that need the extended flag when sent as scan codes
EXTENDED = {"UP", "DOWN", "LEFT", "RIGHT", "HOME", "END", "PAGEUP", "PAGEDOWN", "INSERT",
            "DELETE", "PRINTSCREEN", "WIN"}
# Media keys have no useful scan code: send them as virtual keys
VK_ONLY = {"VOLUME_UP", "VOLUME_DOWN", "MUTE", "PLAY_PAUSE"}


def _send(*inputs):
    if not inputs:
        return
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _key_input(name, down):
    vk = VK[name]
    inp = INPUT(type=INPUT_KEYBOARD)
    if name in VK_ONLY:
        inp.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=0 if down else KEYEVENTF_KEYUP)
        return inp
    scan = user32.MapVirtualKeyW(vk, 0)
    flags = KEYEVENTF_SCANCODE | (0 if down else KEYEVENTF_KEYUP)
    if name in EXTENDED:
        flags |= KEYEVENTF_EXTENDEDKEY
    inp.ki = KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags)
    return inp


def key(name, down):
    if name in VK:
        _send(_key_input(name, down))


def combo(*names):
    """Press keys together and release them in reverse order, e.g. combo('WIN', 'SHIFT', 'S')."""
    _send(*[_key_input(n, True) for n in names])
    _send(*[_key_input(n, False) for n in reversed(names)])


_MOUSE_BUTTONS = {
    "MOUSE_LEFT": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, 0),
    "MOUSE_RIGHT": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP, 0),
    "MOUSE_MIDDLE": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP, 0),
    "MOUSE_BACK": (MOUSEEVENTF_XDOWN, MOUSEEVENTF_XUP, XBUTTON1),
    "MOUSE_FORWARD": (MOUSEEVENTF_XDOWN, MOUSEEVENTF_XUP, XBUTTON2),
}


def mouse_button(name, down):
    if name in _MOUSE_BUTTONS:
        d, u, data = _MOUSE_BUTTONS[name]
        inp = INPUT(type=INPUT_MOUSE)
        inp.mi = MOUSEINPUT(dx=0, dy=0, mouseData=data, dwFlags=d if down else u)
        _send(inp)


def mouse_move(dx, dy):
    if dx or dy:
        inp = INPUT(type=INPUT_MOUSE)
        inp.mi = MOUSEINPUT(dx=int(dx), dy=int(dy), mouseData=0, dwFlags=MOUSEEVENTF_MOVE)
        _send(inp)


def wheel(amount, horizontal=False):
    if amount:
        inp = INPUT(type=INPUT_MOUSE)
        inp.mi = MOUSEINPUT(dx=0, dy=0, mouseData=ctypes.c_uint32(int(amount)).value,
                            dwFlags=MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL)
        _send(inp)


class OutputTracker:
    """Turns 'these keyboard/mouse targets are held now' into press/release events."""

    def __init__(self, sender=None):
        self.held = set()
        self._send = sender or self._default_send

    @staticmethod
    def _default_send(target, down):
        if target.startswith("KEY_"):
            key(target[4:], down)
        elif target in ("WHEEL_UP", "WHEEL_DOWN"):
            if down:
                wheel(120 if target == "WHEEL_UP" else -120)
        else:
            mouse_button(target, down)

    def update(self, wanted):
        for t in self.held - wanted:
            self._send(t, False)
        for t in wanted - self.held:
            self._send(t, True)
        self.held = set(wanted)

    def release_all(self):
        self.update(set())
