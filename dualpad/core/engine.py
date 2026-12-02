"""The engine: owns controllers, virtual pads, profiles and all per-report processing.

Threads:
  - one reader thread per controller calls `_process` for every input report (~250/s)
  - ViGEm calls `_on_game_rumble` from its own thread
  - the UI thread calls everything else (scan, tick, profile changes); special actions that a
    button press triggers are queued by the reader thread and executed in `tick`
"""

import collections
import copy
import logging
import math
import threading
import time

from . import inputsim, profiles, triggers, vpad, winutil
from .ds4 import DualShock4
from .ds4 import find_controllers as find_ds4
from .dualsense import DualSense
from .dualsense import find_controllers as find_dualsense
from .motion import GyroProcessor, TouchpadProcessor
from .i18n import N_, t

log = logging.getLogger(__name__)


def battery_color(pct):
    if pct <= 20:
        return (255, 30, 20)
    if pct <= 50:
        return (255, 150, 0)
    return (0, 220, 90)


def wants_vpad(mode, game_recent, override):
    """Should the virtual controller be plugged in right now? (pure, tested)"""
    if override is not None:
        return override
    if mode == "always":
        return True
    if mode == "games":
        return game_recent
    return False      # manual: only when the user connects it


class PadRuntime:
    def __init__(self, engine, device):
        self.engine = engine
        self.dev = device
        device.on_input = self._on_input
        self.vpad = None
        self.vpad_error = None
        self.vpad_created = 0.0
        self.gyro = None
        self.touch = TouchpadProcessor()
        self.kbm = inputsim.OutputTracker()
        self.game_rumble = (0, 0)
        self.frame = vpad.PadFrame()
        self.prev_actions = set()
        self.last_active = time.monotonic()
        self.battery_warned = 101

    # `ds` kept as an alias: older code and the UI refer to rt.ds
    @property
    def ds(self):
        return self.dev

    @property
    def kind(self):
        return self.dev.kind

    def _on_input(self, dev, state):
        self.engine._process(self, state)

    def _on_game_rumble(self, large, small):
        self.game_rumble = (large, small)
        self.engine._push_rumble(self)

    def ensure_vpad(self, kind):
        if self.vpad is not None and self.vpad.kind == kind:
            return
        if self.vpad is not None:
            self.vpad.close()
            self.vpad = None
            self.game_rumble = (0, 0)
        if kind == "off":
            self.vpad_error = None
            return
        try:
            self.vpad = vpad.create(kind, on_rumble=self._on_game_rumble)
            self.vpad_created = time.monotonic()
            self.vpad_error = None
        except Exception as e:
            self.vpad = None
            self.vpad_error = str(e)
            log.warning("virtual controller failed: %s", e)

    def close(self):
        self.kbm.release_all()
        if self.vpad:
            self.vpad.close()
            self.vpad = None
        self.dev.close()


class Engine:
    def __init__(self):
        self.settings = profiles.load_settings()
        self.profiles = profiles.list_profiles()
        self.profile = self._find(self.settings.get("profile")) or self.profiles[0]
        self.manual_profile = self.profile["name"]
        self.pads = {}
        self.listeners = []
        self.foreground = ""
        self.hid_error = None
        self.haptics = None
        self.haptics_error = None
        self._haptics_cfg = None
        self._haptics_retry = 0.0
        self._last_slow_tick = 0.0
        self._game_seen = 0.0
        self.vpad_override = None        # None = automatic, True/False = user forced it
        self.vpad_wanted = False
        self._xbox_seen = {}             # slot -> consecutive scans seen (debounce)
        self._actions = collections.deque()
        self._lock = threading.Lock()
        try:
            from .haptics import AudioHaptics
            self.haptics = AudioHaptics()
        except Exception as e:
            self.haptics_error = t("Audio-onderdelen ontbreken: {error}", error=e)
        self.vpad_wanted = wants_vpad(self.settings["vpad_mode"], False, None)

    # ------------------------------------------------------------------ events
    def subscribe(self, fn):
        self.listeners.append(fn)

    def _emit(self, event, **data):
        for fn in list(self.listeners):
            try:
                fn(event, data)
            except Exception:
                log.exception("listener failed")

    def notify(self, text, kind="info"):
        self._emit("notify", text=text, kind=kind)

    # ------------------------------------------------------------------ profiles
    def _find(self, name):
        return next((p for p in self.profiles if p["name"] == name), None)

    def save_settings(self):
        self.settings["profile"] = self.manual_profile
        profiles.save_settings(self.settings)

    def switch_profile(self, name, manual=True, reason=""):
        p = self._find(name)
        if p is None or p is self.profile:
            return
        for rt in self.pads.values():
            rt.kbm.release_all()
        self.profile = p
        if manual:
            self.manual_profile = name
            self.save_settings()
        self.apply_profile()
        self._emit("profile_switched", name=name, manual=manual, reason=reason)

    def profile_edited(self):
        self.apply_profile()

    def save_profile(self):
        profiles.save_profile(self.profile)

    def create_profile(self, name, copy_from=None):
        base = copy.deepcopy(copy_from) if copy_from else {}
        base["name"] = name
        base["games"] = []
        p = profiles.save_profile(base)
        self.profiles.append(p)
        self._sort()
        self._emit("profiles_changed")
        return p

    def rename_profile(self, p, new_name):
        old = p["name"]
        profiles.delete_profile(old)
        p["name"] = new_name
        profiles.save_profile(p)
        if self.manual_profile == old:
            self.manual_profile = new_name
            self.save_settings()
        self._sort()
        self._emit("profiles_changed")

    def delete_profile(self, p):
        if p["name"] == profiles.DEFAULT_NAME:
            return
        profiles.delete_profile(p["name"])
        self.profiles.remove(p)
        if self.profile is p:
            self.profile = self.profiles[0]
            self.manual_profile = self.profile["name"]
            self.save_settings()
            self.apply_profile()
            self._emit("profile_switched", name=self.profile["name"], manual=True, reason="")
        self._emit("profiles_changed")

    def import_profile(self, path):
        p = profiles.import_profile(path, [x["name"] for x in self.profiles])
        self.profiles.append(p)
        self._sort()
        self._emit("profiles_changed")
        return p

    def _sort(self):
        self.profiles.sort(key=lambda p: (p["name"] != profiles.DEFAULT_NAME, p["name"].lower()))

    # ------------------------------------------------------------------ hardware discovery
    def _own_xinput_slots(self):
        slots = set()
        for rt in self.pads.values():
            if rt.vpad is not None and rt.vpad.kind == "xbox360":
                idx = rt.vpad.user_index
                if idx is not None:
                    slots.add(idx)
        return slots

    def _xbox_candidates(self):
        """XInput slots that are real controllers: not ours, and seen in two scans in a row."""
        from .xbox import connected_slots
        now = time.monotonic()
        # a virtual Xbox pad we just made may not have reported its slot yet: wait
        for rt in self.pads.values():
            if rt.vpad is not None and rt.vpad.kind == "xbox360" and rt.vpad.user_index is None \
                    and now - rt.vpad_created < 5:
                return []
        own = self._own_xinput_slots()
        present = set(connected_slots()) - own
        self._xbox_seen = {s: self._xbox_seen.get(s, 0) + 1 for s in present}
        return [s for s, n in self._xbox_seen.items() if n >= 2]

    def release_controllers(self, seconds=600):
        """Let go of all PlayStation controllers for a while (e.g. so hidusbf can restart one)."""
        self.hid_released_until = time.monotonic() + seconds
        for key in [k for k, rt in self.pads.items() if rt.kind in ("dualsense", "ds4")]:
            self.pads.pop(key).close()
        self._emit("pads_changed")

    def reclaim_controllers(self):
        self.hid_released_until = 0.0
        self.scan()

    @property
    def controllers_released(self):
        return time.monotonic() < getattr(self, "hid_released_until", 0.0)

    def scan(self):
        found = {}
        if self.controllers_released:
            return
        try:
            for info in find_dualsense():
                found[info["path"]] = (DualSense, info)
            if self.settings.get("ps4_input", True):
                for info in find_ds4():
                    found[info["path"]] = (DualShock4, info)
            self.hid_error = None
        except Exception as e:
            self.hid_error = str(e)
        if self.settings.get("xbox_input", True):
            try:
                from .xbox import XboxController
                for slot in self._xbox_candidates():
                    found[f"xinput:{slot}"] = (XboxController, slot)
            except Exception:
                log.exception("xinput scan failed")
        changed = False
        for key in list(self.pads):
            rt = self.pads[key]
            if key not in found or not rt.dev.connected:
                name = rt.dev.model
                rt.close()
                del self.pads[key]
                changed = True
                if self.settings.get("notify_connect", True):
                    self.notify(t("{name} losgekoppeld", name=name))
        for key, (cls, arg) in found.items():
            if key in self.pads:
                continue
            dev = cls(arg)
            try:
                dev.open()
            except Exception as e:
                self.hid_error = t("Kan de controller niet openen ({error}). Verborgen door HidHide?", error=e)
                log.warning("open failed: %s", e)
                continue
            if hasattr(dev, "set_bt_poll"):
                dev.set_bt_poll(self.settings.get("ds4_bt_poll_ms", 4))
            rt = PadRuntime(self, dev)
            if "gyro" in dev.caps:
                rt.gyro = GyroProcessor(dev.calibration, dev.sensor_tick, dev.sensor_wrap)
            self.pads[key] = rt
            changed = True
            self._apply_to(rt)
            if self.settings.get("notify_connect", True):
                self.notify(t("{name} verbonden", name=dev.model))
        if changed:
            self._sync_haptics()
            self._emit("pads_changed")

    # ------------------------------------------------------------------ outputs
    def _vpad_kind(self):
        return self.profile["emulation"] if self.vpad_wanted else "off"

    def apply_profile(self):
        for rt in self.pads.values():
            self._apply_to(rt)
        self._sync_haptics()

    def _apply_to(self, rt):
        p = self.profile
        rt.ensure_vpad(self._vpad_kind())
        rt.dev.update_output(
            left_trigger=triggers.build(p["left_trigger"]),
            right_trigger=triggers.build(p["right_trigger"]),
            led_brightness=p["led_brightness"],
            player_leds=p["player_leds"],
            led=self._led_color(rt, time.monotonic()),
            audio_haptics=self._haptics_cfg == "haptic" and rt.kind == "dualsense" and rt.dev.bluetooth is False,
        )
        self._push_rumble(rt)

    def set_vpad_override(self, value):
        """True = connect now, False = disconnect now, None = automatic."""
        self.vpad_override = value
        self._update_vpad_wanted(force=True)

    def _update_vpad_wanted(self, force=False):
        linger = self.settings.get("vpad_linger", 60)
        recent = time.monotonic() - self._game_seen < linger if self._game_seen else False
        want = wants_vpad(self.settings.get("vpad_mode", "games"), recent, self.vpad_override)
        if want != self.vpad_wanted or force:
            self.vpad_wanted = want
            for rt in self.pads.values():
                rt.ensure_vpad(self._vpad_kind())
            self._emit("vpad_state", connected=want)

    def apply_bt_poll(self):
        ms = self.settings.get("ds4_bt_poll_ms", 4)
        for rt in self.pads.values():
            if hasattr(rt.dev, "set_bt_poll"):
                rt.dev.set_bt_poll(ms)

    def calibrate_gyro(self):
        for rt in self.pads.values():
            if rt.gyro:
                rt.gyro.start_calibration()

    def power_off(self, rt):
        if rt.dev.bluetooth and rt.dev.mac:
            ok = winutil.bt_disconnect(rt.dev.mac)
            if ok:
                self.notify(t("{name} uitgezet", name=rt.dev.model))
            return ok
        return False

    # ------------------------------------------------------------------ haptics
    def _wanted_haptics_mode(self):
        h = self.profile["haptics"]
        if not h["enabled"] or self.haptics is None:
            return None
        if h["mode"] == "rumble":
            return "rumble"
        usb_ds = any(rt.kind == "dualsense" and rt.dev.bluetooth is False for rt in self.pads.values())
        if h["mode"] == "haptic":
            return "haptic"
        return "haptic" if usb_ds else "rumble"

    def _sync_haptics(self):
        if self.haptics is None:
            return
        h = self.profile["haptics"]
        mode = self._wanted_haptics_mode()
        before = self._haptics_cfg
        if mode is None:
            if self.haptics.running:
                self.haptics.stop()
            self._haptics_cfg = None
        elif self.haptics.running and self._haptics_cfg == mode:
            self.haptics.configure(h["focus"], h["strength"])
        else:
            used = self.haptics.start(mode, h["focus"], h["strength"])
            self._haptics_cfg = used
            self.haptics_error = self.haptics.error
        if self._haptics_cfg != before:
            for rt in self.pads.values():
                rt.dev.update_output(audio_haptics=self._haptics_cfg == "haptic" and rt.kind == "dualsense"
                                     and rt.dev.bluetooth is False)
                self._push_rumble(rt)

    def test_haptics(self):
        """Short pulse on the actuators. Runs in a thread (it blocks ~0.6 s)."""
        from .haptics import AudioHaptics
        targets = [rt for rt in self.pads.values() if rt.kind == "dualsense"]
        for rt in targets:
            rt.dev.update_output(audio_haptics=True)
        time.sleep(0.05)
        try:
            AudioHaptics().test_pulse()
        finally:
            for rt in targets:
                rt.dev.update_output(audio_haptics=self._haptics_cfg == "haptic" and rt.dev.bluetooth is False)

    # ------------------------------------------------------------------ per-report processing
    def _process(self, rt, state):
        p = self.profile
        suppress = {"touchpad"} if p["touchpad"]["mouse"] and "touchpad" in rt.dev.caps else ()
        frame = vpad.map_state(state, p, suppress)

        if rt.gyro is not None:
            g = rt.gyro.update(state, p["gyro"])
            if g:
                if g[0] == "mouse":
                    inputsim.mouse_move(g[1], g[2])
                else:
                    rx, ry = frame.right
                    frame.right = (max(-1.0, min(1.0, rx + g[1])), max(-1.0, min(1.0, ry + g[2])))

        if p["touchpad"]["mouse"] and "touchpad" in rt.dev.caps:
            ev = rt.touch.update(state, p["touchpad"], time.monotonic())
            if ev["dx"] or ev["dy"]:
                inputsim.mouse_move(ev["dx"], ev["dy"])
            if ev["wheel"]:
                inputsim.wheel(ev["wheel"])
            for b in ev["press"]:
                inputsim.mouse_button(b, True)
            for b in ev["release"]:
                inputsim.mouse_button(b, False)

        new_actions = frame.actions - rt.prev_actions
        rt.prev_actions = frame.actions
        for a in new_actions:
            self._actions.append((a, rt))

        if any(state.buttons.values()) or state.l2 > 40 or state.r2 > 40 or \
                max(abs(v - 128) for v in (state.lx, state.ly, state.rx, state.ry)) > 40:
            rt.last_active = time.monotonic()

        rt.kbm.update(frame.kbm)
        if rt.vpad is not None:
            rt.vpad.send(frame)
        rt.frame = frame
        if self._haptics_cfg == "rumble":
            self._push_rumble(rt)

    def _push_rumble(self, rt):
        k = self.profile["rumble_strength"] / 100
        gl, gr = rt.game_rumble
        if self._haptics_cfg == "haptic" and rt.kind == "dualsense" and self.haptics:
            # classic rumble is ignored while audio haptics run: mix it into the haptic stream
            self.haptics.game_rumble = (int(gl * k), int(gr * k))
            return
        al, ar = (self.haptics.rumble if self.haptics and self._haptics_cfg == "rumble" else (0, 0))
        rt.dev.update_output(rumble_left=int(max(gl * k, al)), rumble_right=int(max(gr * k, ar)))

    # ------------------------------------------------------------------ special actions (UI thread)
    def _run_action(self, action, rt):
        p = self.profile
        names = [x["name"] for x in self.profiles]

        def toggle(path, label):
            sect, key = path
            p[sect][key] = not p[sect][key]
            self.apply_profile()
            self.save_profile()
            self._emit("profile_edited")
            self.notify(t("{label} aan", label=label) if p[sect][key] else t("{label} uit", label=label))

        if action in ("ACTION_PROFILE_NEXT", "ACTION_PROFILE_PREV"):
            i = names.index(p["name"]) if p["name"] in names else 0
            step = 1 if action == "ACTION_PROFILE_NEXT" else -1
            name = names[(i + step) % len(names)]
            self.switch_profile(name, manual=True)
            self.notify(t("Profiel: {name}", name=profiles.display_name(name)))
        elif action == "ACTION_TOGGLE_GYRO":
            toggle(("gyro", "enabled"), t("Gyro"))
        elif action == "ACTION_TOGGLE_TOUCHPAD":
            toggle(("touchpad", "mouse"), t("Touchpad-muis"))
        elif action == "ACTION_TOGGLE_HAPTICS":
            toggle(("haptics", "enabled"), t("Geluid naar haptiek"))
        elif action == "ACTION_TOGGLE_VPAD":
            self.set_vpad_override(not self.vpad_wanted)
            self.notify(t("Virtuele controller verbonden") if self.vpad_wanted else
                        t("Virtuele controller losgekoppeld"))
        elif action == "ACTION_SCREENSHOT":
            inputsim.combo("WIN", "SHIFT", "S")
        elif action == "ACTION_GAMEBAR":
            inputsim.combo("WIN", "G")
        elif action == "ACTION_ALT_TAB":
            inputsim.combo("ALT", "TAB")
        elif action == "ACTION_TASKVIEW":
            inputsim.combo("WIN", "TAB")
        elif action == "ACTION_DESKTOP":
            inputsim.combo("WIN", "D")
        elif action == "ACTION_CONTROLLER_OFF":
            if not self.power_off(rt):
                self.notify(t("Uitzetten kan alleen via Bluetooth"), "warn")

    # ------------------------------------------------------------------ periodic (UI thread)
    def _led_color(self, rt, now):
        p = self.profile
        s = rt.dev.state
        if p["led_mode"] == "off":
            return (0, 0, 0)
        if p["low_battery_flash"] and s.charging == "discharging" and 0 < s.battery <= 15:
            return (255, 0, 0) if int(now * 2) % 2 == 0 else (0, 0, 0)
        base = battery_color(s.battery) if p["led_mode"] == "battery" and s.battery else tuple(p["led"])
        if p["charge_pulse"] and s.charging == "charging":
            f = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(now * 2.6))
            return tuple(int(c * f) for c in base)
        return base

    def tick(self):
        now = time.monotonic()
        while self._actions:
            action, rt = self._actions.popleft()
            try:
                self._run_action(action, rt)
            except Exception:
                log.exception("action %s failed", action)
        for rt in self.pads.values():
            if "led" in rt.dev.caps:
                rt.dev.update_output(led=self._led_color(rt, now))
            if "haptics" in rt.dev.caps:
                # the USB/BT type is only known after the first report, so keep this in sync
                rt.dev.update_output(audio_haptics=self._haptics_cfg == "haptic" and rt.dev.bluetooth is False)
        if now - self._last_slow_tick >= 1.0:
            self._last_slow_tick = now
            self._slow_tick(now)

    def _slow_tick(self, now):
        exe = winutil.foreground_exe()
        known = {g for p in self.profiles for g in p["games"]}
        if winutil.is_game_in_foreground(exe, known):
            self._game_seen = now
        self._update_vpad_wanted()
        if exe != self.foreground:
            self.foreground = exe
            self._emit("foreground", exe=exe)
            self._auto_switch(exe)
        want = self._wanted_haptics_mode()
        if want != self._haptics_cfg and now - self._haptics_retry >= 5.0:
            self._haptics_retry = now
            self._sync_haptics()
        idle_min = self.settings.get("idle_off_minutes", 0)
        for rt in list(self.pads.values()):
            s = rt.dev.state
            if self.settings.get("notify_battery", True) and s.charging == "discharging" and s.battery:
                for level in (20, 10):
                    if s.battery <= level < rt.battery_warned:
                        rt.battery_warned = level
                        self.notify(t("{name}: batterij {pct}%", name=rt.dev.model, pct=s.battery), "warn")
            elif s.charging in ("charging", "full"):
                rt.battery_warned = 101
            if idle_min and rt.dev.bluetooth and now - rt.last_active > idle_min * 60:
                rt.last_active = now
                self.power_off(rt)

    def _auto_switch(self, exe):
        if not self.settings.get("auto_switch", True) or not exe:
            return
        match = next((p for p in self.profiles if exe in p["games"]), None)
        if match:
            self.switch_profile(match["name"], manual=False, reason=exe)
        elif self.profile["name"] != self.manual_profile and self.profile["games"]:
            self.switch_profile(self.manual_profile, manual=False, reason="")

    def shutdown(self):
        if self.haptics:
            self.haptics.stop()
        for rt in self.pads.values():
            rt.close()
        self.pads.clear()
