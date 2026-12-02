"""DualShock 4 (PS4) HID protocol, following the Linux driver (hid-playstation.c).

  USB input : report 0x01, 64 bytes, common block from byte 1
  BT input  : report 0x11, 78 bytes, common block from byte 3
  USB output: report 0x05, 32 bytes
  BT output : report 0x11, 78 bytes, CRC32 over 0xA2 + first 74 bytes
"""

import struct
import zlib

from .device_base import CAPS, HidController, InputState, battery_from_ds4_status
from .dualsense import VENDOR_SONY, is_physical, parse_buttons, parse_touch

PIDS = (0x05C4, 0x09CC, 0x0BA0)     # v1, v2, wireless USB adapter
USB_INPUT_ID, BT_INPUT_ID = 0x01, 0x11
USB_OUTPUT_ID, BT_OUTPUT_ID = 0x05, 0x11
FEATURE_CALIBRATION = 0x02          # reading it switches BT into full reports


def parse_input(report):
    if not report:
        return None
    if report[0] == USB_INPUT_ID and len(report) >= 64:
        base = 1
    elif report[0] == BT_INPUT_ID and len(report) >= 78:
        base = 3
    else:
        return None             # includes the short BT 0x01 reports before full mode
    d = bytes(report[base:])
    s = InputState()
    s.lx, s.ly, s.rx, s.ry = d[0], d[1], d[2], d[3]
    s.buttons = parse_buttons(d[4], d[5], d[6])
    s.buttons["mute"] = False
    s.l2, s.r2 = d[7], d[8]
    s.timestamp = struct.unpack_from("<H", d, 9)[0]
    s.gyro = struct.unpack_from("<hhh", d, 12)
    s.accel = struct.unpack_from("<hhh", d, 18)
    s.battery, s.charging = battery_from_ds4_status(d[29])
    s.touches = (parse_touch(d[34:38]), parse_touch(d[38:42]))
    return s


BT_POLL_DEFAULT_MS = 4


def build_output(o, bluetooth, seq=0, poll_ms=BT_POLL_DEFAULT_MS):
    """poll_ms (Bluetooth only): report interval in ms, 1-16. Sent in the low bits of byte 1,
    as DS4Windows does; the controller then reports at 1000/poll_ms Hz."""
    common = bytes([
        0x01 | 0x02,                         # rumble + lightbar
        0x00, 0x00,
        max(0, min(255, int(o.rumble_right))),
        max(0, min(255, int(o.rumble_left))),
        *(max(0, min(255, int(v))) for v in o.led),
        0x00, 0x00,                          # no hardware flashing
    ])
    if not bluetooth:
        return (bytes([USB_OUTPUT_ID]) + common).ljust(32, b"\0")
    r = bytearray(78)
    r[0] = BT_OUTPUT_ID
    r[1] = 0xC0 | (max(1, min(16, int(poll_ms))) & 0x3F)    # HID + CRC32 + report interval
    r[3:13] = common
    struct.pack_into("<I", r, 74, zlib.crc32(bytes([0xA2]) + bytes(r[:74])) & 0xFFFFFFFF)
    return bytes(r)


def find_controllers():
    import hid
    found, seen = [], set()
    for info in hid.enumerate(VENDOR_SONY, 0):
        if info.get("product_id") not in PIDS or not is_physical(info["path"]):
            continue                         # skips virtual DS4s (DualPad's own, DS4Windows)
        if info.get("usage_page") not in (0x01, 0) or info.get("usage") not in (0x05, 0):
            continue
        if info["path"] not in seen:
            seen.add(info["path"])
            found.append(info)
    return found


class DualShock4(HidController):
    kind = "ds4"
    caps = CAPS["ds4"]
    sensor_tick = 16 / 3 / 1_000_000       # 5.33 microseconds
    sensor_wrap = 0xFFFF
    bt_poll_ms = BT_POLL_DEFAULT_MS

    def set_bt_poll(self, ms):
        if ms != self.bt_poll_ms:
            self.bt_poll_ms = ms
            with self._lock:
                self._dirty = True

    def _init_device(self):
        try:
            self._dev.get_feature_report(FEATURE_CALIBRATION, 37)
        except Exception:
            pass
        serial = (self.info.get("serial_number") or "").replace("-", ":").upper()
        if len(serial) == 17 and serial.count(":") == 5:
            self.mac = serial
        else:
            try:
                buf = self._dev.get_feature_report(0x12, 16)
                if buf and len(buf) >= 7:
                    self.mac = ":".join(f"{b:02X}" for b in reversed(buf[1:7]))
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
        return build_output(output, bluetooth, seq, self.bt_poll_ms)
