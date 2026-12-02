"""Input shaping and virtual controllers (Xbox 360 / DualShock 4 via ViGEmBus + vgamepad)."""

import math
from dataclasses import dataclass, field

from .profiles import ACTION_TARGETS, CURVES, KEY_TARGETS, MOUSE_TARGETS

_KBM = set(KEY_TARGETS) | set(MOUSE_TARGETS)
_ACTIONS = set(ACTION_TARGETS)


def norm_axis(v):
    """0..255 -> -1..1, with both ends reaching full scale."""
    v -= 128
    return v / 127 if v > 0 else v / 128


def shape_stick(x, y, cfg):
    """Raw axes -> shaped (x, y) in -1..1, y positive = up.

    Radial inner deadzone, outer deadzone (edge reaches 100% sooner), response curve and
    anti-deadzone (output starts above the game's own deadzone)."""
    fx, fy = norm_axis(x), -norm_axis(y)
    if cfg.get("invert_y"):
        fy = -fy
    mag = math.hypot(fx, fy)
    inner = max(0.0, min(0.6, cfg.get("deadzone", 0) / 100))
    outer = max(0.0, min(0.3, cfg.get("outer", 0) / 100))
    if mag <= inner or mag == 0:
        return 0.0, 0.0
    t = min(1.0, (mag - inner) / max(1e-6, 1 - outer - inner))
    t = t ** CURVES.get(cfg.get("curve", "linear"), 1.0)
    anti = max(0.0, min(0.5, cfg.get("anti_deadzone", 0) / 100))
    t = anti + (1 - anti) * t
    k = t / mag
    return max(-1.0, min(1.0, fx * k)), max(-1.0, min(1.0, fy * k))


def shape_trigger(value, deadzone_pct, max_pct=100):
    lo = max(0.0, min(0.9, deadzone_pct / 100)) * 255
    hi = max(lo + 1, min(1.0, max(0.1, max_pct / 100)) * 255)
    if value <= lo:
        return 0.0
    return min(1.0, (value - lo) / (hi - lo))


@dataclass
class PadFrame:
    left: tuple = (0.0, 0.0)
    right: tuple = (0.0, 0.0)
    lt: float = 0.0
    rt: float = 0.0
    buttons: set = field(default_factory=set)   # virtual controller targets
    kbm: set = field(default_factory=set)       # keyboard / mouse targets
    actions: set = field(default_factory=set)   # special actions (profile switch, toggles, …)


def map_state(state, profile, suppress=()):
    """Pure mapping step: DualSense state + profile -> PadFrame. `suppress` = sources to ignore."""
    f = PadFrame()
    f.lt = shape_trigger(state.l2, profile["trigger_deadzone"], profile["trigger_max"])
    f.rt = shape_trigger(state.r2, profile["trigger_deadzone"], profile["trigger_max"])
    f.left = shape_stick(state.lx, state.ly, profile["left_stick"])
    f.right = shape_stick(state.rx, state.ry, profile["right_stick"])
    for src, target in profile["mapping"].items():
        if target == "none" or src in suppress or not state.buttons.get(src):
            continue
        if target == "LT":
            f.lt = 1.0
        elif target == "RT":
            f.rt = 1.0
        elif target in _KBM:
            f.kbm.add(target)
        elif target in _ACTIONS:
            f.actions.add(target)
        else:
            f.buttons.add(target)
    return f


def _i16(v):
    return max(-32768, min(32767, int(round(v * 32767))))


class _Base:
    kind = ""

    def __init__(self, on_rumble=None):
        self.on_rumble = on_rumble
        self._last = None
        self.pad = None

    def _notify(self, client, target, large_motor, small_motor, led_or_color, user_data):
        if self.on_rumble:
            self.on_rumble(large_motor, small_motor)

    def send(self, frame):
        key = (frame.left, frame.right, round(frame.lt, 3), round(frame.rt, 3), frozenset(frame.buttons))
        if key == self._last or self.pad is None:
            return
        self._last = key
        self._apply(frame)

    def close(self):
        pad, self.pad = self.pad, None
        if pad is None:
            return
        try:
            pad.unregister_notification()
        except Exception:
            pass
        try:
            pad.reset()
            pad.update()
        except Exception:
            pass
        del pad   # dropping the object unplugs the virtual controller


class XboxPad(_Base):
    kind = "xbox360"
    BUTTONS = {
        "A": "XUSB_GAMEPAD_A", "B": "XUSB_GAMEPAD_B", "X": "XUSB_GAMEPAD_X", "Y": "XUSB_GAMEPAD_Y",
        "LB": "XUSB_GAMEPAD_LEFT_SHOULDER", "RB": "XUSB_GAMEPAD_RIGHT_SHOULDER",
        "BACK": "XUSB_GAMEPAD_BACK", "START": "XUSB_GAMEPAD_START", "GUIDE": "XUSB_GAMEPAD_GUIDE",
        "LS": "XUSB_GAMEPAD_LEFT_THUMB", "RS": "XUSB_GAMEPAD_RIGHT_THUMB",
        "DPAD_UP": "XUSB_GAMEPAD_DPAD_UP", "DPAD_DOWN": "XUSB_GAMEPAD_DPAD_DOWN",
        "DPAD_LEFT": "XUSB_GAMEPAD_DPAD_LEFT", "DPAD_RIGHT": "XUSB_GAMEPAD_DPAD_RIGHT",
        "TOUCHPAD": "XUSB_GAMEPAD_BACK",   # Xbox has no touchpad: behave like Back
    }

    def __init__(self, on_rumble=None):
        super().__init__(on_rumble)
        import vgamepad as vg
        self._vg = vg
        self.pad = vg.VX360Gamepad()
        self.pad.register_notification(callback_function=self._notify)
        self._user_index = None

    @property
    def user_index(self):
        """XInput slot (0-3) of this virtual controller, or None while Windows has not assigned one."""
        if self._user_index is None and self.pad is not None:
            import ctypes
            from vgamepad.win import vigem_client as vcli
            idx = ctypes.c_ulong(0xFFFFFFFF)
            try:
                err = vcli.vigem_target_x360_get_user_index(self.pad._busp, self.pad._devicep, ctypes.byref(idx))
                if err == 0x20000000 and idx.value < 4:      # VIGEM_ERROR_NONE
                    self._user_index = idx.value
            except Exception:
                pass
        return self._user_index

    def _apply(self, f):
        pad, B = self.pad, self._vg.XUSB_BUTTON
        pad.reset()
        for name in f.buttons:
            attr = self.BUTTONS.get(name)
            if attr:
                pad.press_button(button=getattr(B, attr))
        pad.left_joystick(x_value=_i16(f.left[0]), y_value=_i16(f.left[1]))
        pad.right_joystick(x_value=_i16(f.right[0]), y_value=_i16(f.right[1]))
        pad.left_trigger(value=int(round(f.lt * 255)))
        pad.right_trigger(value=int(round(f.rt * 255)))
        pad.update()


class DS4Pad(_Base):
    kind = "ds4"
    BUTTONS = {
        "A": "DS4_BUTTON_CROSS", "B": "DS4_BUTTON_CIRCLE", "X": "DS4_BUTTON_SQUARE",
        "Y": "DS4_BUTTON_TRIANGLE", "LB": "DS4_BUTTON_SHOULDER_LEFT", "RB": "DS4_BUTTON_SHOULDER_RIGHT",
        "BACK": "DS4_BUTTON_SHARE", "START": "DS4_BUTTON_OPTIONS",
        "LS": "DS4_BUTTON_THUMB_LEFT", "RS": "DS4_BUTTON_THUMB_RIGHT",
    }
    SPECIAL = {"GUIDE": "DS4_SPECIAL_BUTTON_PS", "TOUCHPAD": "DS4_SPECIAL_BUTTON_TOUCHPAD"}
    DPAD = {  # (up, right, down, left) -> direction name
        (1, 0, 0, 0): "NORTH", (1, 1, 0, 0): "NORTHEAST", (0, 1, 0, 0): "EAST",
        (0, 1, 1, 0): "SOUTHEAST", (0, 0, 1, 0): "SOUTH", (0, 0, 1, 1): "SOUTHWEST",
        (0, 0, 0, 1): "WEST", (1, 0, 0, 1): "NORTHWEST",
    }

    def __init__(self, on_rumble=None):
        super().__init__(on_rumble)
        import vgamepad as vg
        self._vg = vg
        self.pad = vg.VDS4Gamepad()
        self.pad.register_notification(callback_function=self._notify)

    @staticmethod
    def _u8(v, invert=False):
        if invert:
            v = -v
        return max(0, min(255, int(round((v + 1) * 127.5))))

    def _apply(self, f):
        vg, pad = self._vg, self.pad
        pad.reset()
        for name in f.buttons:
            if name in self.BUTTONS:
                pad.press_button(button=getattr(vg.DS4_BUTTONS, self.BUTTONS[name]))
            elif name in self.SPECIAL:
                pad.press_special_button(special_button=getattr(vg.DS4_SPECIAL_BUTTONS, self.SPECIAL[name]))
        dirs = tuple(int(f"DPAD_{d}" in f.buttons) for d in ("UP", "RIGHT", "DOWN", "LEFT"))
        name = self.DPAD.get(dirs, "NONE")
        pad.directional_pad(direction=getattr(vg.DS4_DPAD_DIRECTIONS, f"DS4_BUTTON_DPAD_{name}"))
        if f.lt > 0:
            pad.press_button(button=vg.DS4_BUTTONS.DS4_BUTTON_TRIGGER_LEFT)
        if f.rt > 0:
            pad.press_button(button=vg.DS4_BUTTONS.DS4_BUTTON_TRIGGER_RIGHT)
        # DS4 axes: 0..255, y = 0 is up
        pad.left_joystick(x_value=self._u8(f.left[0]), y_value=self._u8(f.left[1], invert=True))
        pad.right_joystick(x_value=self._u8(f.right[0]), y_value=self._u8(f.right[1], invert=True))
        pad.left_trigger(value=int(round(f.lt * 255)))
        pad.right_trigger(value=int(round(f.rt * 255)))
        pad.update()


def create(kind, on_rumble=None):
    if kind == "xbox360":
        return XboxPad(on_rumble)
    if kind == "ds4":
        return DS4Pad(on_rumble)
    return None
