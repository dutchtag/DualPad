"""Xbox controllers (and anything else that speaks XInput), polled on a background thread.

XInput has four player slots. DualPad's own virtual Xbox controllers also take a slot, so the
engine passes the slots it owns and those are never opened as input (that would loop).
"""

import ctypes
import logging
import threading
import time
from ctypes import wintypes

from .device_base import CAPS, BUTTONS, InputState, MODEL_NAMES, OutputState
from .i18n import N_, t

log = logging.getLogger(__name__)

ERROR_SUCCESS = 0
BUTTON_BITS = {
    0x0001: "dpad_up", 0x0002: "dpad_down", 0x0004: "dpad_left", 0x0008: "dpad_right",
    0x0010: "options", 0x0020: "create", 0x0040: "l3", 0x0080: "r3",
    0x0100: "l1", 0x0200: "r1", 0x0400: "ps",
    0x1000: "cross", 0x2000: "circle", 0x4000: "square", 0x8000: "triangle",
}
TRIGGER_CLICK = 30          # analog trigger value that counts as a 'pressed' L2/R2 button


class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [("wButtons", wintypes.WORD), ("bLeftTrigger", ctypes.c_ubyte),
                ("bRightTrigger", ctypes.c_ubyte), ("sThumbLX", ctypes.c_short),
                ("sThumbLY", ctypes.c_short), ("sThumbRX", ctypes.c_short), ("sThumbRY", ctypes.c_short)]


class XINPUT_STATE(ctypes.Structure):
    _fields_ = [("dwPacketNumber", wintypes.DWORD), ("Gamepad", XINPUT_GAMEPAD)]


class XINPUT_VIBRATION(ctypes.Structure):
    _fields_ = [("wLeftMotorSpeed", wintypes.WORD), ("wRightMotorSpeed", wintypes.WORD)]


class XINPUT_BATTERY_INFORMATION(ctypes.Structure):
    _fields_ = [("BatteryType", ctypes.c_ubyte), ("BatteryLevel", ctypes.c_ubyte)]


_xi = None
_get_state = None


def _api():
    """XInput 1.4, with the undocumented XInputGetStateEx (ordinal 100) that includes the Guide button."""
    global _xi, _get_state
    if _xi is None:
        _xi = ctypes.WinDLL("xinput1_4")
        proto = ctypes.WINFUNCTYPE(wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(XINPUT_STATE))
        try:
            _get_state = proto((100, _xi))
        except (AttributeError, OSError):
            _get_state = _xi.XInputGetState
    return _xi, _get_state


def connected_slots():
    _xi_dll, get = _api()
    out = []
    for i in range(4):
        st = XINPUT_STATE()
        if get(i, ctypes.byref(st)) == ERROR_SUCCESS:
            out.append(i)
    return out


def _axis_to_raw(v, invert=False):
    """XInput -32768..32767 (y up = positive) -> DualSense-style 0..255 (y up = 0)."""
    raw = (int(v) + 32768) >> 8
    return 255 - raw if invert else raw


def state_from_xinput(gp):
    s = InputState()
    s.lx, s.ly = _axis_to_raw(gp.sThumbLX), _axis_to_raw(gp.sThumbLY, invert=True)
    s.rx, s.ry = _axis_to_raw(gp.sThumbRX), _axis_to_raw(gp.sThumbRY, invert=True)
    s.l2, s.r2 = gp.bLeftTrigger, gp.bRightTrigger
    s.buttons = {b: False for b in BUTTONS}
    for bit, name in BUTTON_BITS.items():
        if gp.wButtons & bit:
            s.buttons[name] = True
    s.buttons["l2"] = s.l2 > TRIGGER_CLICK
    s.buttons["r2"] = s.r2 > TRIGGER_CLICK
    return s


class XboxController:
    """Same public surface as HidController."""

    kind = "xbox"
    caps = CAPS["xbox"]
    sensor_tick = 1.0
    sensor_wrap = 0xFFFFFFFF
    POLL_INTERVAL = 0.004

    def __init__(self, slot, on_input=None):
        self.slot = slot
        self.info = {"path": f"xinput:{slot}"}
        self.on_input = on_input
        self.state = InputState()
        self.output = OutputState()
        self.bluetooth = None
        self.wired = None
        self.connected = False
        self.error = None
        self.calibration = None
        self.mac = ""
        self.reports_per_sec = 0.0
        self.meter = None            # XInput does not expose the controller's own report rate
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self._rumble_sent = None

    @property
    def key(self):
        return self.info["path"]

    @property
    def model(self):
        return t(MODEL_NAMES["xbox"])

    @property
    def connection(self):
        if self.wired is None:
            return f"XInput {self.slot + 1}"
        return t("Kabel") if self.wired else t("Draadloos")

    def open(self):
        _api()
        try:
            ctypes.windll.winmm.timeBeginPeriod(1)     # 1 ms sleep resolution for a steady poll
        except Exception:
            pass
        self.connected = True
        self._thread = threading.Thread(target=self._loop, name=f"xinput-{self.slot}", daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)
        self._set_rumble(0, 0)
        self.connected = False

    def update_output(self, **changes):
        with self._lock:
            for k, v in changes.items():
                setattr(self.output, k, v)

    def _set_rumble(self, left, right):
        xi, _get = _api()
        vib = XINPUT_VIBRATION(int(max(0, min(255, left)) * 257), int(max(0, min(255, right)) * 257))
        xi.XInputSetState(self.slot, ctypes.byref(vib))

    def _battery(self):
        xi, _get = _api()
        info = XINPUT_BATTERY_INFORMATION()
        if xi.XInputGetBatteryInformation(self.slot, 0, ctypes.byref(info)) != ERROR_SUCCESS:
            return
        self.wired = info.BatteryType == 1
        if self.wired:
            self._batt = (100, "wired")
        elif info.BatteryType in (2, 3):
            self._batt = ({0: 5, 1: 30, 2: 65, 3: 100}.get(info.BatteryLevel, 0), "discharging")
        else:
            self._batt = (0, "unknown")

    def _loop(self):
        _xi_dll, get = _api()
        self._batt = (0, "unknown")
        count, t0, last_batt, last_packet = 0, time.perf_counter(), 0.0, None
        st = XINPUT_STATE()
        while not self._stop.is_set():
            if get(self.slot, ctypes.byref(st)) != ERROR_SUCCESS:
                self.error = t("Xbox-controller losgekoppeld")
                self.connected = False
                return
            now = time.perf_counter()
            if now - last_batt > 5:
                last_batt = now
                self._battery()
            state = state_from_xinput(st.Gamepad)
            state.battery, state.charging = self._batt
            self.state = state
            if st.dwPacketNumber != last_packet:
                last_packet = st.dwPacketNumber
            count += 1
            if self.on_input:
                try:
                    self.on_input(self, state)
                except Exception:
                    log.exception("input processing failed")
            rumble = (self.output.rumble_left, self.output.rumble_right)
            if rumble != self._rumble_sent:
                self._rumble_sent = rumble
                self._set_rumble(*rumble)
            if now - t0 >= 1.0:
                self.reports_per_sec = count / (now - t0)
                count, t0 = 0, now
            time.sleep(self.POLL_INTERVAL)
