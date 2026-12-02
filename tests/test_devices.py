import collections
import os
import struct
import sys
import unittest
import zlib
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dualpad.core import ds4, dualsense, engine, profiles, vpad, xbox  # noqa: E402
from dualpad.core.device_base import InputState, OutputState, Touch, battery_from_ds4_status  # noqa: E402


def ds4_usb_report(**kw):
    r = bytearray(64)
    r[0] = 0x01
    b = 1
    r[b + 0], r[b + 1], r[b + 2], r[b + 3] = kw.get("sticks", (128, 128, 128, 128))
    r[b + 4] = kw.get("b0", 0x08)
    r[b + 5] = kw.get("b1", 0)
    r[b + 6] = kw.get("b2", 0)
    r[b + 7], r[b + 8] = kw.get("triggers", (0, 0))
    struct.pack_into("<H", r, b + 9, 4321)
    struct.pack_into("<hhh", r, b + 12, 7, -8, 9)
    r[b + 29] = kw.get("status", 0x05)
    r[b + 34] = kw.get("touch0", 0x80)
    r[b + 35], r[b + 36], r[b + 37] = 0x10, 0x21, 0x30
    r[b + 38] = 0x80
    return bytes(r)


class DS4Tests(unittest.TestCase):
    def test_usb_parse(self):
        s = ds4.parse_input(ds4_usb_report(sticks=(1, 2, 3, 4), b0=0x22, b1=0x10, b2=0x01,
                                           triggers=(50, 250), status=0x07, touch0=0x05))
        self.assertEqual((s.lx, s.ly, s.rx, s.ry, s.l2, s.r2), (1, 2, 3, 4, 50, 250))
        self.assertTrue(s.buttons["cross"] and s.buttons["create"] and s.buttons["ps"])
        self.assertTrue(s.buttons["dpad_right"])                 # low nibble 2 = right
        self.assertEqual(s.gyro, (7, -8, 9))
        self.assertEqual(s.timestamp, 4321)
        self.assertEqual((s.battery, s.charging), (75, "discharging"))
        self.assertTrue(s.touches[0].active)
        self.assertEqual(s.touches[0].x, 0x110)

    def test_bt_parse_offset(self):
        usb = ds4_usb_report(sticks=(9, 8, 7, 6))
        bt = bytearray(78)
        bt[0] = 0x11
        bt[3:3 + 63] = usb[1:]
        s = ds4.parse_input(bytes(bt))
        self.assertEqual((s.lx, s.ly, s.rx, s.ry), (9, 8, 7, 6))

    def test_short_bt_report_ignored(self):
        self.assertIsNone(ds4.parse_input(bytes([0x01] + [0] * 9)))

    def test_output(self):
        o = OutputState(rumble_left=200, rumble_right=40, led=(1, 2, 3))
        usb = ds4.build_output(o, bluetooth=False)
        self.assertEqual((len(usb), usb[0], usb[4], usb[5], tuple(usb[6:9])), (32, 0x05, 40, 200, (1, 2, 3)))
        bt = ds4.build_output(o, bluetooth=True)
        self.assertEqual((len(bt), bt[0], bt[1], bt[6], bt[7]), (78, 0x11, 0xC0 | 4, 40, 200))
        self.assertEqual(struct.unpack_from("<I", bt, 74)[0], zlib.crc32(b"\xa2" + bt[:74]) & 0xFFFFFFFF)

    def test_virtual_controllers_are_not_inputs(self):
        # typical paths of a real USB and Bluetooth controller, and of a ViGEm virtual DualShock 4
        real_usb = b"\\\\?\\HID#VID_054C&PID_0CE6&MI_03#a&1234abcd&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}"
        real_bt = b"\\\\?\\HID#{00001124-0000-1000-8000-00805f9b34fb}_VID&0002054c_PID&05c4#8&2b&0&0000#{4d1e}"
        virtual = b"\\\\?\\HID#VID_054C&PID_05C4&REV_0100#2&306dbbd&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}"
        self.assertTrue(dualsense.is_physical(real_usb))
        self.assertTrue(dualsense.is_physical(real_bt))
        self.assertFalse(dualsense.is_physical(virtual))

    def test_connection_from_path(self):
        # a Bluetooth controller's first (short, zero-padded) report looks like USB; the path decides
        from dualpad.core.device_base import bluetooth_from_path
        self.assertTrue(bluetooth_from_path(b"\\\\?\\HID#{00001124-0000-1000-8000-00805f9b34fb}_VID&0002054c"))
        self.assertFalse(bluetooth_from_path(b"\\\\?\\HID#VID_054C&PID_0CE6&MI_03#a&1234abcd&0&0000"))
        self.assertIsNone(bluetooth_from_path(""))

    def test_battery(self):
        self.assertEqual(battery_from_ds4_status(0x15), (55, "charging"))
        self.assertEqual(battery_from_ds4_status(0x1B), (100, "full"))
        self.assertEqual(battery_from_ds4_status(0x0A), (100, "discharging"))


class DS4HatTest(unittest.TestCase):
    def test_hat_right(self):
        s = ds4.parse_input(ds4_usb_report(b0=0x02))
        self.assertTrue(s.buttons["dpad_right"])
        self.assertFalse(s.buttons["dpad_down"])


class XboxTests(unittest.TestCase):
    def test_conversion(self):
        gp = xbox.XINPUT_GAMEPAD(wButtons=0x1000 | 0x0400 | 0x0010 | 0x0001, bLeftTrigger=200, bRightTrigger=10,
                                 sThumbLX=32767, sThumbLY=32767, sThumbRX=-32768, sThumbRY=0)
        s = xbox.state_from_xinput(gp)
        self.assertTrue(s.buttons["cross"] and s.buttons["ps"] and s.buttons["options"] and s.buttons["dpad_up"])
        self.assertEqual((s.lx, s.ly), (255, 0))        # right, up
        self.assertEqual(s.rx, 0)
        self.assertTrue(s.buttons["l2"])
        self.assertFalse(s.buttons["r2"])


class DualSenseHapticsFlagTest(unittest.TestCase):
    def test_audio_haptics_clears_rumble_bits(self):
        normal = dualsense.build_common(OutputState(rumble_left=100))
        haptic = dualsense.build_common(OutputState(rumble_left=100, audio_haptics=True))
        self.assertEqual(normal[0] & 0x03, 0x03)
        self.assertEqual(haptic[0] & 0x03, 0x00)        # no 'rumble instead of haptics'
        self.assertEqual(haptic[3], 0)
        self.assertEqual(haptic[0] & 0x0C, 0x0C)        # triggers still work


class VpadModeTests(unittest.TestCase):
    def test_modes(self):
        self.assertTrue(engine.wants_vpad("always", False, None))
        self.assertFalse(engine.wants_vpad("games", False, None))
        self.assertTrue(engine.wants_vpad("games", True, None))
        self.assertFalse(engine.wants_vpad("manual", True, None))
        self.assertTrue(engine.wants_vpad("manual", False, True))
        self.assertFalse(engine.wants_vpad("always", True, False))


class ActionAndTouchpadTests(unittest.TestCase):
    def _engine(self, profile):
        e = object.__new__(engine.Engine)
        e.profile = profile
        e.haptics = None
        e._haptics_cfg = None
        e._actions = collections.deque()
        return e

    def _rt(self, caps=("gyro", "touchpad")):
        dev = mock.Mock()
        dev.caps = set(caps)
        rt = mock.Mock()
        rt.dev = dev
        rt.gyro = None
        rt.vpad = None
        rt.prev_actions = set()
        rt.kbm = mock.Mock()
        from dualpad.core.motion import TouchpadProcessor
        rt.touch = TouchpadProcessor()
        return rt

    def test_touchpad_off_never_moves_mouse(self):
        p = profiles.normalize({"touchpad": {"mouse": False}})
        e, rt = self._engine(p), self._rt()
        with mock.patch.object(engine.inputsim, "mouse_move") as mm, \
                mock.patch.object(engine.inputsim, "mouse_button") as mb:
            for x in range(100, 900, 50):
                s = InputState()
                s.touches = (Touch(True, 1, x, 400), Touch())
                s.buttons["touchpad"] = x > 600
                e._process(rt, s)
        mm.assert_not_called()
        mb.assert_not_called()

    def test_action_queued_once_per_press(self):
        p = profiles.normalize({"mapping": {"mute": "ACTION_TOGGLE_GYRO"}})
        e, rt = self._engine(p), self._rt()
        for pressed in (True, True, False, True):
            s = InputState()
            s.buttons["mute"] = pressed
            e._process(rt, s)
        self.assertEqual([a for a, _ in e._actions], ["ACTION_TOGGLE_GYRO", "ACTION_TOGGLE_GYRO"])

    def test_actions_not_sent_to_game(self):
        p = profiles.normalize({"mapping": {"cross": "ACTION_SCREENSHOT"}})
        s = InputState()
        s.buttons["cross"] = True
        f = vpad.map_state(s, p)
        self.assertEqual(f.buttons, set())
        self.assertEqual(f.actions, {"ACTION_SCREENSHOT"})


class PollingTests(unittest.TestCase):
    def test_meter_measures_rate_and_jitter(self):
        from dualpad.core.polling import RateMeter
        m = RateMeter()
        t = 0.0
        for i in range(3000):                    # 3 s at 1000 Hz with a little alternating jitter
            t += 0.001 + (0.0001 if i % 2 else -0.0001)
            m.add(t)
        st = m.stats()
        self.assertAlmostEqual(st["hz"], 1000, delta=5)
        self.assertAlmostEqual(st["jitter_ms"], 0.1, delta=0.02)
        self.assertGreaterEqual(len(m.history), 2)

    def test_single_hiccup_does_not_inflate_spread(self):
        from dualpad.core.polling import RateMeter
        m = RateMeter()
        t = 0.0
        for i in range(500):                     # steady 1000 Hz with one 25 ms hiccup
            t += 0.025 if i == 250 else 0.001
            m.add(t)
        st = m.stats()
        self.assertLess(st["jitter_ms"], 0.05)
        self.assertAlmostEqual(st["max_ms"], 25.0, delta=0.1)   # still shown honestly as max

    def test_meter_ignores_pauses(self):
        from dualpad.core.polling import RateMeter
        m = RateMeter()
        t = 0.0
        for i in range(400):
            t += 0.004 if i != 200 else 2.0      # one 2 s pause in the middle
            m.add(t)
        self.assertAlmostEqual(m.stats()["hz"], 250, delta=2)

    def test_nominal(self):
        from dualpad.core.polling import nominal
        self.assertEqual(nominal(247.3), 250)
        self.assertEqual(nominal(986), 1000)
        self.assertEqual(nominal(512), 500)

    def test_ds4_bt_poll_interval_in_report(self):
        r = ds4.build_output(OutputState(), bluetooth=True, poll_ms=1)
        self.assertEqual(r[1], 0xC1)
        self.assertEqual(ds4.build_output(OutputState(), bluetooth=True, poll_ms=99)[1], 0xC0 | 16)

    def test_hidusbf_variant_choice(self):
        from dualpad.core.polling import _pick_variant
        names = ["hidusbf/DRIVER/SETUP.EXE", "hidusbf/DRIVER/AMD64/HIDUSBF.SYS",
                 "hidusbf/DRIVER/AMD64_AS/HIDUSBF.SYS", "hidusbf/DRIVER/AMD64_AS/NOPATCH/HIDUSBF.SYS",
                 "hidusbf/DRIVER/NTX86_AS/NOPATCH/HIDUSBF.SYS"]
        self.assertEqual(_pick_variant(names, False), "hidusbf/DRIVER/AMD64_AS/NOPATCH")
        self.assertEqual(_pick_variant(names, True), "hidusbf/DRIVER/AMD64_AS")

    def test_hidusbf_status_reads_registry(self):
        from dualpad.core.polling import hidusbf_status
        st = hidusbf_status()
        self.assertIn("service", st)
        self.assertIsInstance(st["devices"], list)


class LabelTests(unittest.TestCase):
    def test_target_labels_follow_emulation(self):
        self.assertEqual(profiles.target_label_for("A", "ds4"), "Kruisje ✕")
        self.assertEqual(profiles.target_label_for("A", "xbox360"), "A")
        self.assertEqual(profiles.target_label_for("ACTION_GAMEBAR", "ds4"), "Xbox Game Bar (Win+G)")


if __name__ == "__main__":
    unittest.main()
