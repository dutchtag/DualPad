"""Shared building blocks for every supported controller.

All controllers report the same InputState with the same button keys, so profiles and
mappings work the same for a DualSense, a DualShock 4 and an Xbox controller. Only the
labels differ per model ("Kruisje" on PlayStation is "A" on Xbox).
"""

import logging
import threading
import time
from dataclasses import dataclass, field
from .i18n import N_, t

log = logging.getLogger(__name__)

BUTTONS = [
    "cross", "circle", "square", "triangle",
    "l1", "r1", "l2", "r2",
    "create", "options", "l3", "r3",
    "ps", "touchpad", "mute",
    "dpad_up", "dpad_down", "dpad_left", "dpad_right",
]

_PS_LABELS = {
    "cross": N_("Kruisje"), "circle": N_("Rondje"), "square": N_("Vierkantje"), "triangle": N_("Driehoekje"),
    "l1": "L1", "r1": "R1", "l2": "L2", "r2": "R2",
    "create": N_("Create"), "options": N_("Options"), "l3": N_("L3 (stick in)"), "r3": N_("R3 (stick in)"),
    "ps": N_("PS-knop"), "touchpad": N_("Touchpad-klik"), "mute": N_("Mute"),
    "dpad_up": N_("Pijl omhoog"), "dpad_down": N_("Pijl omlaag"), "dpad_left": N_("Pijl links"), "dpad_right": N_("Pijl rechts"),
}
LABELS = {
    "dualsense": _PS_LABELS,
    "ds4": dict(_PS_LABELS, create=N_("Share")),
    "xbox": dict(_PS_LABELS, cross="A", circle="B", square="X", triangle="Y", l1="LB", r1="RB",
                 l2="LT", r2="RT", create=N_("View"), options=N_("Menu"), l3=N_("LS (stick in)"), r3=N_("RS (stick in)"),
                 ps=N_("Xbox-knop")),
}
MODEL_BUTTONS = {
    "dualsense": BUTTONS,
    "ds4": [b for b in BUTTONS if b != "mute"],
    "xbox": [b for b in BUTTONS if b not in ("mute", "touchpad")],
}
MODEL_NAMES = {"dualsense": N_("DualSense"), "ds4": N_("DualShock 4"), "xbox": N_("Xbox-controller")}
CAPS = {
    "dualsense": {"gyro", "touchpad", "led", "triggers", "haptics", "player_leds"},
    "ds4": {"gyro", "touchpad", "led"},
    "xbox": set(),
}
BUTTON_LABELS = _PS_LABELS    # backwards compatible default


def label(model, key):
    return t(LABELS.get(model, _PS_LABELS).get(key, key))


@dataclass
class Touch:
    active: bool = False
    id: int = 0
    x: int = 0
    y: int = 0


@dataclass
class InputState:
    lx: int = 128
    ly: int = 128
    rx: int = 128
    ry: int = 128
    l2: int = 0
    r2: int = 0
    buttons: dict = field(default_factory=lambda: {b: False for b in BUTTONS})
    gyro: tuple = (0, 0, 0)      # raw pitch, yaw, roll
    accel: tuple = (0, 0, 0)
    timestamp: int = 0           # sensor clock (unit depends on the model)
    touches: tuple = (Touch(), Touch())
    battery: int = 0             # percent
    charging: str = "unknown"    # discharging / charging / full / error / unknown / wired


@dataclass
class OutputState:
    rumble_left: int = 0        # strong / low-frequency side, 0-255
    rumble_right: int = 0       # weak / high-frequency side, 0-255
    left_trigger: bytes = b"\x05" + bytes(10)
    right_trigger: bytes = b"\x05" + bytes(10)
    led: tuple = (0, 0, 255)
    player_leds: int = 0x04
    led_brightness: int = 0     # 0 high, 1 medium, 2 low
    mute_led: int = 0
    release_lightbar: bool = True
    audio_haptics: bool = False  # DualSense: let the audio channels drive the actuators


def battery_from_ds4_status(status):
    """DualShock 4 / DualSense-style 'capacity nibble + cable bit' to (percent, state)."""
    cap, cable = status & 0x0F, bool(status & 0x10)
    if cable:
        if cap < 10:
            return cap * 10 + 5, "charging"
        if cap == 10:
            return 100, "charging"
        if cap == 11:
            return 100, "full"
        return 0, "unknown"
    return min(cap * 10 + 5, 100), "discharging"


def bluetooth_from_path(path):
    """True/False from the HID path: Bluetooth HID devices carry the HID service id {00001124-...},
    USB ones are an interface of a composite device (...&MI_xx...). None if neither.

    The path is reliable from the first moment; the reports are not: Windows pads every input report to
    the device's longest report, so the short report a Bluetooth controller sends before it switches to
    full mode looks exactly like a 64-byte USB report."""
    p = (path.decode("utf-8", "ignore") if isinstance(path, bytes) else str(path or "")).lower()
    if "00001124" in p:
        return True
    if "&mi_" in p:
        return False
    return None


class HidController:
    """A controller read through HID on its own thread. Subclasses implement the protocol."""

    kind = ""
    caps = set()
    sensor_tick = 1 / 3_000_000
    sensor_wrap = 0xFFFFFFFF
    MIN_WRITE_INTERVAL = 0.004

    def __init__(self, info, on_input=None):
        self.info = info
        self.on_input = on_input
        self.state = InputState()
        self.output = OutputState()
        self.bluetooth = None
        self.connected = False
        self.error = None
        self.calibration = None
        self.mac = ""
        self.reports_per_sec = 0.0
        from .polling import RateMeter
        self.meter = RateMeter()
        self._dev = None
        self._lock = threading.Lock()
        self._seq = 0
        self._stop = threading.Event()
        self._thread = None
        self._dirty = True

    # ------------------------------------------------------------------ identity
    @property
    def key(self):
        return self.info["path"]

    @property
    def model(self):
        return t(MODEL_NAMES.get(self.kind, self.kind))

    @property
    def connection(self):
        return {None: "…", True: "Bluetooth", False: "USB"}[self.bluetooth]

    # ------------------------------------------------------------------ protocol hooks
    def _init_device(self):
        """Feature reports after opening (calibration, MAC, enabling full reports)."""

    def _detect_bluetooth(self, data):
        return None

    def _parse(self, data):
        raise NotImplementedError

    def _build(self, output, bluetooth, seq):
        raise NotImplementedError

    # ------------------------------------------------------------------ lifecycle
    def open(self):
        import hid
        self._dev = hid.device()
        self._dev.open_path(self.info["path"])
        self.bluetooth = bluetooth_from_path(self.info["path"])   # None: fall back to the first report
        try:
            self._init_device()
        except Exception:
            log.exception("device init failed")
        self.connected = True
        self._thread = threading.Thread(target=self._loop, name=f"{self.kind}-read", daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)
        try:
            with self._lock:
                self.output.rumble_left = self.output.rumble_right = 0
                self.output.left_trigger = b"\x05" + bytes(10)
                self.output.right_trigger = b"\x05" + bytes(10)
                self.output.audio_haptics = False
                self._dirty = True
            self._write()
        except Exception:
            pass
        if self._dev:
            try:
                self._dev.close()
            except Exception:
                pass
        self.connected = False

    def update_output(self, **changes):
        with self._lock:
            for k, v in changes.items():
                if getattr(self.output, k) != v:
                    setattr(self.output, k, v)
                    self._dirty = True

    def _write(self):
        if self._dev is None or self.bluetooth is None:
            return
        with self._lock:
            data = self._build(self.output, self.bluetooth, self._seq)
            self._seq = (self._seq + 1) & 0x0F
            self._dirty = False
            self.output.release_lightbar = False
        self._dev.write(data)

    def _loop(self):
        count, t0, last_write = 0, time.perf_counter(), 0.0
        while not self._stop.is_set():
            try:
                data = self._dev.read(128, 50)
            except Exception as e:
                self.error = t("Verbinding verbroken: {error}", error=e)
                log.warning("read failed: %s", e)
                self.connected = False
                return
            if data:
                if self.bluetooth is None:
                    self.bluetooth = self._detect_bluetooth(data)
                state = self._parse(data)
                if state:
                    self.meter.add()
                    self.state = state
                    count += 1
                    if self.on_input:
                        try:
                            self.on_input(self, state)
                        except Exception:
                            log.exception("input processing failed")
            now = time.perf_counter()
            if now - t0 >= 1.0:
                self.reports_per_sec = count / (now - t0)
                count, t0 = 0, now
            if (self._dirty and now - last_write >= self.MIN_WRITE_INTERVAL) or now - last_write > 2.0:
                try:
                    self._write()
                    last_write = now
                except Exception as e:
                    self.error = t("Schrijffout: {error}", error=e)
                    log.warning("write failed: %s", e)
