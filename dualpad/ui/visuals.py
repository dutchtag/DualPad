"""Custom-painted live visuals: the controller, stick/trigger/gyro previews."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QSizePolicy, QWidget


from ..core.vpad import norm_axis
from . import theme
from .theme import qcolor
from ..core.i18n import N_, t


def _lerp(a, b, t):
    return a + (b - a) * t


def _mix(c1, c2, t):
    return QColor.fromRgbF(_lerp(c1.redF(), c2.redF(), t), _lerp(c1.greenF(), c2.greenF(), t),
                           _lerp(c1.blueF(), c2.blueF(), t), _lerp(c1.alphaF(), c2.alphaF(), t))


class StickPreview(QWidget):
    """Raw position (hollow) and output after deadzone/curve (filled), with deadzone rings."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(150, 150)
        self.raw = (0.0, 0.0)
        self.out = (0.0, 0.0)
        self.deadzone = 0.0
        self.outer = 0.0

    def set_values(self, raw, out, deadzone, outer):
        if (raw, out, deadzone, outer) != (self.raw, self.out, self.deadzone, self.outer):
            self.raw, self.out, self.deadzone, self.outer = raw, out, deadzone, outer
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        R = self.width() / 2 - 6
        p.setPen(QPen(qcolor(theme.BORDER_STRONG), 1))
        p.setBrush(qcolor(theme.SURFACE_2))
        p.drawEllipse(c, R, R)
        p.setPen(QPen(qcolor(theme.BORDER), 1, Qt.DashLine))
        p.drawLine(QPointF(c.x() - R, c.y()), QPointF(c.x() + R, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - R), QPointF(c.x(), c.y() + R))
        if self.outer > 0:
            p.setPen(QPen(qcolor(theme.WARN, 0.5), 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            r = R * (1 - self.outer)
            p.drawEllipse(c, r, r)
        if self.deadzone > 0:
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(theme.BAD, 0.16))
            p.drawEllipse(c, R * self.deadzone, R * self.deadzone)
        # raw
        p.setPen(QPen(qcolor(theme.TEXT_3), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(c.x() + self.raw[0] * R, c.y() + self.raw[1] * R), 6, 6)
        # output (y up positive -> screen down)
        o = QPointF(c.x() + self.out[0] * R, c.y() - self.out[1] * R)
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor(theme.ACCENT, 0.25))
        p.drawEllipse(o, 10, 10)
        p.setBrush(qcolor(theme.ACCENT))
        p.drawEllipse(o, 5, 5)


class TriggerPreview(QWidget):
    """Shows the resistance profile over the 10 trigger zones plus the live trigger position."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(96)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.spec = {"mode": "off"}
        self.position = 0.0

    def set_spec(self, spec):
        self.spec = dict(spec)
        self.update()

    def set_position(self, v):
        v = max(0.0, min(1.0, v))
        if abs(v - self.position) > 0.003:
            self.position = v
            self.update()

    def _profile(self):
        s, mode = self.spec, self.spec.get("mode", "off")
        zones = [0.0] * 10
        kind = ["solid"] * 10
        if mode == "feedback":
            for i in range(int(s.get("position", 0)), 10):
                zones[i] = s.get("strength", 5) / 8
        elif mode == "weapon":
            a, b = int(s.get("start", 4)), int(s.get("end", 7))
            for i in range(a, min(b + 1, 10)):
                zones[i] = (s.get("strength", 6) / 8) * (0.45 + 0.55 * (i - a) / max(1, b - a))
        elif mode == "vibration":
            for i in range(int(s.get("position", 0)), 10):
                zones[i] = s.get("amplitude", 5) / 8
                kind[i] = "wave"
        return zones, kind

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -18)
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor(theme.SURFACE_2))
        p.drawRoundedRect(r, 8, 8)
        zones, kind = self._profile()
        gap = 4
        w = (r.width() - gap * 11) / 10
        for i, z in enumerate(zones):
            x = r.left() + gap + i * (w + gap)
            full = QRectF(x, r.top() + 8, w, r.height() - 16)
            p.setBrush(qcolor(theme.SURFACE_3))
            p.drawRoundedRect(full, 4, 4)
            if z > 0:
                h = full.height() * z
                col = qcolor(theme.WARN if kind[i] == "wave" else theme.ACCENT, 0.45 + 0.55 * z)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(x, full.bottom() - h, w, h), 4, 4)
                if kind[i] == "wave":
                    p.setPen(QPen(qcolor("white", 0.6), 1.2))
                    path = QPainterPath()
                    y0 = full.bottom() - h / 2
                    path.moveTo(x + 2, y0)
                    for k in range(1, 7):
                        path.lineTo(x + 2 + (w - 4) * k / 6, y0 + (-3 if k % 2 else 3))
                    p.drawPath(path)
                    p.setPen(Qt.NoPen)
        if self.spec.get("mode") == "weapon":
            b = int(self.spec.get("end", 7))
            if b < 10:
                x = r.left() + gap + b * (w + gap) + w + gap / 2
                p.setPen(QPen(qcolor(theme.TEXT_2), 1, Qt.DashLine))
                p.drawLine(QPointF(x, r.top() + 4), QPointF(x, r.bottom() - 4))
                p.setPen(Qt.NoPen)
        # live position
        x = r.left() + gap + (r.width() - gap * 2) * self.position
        p.setPen(QPen(qcolor("white"), 2))
        p.drawLine(QPointF(x, r.top() + 2), QPointF(x, r.bottom() - 2))
        p.setPen(qcolor(theme.TEXT_3))
        p.setFont(theme.font(8))
        p.drawText(QRectF(r.left(), r.bottom() + 2, 80, 16), Qt.AlignLeft | Qt.AlignVCenter, t("Los"))
        p.drawText(QRectF(r.right() - 120, r.bottom() + 2, 120, 16), Qt.AlignRight | Qt.AlignVCenter,
                   t("Volledig ingedrukt"))


class GyroPreview(QWidget):
    """A cursor that follows gyro output so you can check direction and sensitivity."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(170)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.pos = [0.0, 0.0]
        self.active = False
        self.trail = []
        self.idle_text = t("Niet actief")

    def feed(self, yaw, pitch, active, cfg, dt):
        """Integrate rates like the mouse output would, then pull gently back to the centre."""
        sx = -1 if cfg["invert_x"] else 1
        sy = -1 if cfg["invert_y"] else 1
        if active:
            self.pos[0] += -yaw * cfg["sens_x"] * dt * sx * 0.6
            self.pos[1] += -pitch * cfg["sens_y"] * dt * sy * 0.6
        self.pos = [v * 0.97 for v in self.pos]
        w, h = self.width() / 2 - 10, self.height() / 2 - 10
        self.pos[0] = max(-w, min(w, self.pos[0]))
        self.pos[1] = max(-h, min(h, self.pos[1]))
        self.trail.append(tuple(self.pos))
        self.trail = self.trail[-24:]
        self.active = active
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(qcolor(theme.BORDER), 1))
        p.setBrush(qcolor(theme.SURFACE_2))
        p.drawRoundedRect(r, 10, 10)
        c = r.center()
        p.setPen(QPen(qcolor(theme.BORDER_STRONG), 1, Qt.DashLine))
        p.drawLine(QPointF(r.left() + 10, c.y()), QPointF(r.right() - 10, c.y()))
        p.drawLine(QPointF(c.x(), r.top() + 10), QPointF(c.x(), r.bottom() - 10))
        col = qcolor(theme.ACCENT if self.active else theme.TEXT_3)
        n = len(self.trail)
        for i, (x, y) in enumerate(self.trail):
            a = (i + 1) / max(1, n) * 0.35
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col.red(), col.green(), col.blue(), int(a * 255)))
            p.drawEllipse(QPointF(c.x() + x, c.y() + y), 3, 3)
        pt = QPointF(c.x() + self.pos[0], c.y() + self.pos[1])
        p.setPen(QPen(col, 2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(pt, 9, 9)
        p.drawLine(pt + QPointF(-14, 0), pt + QPointF(-5, 0))
        p.drawLine(pt + QPointF(5, 0), pt + QPointF(14, 0))
        p.drawLine(pt + QPointF(0, -14), pt + QPointF(0, -5))
        p.drawLine(pt + QPointF(0, 5), pt + QPointF(0, 14))
        p.setPen(qcolor(theme.TEXT_3))
        p.setFont(theme.font(8.5))
        p.drawText(r.adjusted(12, 8, -12, -8), Qt.AlignTop | Qt.AlignLeft,
                   t("Actief") if self.active else self.idle_text)


class BatteryGlyph(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(34, 18)
        self.level = 0
        self.charging = False

    def set(self, level, charging):
        if (level, charging) != (self.level, self.charging):
            self.level, self.charging = level, charging
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        body = QRectF(1, 2, 28, 14)
        p.setPen(QPen(qcolor(theme.TEXT_2), 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(body, 4, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor(theme.TEXT_2))
        p.drawRoundedRect(QRectF(30, 6.5, 3, 5), 1.2, 1.2)
        lv = max(0, min(100, self.level)) / 100
        col = theme.GOOD if lv > 0.5 else theme.WARN if lv > 0.2 else theme.BAD
        p.setBrush(qcolor(col))
        p.drawRoundedRect(QRectF(3.5, 4.5, max(2.0, 23 * lv), 9), 2.2, 2.2)
        if self.charging:
            bolt = QPainterPath()
            bolt.moveTo(16.5, 3.5)
            bolt.lineTo(11.5, 10)
            bolt.lineTo(15, 10)
            bolt.lineTo(13.5, 14.5)
            bolt.lineTo(18.5, 8)
            bolt.lineTo(15, 8)
            bolt.closeSubpath()
            p.setPen(QPen(qcolor(theme.SURFACE), 1))
            p.setBrush(qcolor("white"))
            p.drawPath(bolt)
