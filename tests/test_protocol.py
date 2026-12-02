import os
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dualpad.core import dualsense, inputsim, motion, profiles, triggers, vpad  # noqa: E402
from dualpad.core.dualsense import InputState, Touch  # noqa: E402


def usb_report(**kw):
    r = bytearray(64)
    r[0] = 0x01
    d = 1
    r[d + 0], r[d + 1], r[d + 2], r[d + 3] = kw.get("sticks", (128, 128, 128, 128))
    r[d + 4], r[d + 5] = kw.get("triggers", (0, 0))
    r[d + 7] = kw.get("b0", 0x08)
    r[d + 8] = kw.get("b1", 0)
    r[d + 9] = kw.get("b2", 0)
    struct.pack_into("<hhh", r, d + 15, 1, -2, 3)
    struct.pack_into("<I", r, d + 27, kw.get("ts", 123456))
    r[d + 32] = 0x80
    r[d + 36] = 0x80
    r[d + 52] = kw.get("status", 0x07)
    return bytes(r)


class ParseTests(unittest.TestCase):
    def test_usb_basic(self):
        s = dualsense.parse_input(usb_report(sticks=(0, 255, 10, 20), triggers=(100, 200),
                                             b0=0x20, b1=0x01, b2=0x01, status=0x15))
        self.assertEqual((s.lx, s.ly, s.rx, s.ry), (0, 255, 10, 20))
        self.assertEqual((s.l2, s.r2), (100, 200))
        self.assertTrue(s.buttons["cross"] and s.buttons["dpad_up"] and s.buttons["l1"] and s.buttons["ps"])
        self.assertFalse(s.buttons["circle"])
        self.assertEqual(s.gyro, (1, -2, 3))
        self.assertEqual(s.timestamp, 123456)
        self.assertEqual((s.battery, s.charging), (55, "charging"))

    def test_hat_neutral(self):
        s = dualsense.parse_input(usb_report(b0=0x08))
        self.assertFalse(any(s.buttons[b] for b in ("dpad_up", "dpad_down", "dpad_left", "dpad_right")))

    def test_bt_offset(self):
        usb = usb_report(sticks=(1, 2, 3, 4), b0=0x40)
        bt = bytearray(78)
        bt[0] = 0x31
        bt[2:2 + 63] = usb[1:]
        s = dualsense.parse_input(bytes(bt))
        self.assertEqual((s.lx, s.ly, s.rx, s.ry), (1, 2, 3, 4))
        self.assertTrue(s.buttons["circle"])

    def test_bad_report(self):
        self.assertIsNone(dualsense.parse_input(b"\x01\x02"))
        self.assertIsNone(dualsense.parse_input(b""))

    def test_calibration(self):
        buf = bytearray(41)
        buf[0] = 0x05
        # bias 10,-5,3 ; plus/minus +-8800 ; speed 540/540
        struct.pack_into("<9h2h", buf, 1, 10, -5, 3, 8800, -8800, 8800, -8800, 8800, -8800, 540, 540)
        cal = dualsense.parse_calibration(buf)
        self.assertEqual(cal["bias"], (10, -5, 3))
        self.assertAlmostEqual(cal["scale"][0], 1080 / 17600, places=4)

    def test_calibration_garbage_falls_back(self):
        cal = dualsense.parse_calibration(bytes(41))
        self.assertAlmostEqual(cal["scale"][1], 1 / dualsense.GYRO_RAW_PER_DPS)


class OutputTests(unittest.TestCase):
    def test_usb_layout(self):
        o = dualsense.OutputState(rumble_left=200, rumble_right=50, led=(1, 2, 3), player_leds=0x1F,
                                  right_trigger=triggers.weapon(4, 7, 6))
        r = dualsense.build_output(o, bluetooth=False)
        self.assertEqual(len(r), 48)
        self.assertEqual((r[0], r[3], r[4]), (0x02, 50, 200))
        self.assertEqual(r[1 + 10], triggers.MODE_WEAPON)
        self.assertEqual(r[1 + 21], triggers.MODE_OFF)
        self.assertEqual(tuple(r[45:48]), (1, 2, 3))

    def test_clamps(self):
        o = dualsense.OutputState(rumble_left=999, led=(300, -5, 10))
        r = dualsense.build_output(o, bluetooth=False)
        self.assertEqual(r[4], 255)
        self.assertEqual(tuple(r[45:48]), (255, 0, 10))

    def test_bt_crc(self):
        r = dualsense.build_output(dualsense.OutputState(), bluetooth=True, seq=3)
        self.assertEqual((len(r), r[0], r[1]), (78, 0x31, 0x30))
        self.assertEqual(struct.unpack_from("<I", r, 74)[0], zlib.crc32(b"\xa2" + r[:74]) & 0xFFFFFFFF)


class TriggerTests(unittest.TestCase):
    def test_lengths(self):
        for name, (fn, _p) in triggers.EFFECTS.items():
            self.assertEqual(len(fn()), 11, name)

    def test_weapon(self):
        e = triggers.weapon(2, 5, 8)
        self.assertEqual((e[0], e[1] | e[2] << 8, e[3]), (0x25, (1 << 2) | (1 << 5), 7))

    def test_feedback_zones(self):
        e = triggers.feedback(5, 1)
        self.assertEqual(e[1] | e[2] << 8, 0b1111100000)

    def test_build_and_clamp(self):
        self.assertEqual(triggers.build({"mode": "vibration", "frequency": 999})[9], 255)
        self.assertEqual(triggers.build({"mode": "nonsense"})[0], 0x05)
        self.assertEqual(triggers.build(None)[0], 0x05)


class StickTests(unittest.TestCase):
    CFG = {"deadzone": 8, "outer": 0, "anti_deadzone": 0, "curve": "linear", "invert_y": False}

    def test_center_and_full(self):
        self.assertEqual(vpad.shape_stick(128, 128, self.CFG), (0.0, 0.0))
        x, y = vpad.shape_stick(128, 0, self.CFG)
        self.assertAlmostEqual(y, 1.0, places=2)          # pushed up -> +1
        self.assertEqual(x, 0.0)
        self.assertAlmostEqual(vpad.shape_stick(255, 128, dict(self.CFG, deadzone=0))[0], 1.0, places=3)

    def test_outer_deadzone_reaches_full_early(self):
        cfg = dict(self.CFG, deadzone=0, outer=10)
        self.assertAlmostEqual(vpad.shape_stick(243, 128, cfg)[0], 1.0, places=2)

    def test_anti_deadzone(self):
        cfg = dict(self.CFG, deadzone=5, anti_deadzone=20)
        x, _ = vpad.shape_stick(140, 128, cfg)
        self.assertGreaterEqual(x, 0.2)

    def test_curve_precise_is_lower_mid(self):
        lin = vpad.shape_stick(192, 128, dict(self.CFG, deadzone=0))[0]
        pre = vpad.shape_stick(192, 128, dict(self.CFG, deadzone=0, curve="precise"))[0]
        self.assertLess(pre, lin)

    def test_trigger(self):
        self.assertEqual(vpad.shape_trigger(3, 2), 0.0)
        self.assertEqual(vpad.shape_trigger(255, 2), 1.0)
        self.assertEqual(vpad.shape_trigger(128, 0, 50), 1.0)


class MappingTests(unittest.TestCase):
    def test_remap_pad_and_keys(self):
        p = profiles.normalize({"mapping": {"cross": "B", "l2": "LT", "triangle": "KEY_SPACE",
                                            "square": "MOUSE_LEFT"}})
        s = InputState()
        for b in ("cross", "l2", "triangle", "square"):
            s.buttons[b] = True
        f = vpad.map_state(s, p)
        self.assertEqual(f.buttons, {"B"})
        self.assertEqual(f.kbm, {"KEY_SPACE", "MOUSE_LEFT"})
        self.assertEqual(f.lt, 1.0)

    def test_suppress(self):
        p = profiles.normalize({})
        s = InputState()
        s.buttons["touchpad"] = True
        self.assertEqual(vpad.map_state(s, p, suppress={"touchpad"}).buttons, set())

    def test_output_tracker_edges(self):
        events = []
        t = inputsim.OutputTracker(sender=lambda target, down: events.append((target, down)))
        t.update({"KEY_A"})
        t.update({"KEY_A", "MOUSE_LEFT"})
        t.update(set())
        self.assertEqual(events, [("KEY_A", True), ("MOUSE_LEFT", True), ("KEY_A", False), ("MOUSE_LEFT", False)]
                         if events[2][0] == "KEY_A" else
                         [("KEY_A", True), ("MOUSE_LEFT", True), ("MOUSE_LEFT", False), ("KEY_A", False)])


class ProfileTests(unittest.TestCase):
    def test_normalize_drops_junk_and_fills_defaults(self):
        p = profiles.normalize({"mapping": {"cross": "BOGUS"}, "unknown": 1, "gyro": {"sens_x": "3.5"}})
        self.assertEqual(p["mapping"]["cross"], "A")
        self.assertNotIn("unknown", p)
        self.assertEqual(p["gyro"]["sens_x"], 3.5)
        self.assertEqual(p["gyro"]["output"], "mouse")

    def test_v1_profile_migrates(self):
        p = profiles.normalize({"left_deadzone": 15, "invert_ry": True, "battery_led": True})
        self.assertEqual(p["left_stick"]["deadzone"], 15)
        self.assertTrue(p["right_stick"]["invert_y"])
        self.assertEqual(p["led_mode"], "battery")

    def test_save_load_import(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as out:
            old = profiles.PROFILE_DIR
            profiles.PROFILE_DIR = d
            try:
                profiles.save_profile({"name": "Race", "games": ["Forza.EXE"]})
                names = [p["name"] for p in profiles.list_profiles()]
                self.assertEqual(names[0], profiles.DEFAULT_NAME)
                self.assertIn("Race", names)
                path = os.path.join(out, "export.json")
                profiles.export_profile({"name": "Race"}, path)
                imported = profiles.import_profile(path, names)
                self.assertEqual(imported["name"], "Race (2)")
                race = [p for p in profiles.list_profiles() if p["name"] == "Race"][0]
                self.assertEqual(race["games"], ["forza.exe"])
            finally:
                profiles.PROFILE_DIR = old


def gyro_state(raw, ts, buttons=()):
    s = InputState()
    s.gyro = raw
    s.timestamp = ts
    for b in buttons:
        s.buttons[b] = True
    return s


class GyroTests(unittest.TestCase):
    CFG = dict(profiles.DEFAULT_PROFILE["gyro"], enabled=True, activation="always", smoothing=0)

    def test_still_controller_does_not_move(self):
        g = motion.GyroProcessor({"bias": (5, 5, 5), "scale": (1 / 16.384,) * 3})
        ts, moved = 0, 0
        for _ in range(500):
            ts += 12000   # 4 ms
            r = g.update(gyro_state((5, 5, 5), ts), self.CFG)
            moved += abs(r[1]) + abs(r[2])
        self.assertEqual(moved, 0)

    def test_yaw_moves_mouse_left(self):
        g = motion.GyroProcessor({"bias": (0, 0, 0), "scale": (1 / 16.384,) * 3})
        ts, dx = 0, 0
        for _ in range(250):          # 1 s at 30 deg/s positive yaw
            ts += 12000
            r = g.update(gyro_state((0, int(30 * 16.384), 0), ts), self.CFG)
            dx += r[1]
        # 30 deg * sens 8 px/deg = 240 px to the left
        self.assertAlmostEqual(dx, -240, delta=12)

    def test_hold_activation(self):
        g = motion.GyroProcessor()
        cfg = dict(self.CFG, activation="hold", button="l2")
        self.assertIsNone(g.update(gyro_state((0, 500, 0), 12000), cfg))
        self.assertIsNotNone(g.update(gyro_state((0, 500, 0), 24000, ["l2"]), cfg))

    def test_toggle_activation(self):
        g = motion.GyroProcessor()
        cfg = dict(self.CFG, activation="toggle", button="cross")
        ts = 0
        seq = [[], ["cross"], ["cross"], [], [], ["cross"], []]
        active = []
        for b in seq:
            ts += 12000
            g.update(gyro_state((0, 0, 0), ts, b), cfg)
            active.append(g.active)
        self.assertEqual(active, [False, True, True, True, True, False, False])

    def test_calibration_learns_bias(self):
        g = motion.GyroProcessor({"bias": (0, 0, 0), "scale": (1 / 16.384,) * 3})
        g.start_calibration()
        ts = 0
        for _ in range(400):
            ts += 12000
            g.update(gyro_state((40, -30, 12), ts), self.CFG)
        self.assertFalse(g.calibrating)
        self.assertEqual([round(b) for b in g.bias], [40, -30, 12])

    def test_auto_calibration_fixes_wrong_factory_bias(self):
        g = motion.GyroProcessor({"bias": (0, 0, 0), "scale": (1 / 16.384,) * 3})
        ts, last = 0, None
        for k in range(1500):           # 6 s lying still, drift ~3 deg/s, a little sensor noise
            ts += 12000
            noise = (k * 7) % 5 - 2
            last = g.update(gyro_state((50 + noise, 40 - noise, -30 + noise), ts), self.CFG)
        for got, want in zip(g.bias, (50, 40, -30)):
            self.assertAlmostEqual(got, want, delta=2)
        self.assertEqual((last[1], last[2]), (0, 0))      # cursor stands still

    def test_real_rotation_is_not_learned_as_drift(self):
        g = motion.GyroProcessor({"bias": (0, 0, 0), "scale": (1 / 16.384,) * 3})
        ts = 0
        for _ in range(1000):           # steady 20 deg/s turn
            ts += 12000
            g.update(gyro_state((0, int(20 * 16.384), 0), ts), self.CFG)
        self.assertEqual([round(b) for b in g.bias], [0, 0, 0])

    def test_stick_output_has_floor(self):
        g = motion.GyroProcessor({"bias": (0, 0, 0), "scale": (1 / 16.384,) * 3})
        cfg = dict(self.CFG, output="stick", stick_min=20)
        r = g.update(gyro_state((0, int(3 * 16.384), 0), 12000), cfg)
        self.assertEqual(r[0], "stick")
        self.assertGreaterEqual(abs(r[1]), 0.2)


def touch_state(points, click=False):
    s = InputState()
    ts = [Touch(True, i, x, y) for i, (x, y) in enumerate(points)]
    while len(ts) < 2:
        ts.append(Touch())
    s.touches = tuple(ts)
    s.buttons["touchpad"] = click
    return s


class TouchpadTests(unittest.TestCase):
    CFG = {"mouse": True, "sensitivity": 1.0, "tap_click": True, "scroll": True}

    def test_move(self):
        t = motion.TouchpadProcessor()
        t.update(touch_state([(500, 500)]), self.CFG, 0.0)
        ev = t.update(touch_state([(600, 450)]), self.CFG, 0.01)
        self.assertGreater(ev["dx"], 0)
        self.assertLess(ev["dy"], 0)

    def test_tap_is_click(self):
        t = motion.TouchpadProcessor()
        t.update(touch_state([(500, 500)]), self.CFG, 0.0)
        ev = t.update(touch_state([]), self.CFG, 0.08)
        self.assertEqual((ev["press"], ev["release"]), (["MOUSE_LEFT"], ["MOUSE_LEFT"]))

    def test_long_touch_is_not_click(self):
        t = motion.TouchpadProcessor()
        t.update(touch_state([(500, 500)]), self.CFG, 0.0)
        ev = t.update(touch_state([]), self.CFG, 0.6)
        self.assertEqual(ev["press"], [])

    def test_two_finger_click_is_right(self):
        t = motion.TouchpadProcessor()
        ev = t.update(touch_state([(400, 500), (900, 500)], click=True), self.CFG, 0.0)
        self.assertEqual(ev["press"], ["MOUSE_RIGHT"])
        ev = t.update(touch_state([(400, 500), (900, 500)]), self.CFG, 0.05)
        self.assertEqual(ev["release"], ["MOUSE_RIGHT"])

    def test_two_finger_scroll(self):
        t = motion.TouchpadProcessor()
        t.update(touch_state([(400, 500), (900, 500)]), self.CFG, 0.0)
        ev = t.update(touch_state([(400, 400), (900, 400)]), self.CFG, 0.3)
        self.assertGreater(ev["wheel"], 0)          # fingers up -> scroll up


if __name__ == "__main__":
    unittest.main()
