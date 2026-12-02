"""DualSense (PS5) HID protocol.

Report layouts follow the Linux kernel driver (hid-playstation.c).
  USB input : report 0x01, 64 bytes, payload from byte 1
  BT input  : report 0x31, 78 bytes, payload from byte 2
  USB output: report 0x02, 48 bytes
  BT output : report 0x31, 78 bytes, CRC32 over 0xA2 + first 74 bytes
"""

import struct
import zlib

from .device_base import (BUTTON_LABELS, BUTTONS, CAPS, HidController, InputState, OutputState,  # noqa: F401
                          Touch)

VENDOR_SONY = 0x054C
PID_DUALSENSE = 0x0CE6
PID_DUALSENSE_EDGE = 0x0DF2
SUPPORTED_PIDS = (PID_DUALSENSE, PID_DUALSENSE_EDGE)

USB_INPUT_ID = 0x01
BT_INPUT_ID = 0x31
USB_OUTPUT_ID = 0x02
BT_OUTPUT_ID = 0x31
FEATURE_CALIBRATION = 0x05   # reading it also switches BT into full report mode
FEATURE_PAIRING = 0x09       # contains the MAC address
BT_OUTPUT_LEN = 78
GYRO_RAW_PER_DPS = 16.384    # fallback when calibration data is unusable

_HAT = {  # hat value -> (up, right, down, left)
    0: (1, 0, 0, 0), 1: (1, 1, 0, 0), 2: (0, 1, 0, 0), 3: (0, 1, 1, 0),
    4: (0, 0, 1, 0), 5: (0, 0, 1, 1), 6: (0, 0, 0, 1), 7: (1, 0, 0, 1),
}


def parse_buttons(b0, b1, b2):
    """Button bytes shared by DualSense and DualShock 4."""
    up, right, down, left = _HAT.get(b0 & 0x0F, (0, 0, 0, 0))
    return {
        "square": bool(b0 & 0x10), "cross": bool(b0 & 0x20),
        "circle": bool(b0 & 0x40), "triangle": bool(b0 & 0x80),
        "l1": bool(b1 & 0x01), "r1": bool(b1 & 0x02),
        "l2": bool(b1 & 0x04), "r2": bool(b1 & 0x08),
        "create": bool(b1 & 0x10), "options": bool(b1 & 0x20),
        "l3": bool(b1 & 0x40), "r3": bool(b1 & 0x80),
        "ps": bool(b2 & 0x01), "touchpad": bool(b2 & 0x02), "mute": bool(b2 & 0x04),
        "dpad_up": bool(up), "dpad_right": bool(right),
        "dpad_down": bool(down), "dpad_left": bool(left),
    }


def parse_touch(t):
    return Touch(active=not (t[0] & 0x80), id=t[0] & 0x7F,
                 x=t[1] | ((t[2] & 0x0F) << 8), y=(t[2] >> 4) | (t[3] << 4))


def parse_input(report):
    """Parse a raw input report (including the report id). Returns InputState or None."""
    if not report:
        return None
    rid = report[0]
    if rid == USB_INPUT_ID and len(report) >= 64:
        base = 1
    elif rid == BT_INPUT_ID and len(report) >= 78:
        base = 2
    else:
        return None
    d = bytes(report[base:])
    s = InputState()
    s.lx, s.ly, s.rx, s.ry, s.l2, s.r2 = d[0], d[1], d[2], d[3], d[4], d[5]
    s.buttons = parse_buttons(d[7], d[8], d[9])
    s.gyro = struct.unpack_from("<hhh", d, 15)
    s.accel = struct.unpack_from("<hhh", d, 21)
    s.timestamp = struct.unpack_from("<I", d, 27)[0]
    s.touches = (parse_touch(d[32:36]), parse_touch(d[36:40]))
    status = d[52]
    level, charge = status & 0x0F, (status & 0xF0) >> 4
    if charge in (0x0, 0x1):
        s.battery = min(level * 10 + 5, 100)
        s.charging = "charging" if charge == 0x1 else "discharging"
    elif charge == 0x2:
        s.battery, s.charging = 100, "full"
    else:
        s.battery, s.charging = 0, "error"
    return s


def parse_calibration(buf):
    """Gyro bias and scale (deg/s per raw unit) from feature report 0x05. None if unusable."""
    if not buf or len(buf) < 23:
        return None
    v = struct.unpack_from("<9h2h", bytes(buf), 1)
    bias = (v[0], v[1], v[2])
    plus_minus = ((v[3], v[4]), (v[5], v[6]), (v[7], v[8]))
    speed_2x = v[9] + v[10]
    scale = []
    for b, (plus, minus) in zip(bias, plus_minus):
        denom = abs(plus - b) + abs(minus - b)   # same formula as the Linux driver
        s = speed_2x / denom if denom else 0
        if not (0.03 < s < 0.09):                # real controllers sit close to 1/16.384
            s = 1 / GYRO_RAW_PER_DPS
        scale.append(s)
    if any(abs(b) > 2000 for b in bias):
        bias = (0, 0, 0)
    return {"bias": bias, "scale": tuple(scale)}


def build_common(o):
    """The 47-byte block shared by USB and BT output reports.

    Flag 0 bit 1 means 'use the rumble values instead of haptics'. While audio haptics run,
    that bit (and the rumble emulation) must be off, otherwise the controller ignores the
    audio channels that drive the actuators."""
    c = bytearray(47)
    if o.audio_haptics:
        c[0] = 0x04 | 0x08                       # triggers only: actuators follow the audio
    else:
        c[0] = 0x01 | 0x02 | 0x04 | 0x08         # rumble emulation, rumble-not-haptics, triggers
        c[2] = max(0, min(255, int(o.rumble_right)))
        c[3] = max(0, min(255, int(o.rumble_left)))
    c[1] = 0x01 | 0x04 | 0x10                    # mic LED, lightbar, player LEDs
    c[8] = o.mute_led & 0xFF
    c[10:21] = bytes(o.right_trigger)[:11].ljust(11, b"\0")
    c[21:32] = bytes(o.left_trigger)[:11].ljust(11, b"\0")
    c[38] = (0 if o.audio_haptics else 0x04) | (0x02 if o.release_lightbar else 0)
    c[41] = 0x02 if o.release_lightbar else 0    # fade out the blue start-up light
    c[42] = o.led_brightness & 0xFF
    c[43] = o.player_leds & 0x1F
    c[44], c[45], c[46] = (max(0, min(255, int(v))) for v in o.led)
    return bytes(c)


def build_output(o, bluetooth, seq=0):
    common = build_common(o)
    if not bluetooth:
        return bytes([USB_OUTPUT_ID]) + common
    r = bytearray(BT_OUTPUT_LEN)
    r[0] = BT_OUTPUT_ID
    r[1] = (seq & 0x0F) << 4
    r[2] = 0x10
    r[3:50] = common
    struct.pack_into("<I", r, 74, zlib.crc32(bytes([0xA2]) + bytes(r[:74])) & 0xFFFFFFFF)
    return bytes(r)


def is_physical(path):
    """Real Sony controllers are a USB interface (…&MI_03…) or a Bluetooth HID device ({00001124-…}).
    Virtual ones (ViGEm DualShock 4 from DualPad or DS4Windows, DSX's virtual DualSense) are neither,
    and must never be opened as input: DualPad would read its own virtual controller back in."""
    p = (path.decode("utf-8", "ignore") if isinstance(path, bytes) else str(path)).lower()
    return "&mi_" in p or "00001124" in p


def find_controllers():
    """HID entries of connected DualSense controllers (one per controller)."""
    import hid
    found, seen = [], set()
    for info in hid.enumerate(VENDOR_SONY, 0):
        if info.get("product_id") not in SUPPORTED_PIDS or not is_physical(info["path"]):
            continue
        if info.get("usage_page") not in (0x01, 0) or info.get("usage") not in (0x05, 0):
            continue
        if info["path"] not in seen:
            seen.add(info["path"])
            found.append(info)
    return found


class DualSense(HidController):
    kind = "dualsense"
    caps = CAPS["dualsense"]
    sensor_tick = 1 / 3_000_000          # 1/3 microsecond
    sensor_wrap = 0xFFFFFFFF

    @property
    def model(self):
        return "DualSense Edge" if self.info.get("product_id") == PID_DUALSENSE_EDGE else "DualSense"

    def _init_device(self):
        try:
            self.calibration = parse_calibration(self._dev.get_feature_report(FEATURE_CALIBRATION, 41))
        except Exception:
            self.calibration = None
        try:
            mac = self._dev.get_feature_report(FEATURE_PAIRING, 20)
            if mac and len(mac) >= 7:
                self.mac = ":".join(f"{b:02X}" for b in reversed(mac[1:7]))
        except Exception:
            pass

    def _detect_bluetooth(self, data):
        if data[0] == BT_INPUT_ID:
            return True
        if data[0] == USB_INPUT_ID and len(data) >= 64:
            return False
        return None

    def _parse(self, data):
        return parse_input(data)

    def _build(self, output, bluetooth, seq):
        return build_output(output, bluetooth, seq)
