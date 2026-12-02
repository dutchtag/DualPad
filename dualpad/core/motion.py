"""Gyro aiming and touchpad-as-mouse processing. Pure logic, no I/O (easy to test)."""

import math

from .dualsense import GYRO_RAW_PER_DPS

SENSOR_TICK = 1 / 3_000_000          # DualSense sensor clock: 1/3 microsecond per tick


class GyroProcessor:
    """Turns raw gyro readings into mouse movement or a right-stick offset.

    - bias (drift) comes from a short calibration while the controller lies still;
      it also re-calibrates itself automatically when it notices the controller is still
    - small, slow movements are smoothed; fast movements pass through untouched
    """

    STILL_DPS = 1.5          # allowed noise (half the peak-to-peak spread) while 'still'
    MAX_DRIFT_DPS = 8.0      # never learn offsets larger than this as drift
    AUTO_CAL_SECONDS = 1.2

    def __init__(self, calibration=None, tick=SENSOR_TICK, wrap=0xFFFFFFFF):
        self.tick, self.wrap = tick, wrap
        cal = calibration or {}
        self.scale = tuple(cal.get("scale", (1 / GYRO_RAW_PER_DPS,) * 3))
        self.bias = [float(b) for b in cal.get("bias", (0, 0, 0))]
        self._ema = [0.0, 0.0]
        self._acc = [0.0, 0.0]
        self._cal = None             # manual calibration samples
        self._win = {"n": 0}          # running window for automatic drift correction
        self._first_auto = True
        self._last_ts = None
        self.toggled = False
        self._prev_button = False
        self.active = False
        self.rate = (0.0, 0.0)       # last (yaw, pitch) in deg/s, for the UI

    # ---------------------------------------------------------- calibration
    def start_calibration(self):
        self._cal = []

    @property
    def calibrating(self):
        return self._cal is not None

    def _feed_calibration(self, raw, dt):
        if self._cal is None:
            return
        self._cal.append(raw)
        if len(self._cal) * max(dt, 0.002) >= 1.5:
            n = len(self._cal)
            self.bias = [sum(s[i] for s in self._cal) / n for i in range(3)]
            self._cal = None

    def _auto_calibrate(self, raw, rates, dt):
        """Keep bias fresh: when the signal is steady (low noise) for a while, that level is drift.

        Steadiness is judged on the spread of the samples, not on their distance from zero,
        so a badly wrong starting bias still gets corrected. Large offsets (> MAX_DRIFT_DPS)
        are never learned: that is real rotation, not drift."""
        w = self._win
        if w["n"] == 0:
            w.update(n=1, lo=list(raw), hi=list(raw), sum=list(raw), t=dt)
            return
        for i in range(3):
            w["lo"][i] = min(w["lo"][i], raw[i])
            w["hi"][i] = max(w["hi"][i], raw[i])
            w["sum"][i] += raw[i]
        w["n"] += 1
        w["t"] += dt
        if any((w["hi"][i] - w["lo"][i]) * self.scale[i] > self.STILL_DPS * 2 for i in range(3)):
            w["n"] = 0          # moved: start a new window
            return
        if w["t"] >= self.AUTO_CAL_SECONDS:
            new = [s / w["n"] for s in w["sum"]]
            if all(abs(new[i] - self.bias[i]) * self.scale[i] < self.MAX_DRIFT_DPS for i in range(3)):
                weight = 0.8 if self._first_auto else 0.5
                self._first_auto = False
                self.bias = [(1 - weight) * b + weight * nb for b, nb in zip(self.bias, new)]
            w["n"] = 0

    # ---------------------------------------------------------- main step
    def _dt(self, ts):
        if self._last_ts is None:
            self._last_ts = ts
            return 0.004
        diff = (ts - self._last_ts) & self.wrap
        self._last_ts = ts
        dt = diff * self.tick
        return dt if 0.0005 < dt < 0.05 else 0.004

    def is_active(self, state, cfg):
        mode = cfg["activation"]
        btn = cfg["button"]
        pressed = (any(t.active for t in state.touches) if btn == "touch"
                   else bool(state.buttons.get(btn)))
        if mode == "always":
            return True
        if mode == "hold":
            return pressed
        if mode == "toggle":
            if pressed and not self._prev_button:
                self.toggled = not self.toggled
            self._prev_button = pressed
            return self.toggled
        return False

    def update(self, state, cfg):
        """Returns ("mouse", dx, dy) with whole pixels, ("stick", sx, sy) in -1..1, or None."""
        dt = self._dt(state.timestamp)
        raw = state.gyro
        rates = [(raw[i] - self.bias[i]) * self.scale[i] for i in range(3)]
        self._feed_calibration(raw, dt)
        self._auto_calibrate(raw, rates, dt)
        yaw, pitch = rates[1], rates[0]

        # tiered smoothing: blend toward an average for small rates only
        alpha = 1 - min(0.95, cfg["smoothing"] / 100 * 0.9)
        out = []
        for i, r in enumerate((yaw, pitch)):
            self._ema[i] += alpha * (r - self._ema[i])
            w = min(1.0, abs(r) / 25.0)
            v = w * r + (1 - w) * self._ema[i]
            out.append(0.0 if abs(v) < 0.4 else v)
        yaw, pitch = out
        self.rate = (yaw, pitch)

        self.active = cfg["enabled"] and not self.calibrating and self.is_active(state, cfg)
        if not self.active:
            self._acc = [0.0, 0.0]
            return None
        sx = -1 if cfg["invert_x"] else 1
        sy = -1 if cfg["invert_y"] else 1
        if cfg["output"] == "mouse":
            # turning left (positive yaw) moves the cursor left
            self._acc[0] += -yaw * cfg["sens_x"] * dt * sx
            self._acc[1] += -pitch * cfg["sens_y"] * dt * sy
            dx, dy = int(self._acc[0]), int(self._acc[1])
            self._acc[0] -= dx
            self._acc[1] -= dy
            return ("mouse", dx, dy)
        # stick: sensitivity 8 gives full deflection at roughly 30 deg/s
        vx = -yaw * cfg["sens_x"] * 0.004 * sx
        vy = pitch * cfg["sens_y"] * 0.004 * sy
        mag = math.hypot(vx, vy)
        if mag > 0:
            floor = cfg["stick_min"] / 100
            target = min(1.0, floor + (1 - floor) * mag)
            vx, vy = vx / mag * target, vy / mag * target
        return ("stick", vx, vy)


class TouchpadProcessor:
    """Touchpad as a laptop-style touchpad: move, tap to click, two-finger scroll."""

    WIDTH = 1920
    TAP_TIME = 0.18
    TAP_MOVE = 40

    def __init__(self):
        self._prev = {}              # touch id -> (x, y)
        self._acc = [0.0, 0.0, 0.0]  # dx, dy, scroll
        self._touch_start = None     # (time, x, y, max_fingers, moved)
        self._click_button = None

    def update(self, state, cfg, now):
        """Returns dict(dx, dy, wheel, press=[...], release=[...])."""
        ev = {"dx": 0, "dy": 0, "wheel": 0, "press": [], "release": []}
        active = [t for t in state.touches if t.active]
        n = len(active)
        sens = cfg["sensitivity"] * 0.55

        # physical click: two fingers = right button
        clicked = bool(state.buttons.get("touchpad"))
        if clicked and self._click_button is None:
            self._click_button = "MOUSE_RIGHT" if n >= 2 else "MOUSE_LEFT"
            ev["press"].append(self._click_button)
        elif not clicked and self._click_button is not None:
            ev["release"].append(self._click_button)
            self._click_button = None

        if n == 1:
            t = active[0]
            if t.id in self._prev and not clicked:
                px, py = self._prev[t.id]
                self._acc[0] += (t.x - px) * sens
                self._acc[1] += (t.y - py) * sens
        elif n >= 2 and cfg["scroll"]:
            ys = [t.y - self._prev[t.id][1] for t in active if t.id in self._prev]
            if ys:
                self._acc[2] += -(sum(ys) / len(ys)) * 2.0

        # tap detection
        if n and self._touch_start is None:
            t = active[0]
            self._touch_start = [now, t.x, t.y, n, 0.0]
        elif n and self._touch_start:
            st = self._touch_start
            st[3] = max(st[3], n)
            t = active[0]
            st[4] = max(st[4], math.hypot(t.x - st[1], t.y - st[2]))
        elif not n and self._touch_start:
            start, _x, _y, fingers, moved = self._touch_start
            self._touch_start = None
            if (cfg["tap_click"] and now - start < self.TAP_TIME and moved < self.TAP_MOVE
                    and self._click_button is None and not clicked):
                btn = "MOUSE_RIGHT" if fingers >= 2 else "MOUSE_LEFT"
                ev["press"].append(btn)
                ev["release"].append(btn)

        self._prev = {t.id: (t.x, t.y) for t in active}
        for i, k in ((0, "dx"), (1, "dy"), (2, "wheel")):
            whole = int(self._acc[i])
            self._acc[i] -= whole
            ev[k] = whole
        return ev
