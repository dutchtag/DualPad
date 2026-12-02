"""Drawn controllers (DualSense, DualShock 4, Xbox) that show live input and can be clicked.

Every element is keyed by the shared button names (cross, l1, dpad_up, …), so the same
drawing works as 'your controller' (input) and as 'what games see' (output).
"""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from ..core.device_base import BUTTONS, InputState
from ..core.vpad import norm_axis
from . import theme
from .theme import qcolor
from ..core.i18n import N_, t


def _lerp(a, b, t):
    return a + (b - a) * t


def _mix(c1, c2, t):
    return QColor.fromRgbF(_lerp(c1.redF(), c2.redF(), t), _lerp(c1.greenF(), c2.greenF(), t),
                           _lerp(c1.blueF(), c2.blueF(), t), _lerp(c1.alphaF(), c2.alphaF(), t))


def _mirror(points):
    return [(440 - x, y) for x, y in points]


def _body(top_y, shoulder, grip, inner, bottom_y):
    """Symmetric controller body. Arguments are right-half control points."""
    p = QPainterPath()
    p.moveTo(220, top_y)
    p.lineTo(shoulder[0][0], top_y)
    p.cubicTo(*[QPointF(*pt) for pt in shoulder[1:]])
    p.cubicTo(*[QPointF(*pt) for pt in grip[0]])
    p.cubicTo(*[QPointF(*pt) for pt in grip[1]])
    p.cubicTo(*[QPointF(*pt) for pt in inner])
    p.lineTo(440 - inner[-1][0], bottom_y)
    # left half: mirror the right half, walking back up
    seq = [inner, grip[1], grip[0], shoulder[1:]]
    starts = [grip[1][-1], grip[0][-1], shoulder[-1], (shoulder[0][0], top_y)]
    for seg, start in zip(seq, starts):
        c1, c2, _end = seg
        p.cubicTo(QPointF(*_mirror([c2])[0]), QPointF(*_mirror([c1])[0]), QPointF(*_mirror([start])[0]))
    p.closeSubpath()
    return p


PS_BODY = dict(top_y=60, shoulder=[(318, 0), (358, 60), (388, 70), (400, 102)],
               grip=[[(414, 142), (430, 212), (421, 245)], [(412, 276), (370, 280), (352, 256)]],
               inner=[(336, 234), (322, 214), (296, 212)], bottom_y=212)
XBOX_BODY = dict(top_y=64, shoulder=[(300, 0), (350, 60), (384, 74), (398, 104)],
                 grip=[[(416, 148), (434, 214), (420, 246)], [(408, 276), (366, 278), (348, 252)]],
                 inner=[(330, 226), (318, 212), (290, 210)], bottom_y=210)


def _el(key, kind, rect=None, center=None, r=0, **extra):
    return dict(key=key, kind=kind, rect=rect, center=center, r=r, **extra)


def _face(cx, cy, off, r):
    return [_el("triangle", "face", center=(cx, cy - off), r=r), _el("cross", "face", center=(cx, cy + off), r=r),
            _el("square", "face", center=(cx - off, cy), r=r), _el("circle", "face", center=(cx + off, cy), r=r)]


def _dpad(cx, cy, w=18, l=20, gap=-2):
    return [_el("dpad_up", "dpad", rect=QRectF(cx - w / 2, cy - l - w / 2 - gap, w, l)),
            _el("dpad_down", "dpad", rect=QRectF(cx - w / 2, cy + w / 2 + gap, w, l)),
            _el("dpad_left", "dpad", rect=QRectF(cx - l - w / 2 - gap, cy - w / 2, l, w)),
            _el("dpad_right", "dpad", rect=QRectF(cx + w / 2 + gap, cy - w / 2, l, w))]


MODELS = {
    "dualsense": dict(
        body=PS_BODY, symbols="ps", lightbar="sides",
        elements=[
            _el("l2", "trigger", rect=QRectF(78, 12, 58, 40), text="L2"),
            _el("r2", "trigger", rect=QRectF(304, 12, 58, 40), text="R2"),
            _el("l1", "bumper", rect=QRectF(70, 48, 74, 14)),
            _el("r1", "bumper", rect=QRectF(296, 48, 74, 14)),
            _el("touchpad", "touchpad", rect=QRectF(150, 66, 140, 74)),
            _el("create", "pill", rect=QRectF(131, 70, 6, 16)),
            _el("options", "pill", rect=QRectF(303, 70, 6, 16)),
            *_dpad(108, 128),
            *_face(332, 128, 25, 11.5),
            _el("l3", "stick", center=(168, 180), r=25, axes=(0, 1)),
            _el("r3", "stick", center=(272, 180), r=25, axes=(2, 3)),
            _el("ps", "home", center=(220, 176), r=8),
            _el("mute", "pill", rect=QRectF(211, 190, 18, 5)),
        ]),
    "ds4": dict(
        body=PS_BODY, symbols="ps", lightbar="top",
        elements=[
            _el("l2", "trigger", rect=QRectF(78, 12, 58, 40), text="L2"),
            _el("r2", "trigger", rect=QRectF(304, 12, 58, 40), text="R2"),
            _el("l1", "bumper", rect=QRectF(70, 48, 74, 14)),
            _el("r1", "bumper", rect=QRectF(296, 48, 74, 14)),
            _el("touchpad", "touchpad", rect=QRectF(158, 70, 124, 64)),
            _el("create", "pill", rect=QRectF(138, 70, 6, 14)),
            _el("options", "pill", rect=QRectF(296, 70, 6, 14)),
            *_dpad(108, 128),
            *_face(332, 128, 25, 11.5),
            _el("l3", "stick", center=(168, 180), r=25, axes=(0, 1)),
            _el("r3", "stick", center=(272, 180), r=25, axes=(2, 3)),
            _el("ps", "home", center=(220, 172), r=8),
        ]),
    "xbox": dict(
        body=XBOX_BODY, symbols="xbox", lightbar=None,
        elements=[
            _el("l2", "trigger", rect=QRectF(78, 14, 58, 40), text="LT"),
            _el("r2", "trigger", rect=QRectF(304, 14, 58, 40), text="RT"),
            _el("l1", "bumper", rect=QRectF(70, 52, 74, 14), text="LB"),
            _el("r1", "bumper", rect=QRectF(296, 52, 74, 14), text="RB"),
            _el("l3", "stick", center=(124, 122), r=25, axes=(0, 1)),
            *_dpad(172, 182, 16, 18),
            *_face(318, 122, 23, 11),
            _el("r3", "stick", center=(268, 182), r=25, axes=(2, 3)),
            _el("create", "pill", rect=QRectF(190, 116, 16, 9)),
            _el("options", "pill", rect=QRectF(234, 116, 16, 9)),
            _el("ps", "home", center=(220, 88), r=12),
        ]),
}

XBOX_FACE = {"cross": ("A", "#5fd38d"), "circle": ("B", "#ef6b6b"), "square": ("X", "#6b9bff"),
             "triangle": ("Y", "#f2c14e")}


def _shape(el):
    path = QPainterPath()
    if el["rect"] is not None:
        rad = min(el["rect"].width(), el["rect"].height()) / 2 if el["kind"] in ("pill", "bumper") else \
            (10 if el["kind"] in ("trigger", "touchpad") else 4)
        path.addRoundedRect(el["rect"], rad, rad)
    else:
        path.addEllipse(QPointF(*el["center"]), el["r"], el["r"])
    return path


class PadDrawing(QWidget):
    """Live, clickable controller drawing.

    interactive=True: hover shows a tooltip (via `tooltip_fn(key)`), click emits `clicked(key)`.
    `selected` gets an accent ring; `marked` keys get a small dot (e.g. remapped buttons);
    `live_keys` (output drawings) highlight what games receive right now."""

    W, H = 440, 290
    clicked = Signal(str)

    def __init__(self, model="dualsense", interactive=False):
        super().__init__()
        self.setMinimumSize(300, 200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.interactive = interactive
        self.setMouseTracking(interactive)
        self.tooltip_fn = None
        self.state = InputState()
        self.connected = False
        self.live_keys = None
        self.led = (60, 120, 255)
        self.glow = {b: 0.0 for b in BUTTONS}
        self.sticks = [0.0, 0.0, 0.0, 0.0]
        self.trig = [0.0, 0.0]
        self.touch = [None, None]
        self.hover = None
        self.selected = None
        self.marked = set()
        self.dim_message = t("Geen controller verbonden")
        self.set_model(model)

    def set_model(self, model):
        self.model = model if model in MODELS else "dualsense"
        m = MODELS[self.model]
        self._body = _body(**m["body"])
        self._elements = m["elements"]
        self._shapes = {el["key"]: _shape(el) for el in self._elements}
        self.update()

    # ------------------------------------------------------------------ data
    def set_data(self, state, connected, led=None):
        self.state = state or InputState()
        self.connected = connected
        if led is not None:
            self.led = led

    def advance(self):
        """Ease animated values toward the current state; repaint only when something moved."""
        s = self.state
        dirty = False
        for b in BUTTONS:
            if self.live_keys is not None:
                target = 1.0 if b in self.live_keys else 0.0
            else:
                target = 1.0 if (self.connected and s.buttons.get(b)) else 0.0
            v = self.glow[b]
            nv = target if abs(target - v) < 0.02 else _lerp(v, target, 0.55 if target > v else 0.22)
            if nv != v:
                self.glow[b] = nv
                dirty = True
        live = self.connected and self.live_keys is None
        raw = [norm_axis(s.lx), norm_axis(s.ly), norm_axis(s.rx), norm_axis(s.ry)] if live else [0] * 4
        trig = [s.l2 / 255, s.r2 / 255] if live else [0, 0]
        for arr, new in ((self.sticks, raw), (self.trig, trig)):
            for i, val in enumerate(new):
                nv = _lerp(arr[i], val, 0.6)
                if abs(nv - arr[i]) > 0.001:
                    arr[i] = nv
                    dirty = True
        touch = [(t.x, t.y) if (live and t.active) else None for t in s.touches]
        if touch != self.touch:
            self.touch = touch
            dirty = True
        if dirty:
            self.update()
        return dirty

    # ------------------------------------------------------------------ geometry helpers
    def _transform(self):
        scale = min(self.width() / self.W, self.height() / self.H)
        ox = (self.width() - self.W * scale) / 2
        oy = (self.height() - self.H * scale) / 2
        return scale, ox, oy

    def key_at(self, pos):
        scale, ox, oy = self._transform()
        p = QPointF((pos.x() - ox) / scale, (pos.y() - oy) / scale)
        for el in reversed(self._elements):            # topmost first
            r = self._shapes[el["key"]].boundingRect().adjusted(-4, -4, 4, 4)
            if r.contains(p):
                return el["key"]
        return None

    # ------------------------------------------------------------------ mouse
    def mouseMoveEvent(self, e):
        if not self.interactive:
            return
        key = self.key_at(e.position())
        if key != self.hover:
            self.hover = key
            self.setCursor(Qt.PointingHandCursor if key else Qt.ArrowCursor)
            self.update()
            if key and self.tooltip_fn:
                QToolTip.showText(e.globalPosition().toPoint(), self.tooltip_fn(key), self)
            else:
                QToolTip.hideText()

    def leaveEvent(self, e):
        if self.hover:
            self.hover = None
            self.update()

    def mousePressEvent(self, e):
        if self.interactive and e.button() == Qt.LeftButton:
            key = self.key_at(e.position())
            if key:
                self.clicked.emit(key)

    # ------------------------------------------------------------------ paint
    def _fill(self, key, base):
        return _mix(base, qcolor(theme.ACCENT), self.glow.get(key, 0.0))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        scale, ox, oy = self._transform()
        p.translate(ox, oy)
        p.scale(scale, scale)
        lively = self.connected or self.live_keys is not None
        if not lively:
            p.setOpacity(0.45)
        btn = qcolor("#2a303a")
        line = qcolor("#3a4250")
        m = MODELS[self.model]
        els = {el["key"]: el for el in self._elements}

        # triggers and bumpers sit behind the body
        for key in ("l2", "r2"):
            el = els[key]
            r = el["rect"]
            path = self._shapes[key]
            p.setPen(QPen(line, 1.2))
            p.setBrush(qcolor("#1f242c"))
            p.drawPath(path)
            fill = max(self.trig[0 if key == "l2" else 1], self.glow[key] if self.live_keys is not None else 0)
            if fill > 0.01:
                p.save()
                p.setClipPath(path)
                p.setPen(Qt.NoPen)
                p.setBrush(qcolor(theme.ACCENT, 0.35 + 0.65 * fill))
                p.drawRect(QRectF(r.left(), r.bottom() - r.height() * fill, r.width(), r.height() * fill))
                p.restore()
            p.setPen(qcolor(theme.TEXT_2 if fill < 0.5 else "white"))
            p.setFont(theme.font(7.5, 600))
            p.drawText(QRectF(r.left(), r.top() + 4, r.width(), 14), Qt.AlignCenter, el["text"])
        for key in ("l1", "r1"):
            el = els[key]
            p.setPen(QPen(line, 1.2))
            p.setBrush(self._fill(key, qcolor("#252a33")))
            p.drawPath(self._shapes[key])
            if el.get("text"):
                p.setPen(qcolor(theme.TEXT_3))
                p.setFont(theme.font(6.5, 600))
                p.drawText(el["rect"], Qt.AlignCenter, el["text"])

        grad = QLinearGradient(0, 60, 0, 280)
        grad.setColorAt(0, qcolor("#272d37"))
        grad.setColorAt(1, qcolor("#1b1f26"))
        p.setPen(QPen(qcolor("#363d49"), 1.5))
        p.setBrush(grad)
        p.drawPath(self._body)

        led = QColor(*self.led) if self.connected else qcolor("#3a414d")
        if m["lightbar"] == "sides":
            for x in (145, 295):
                self._light(p, led, QPointF(x, 76), QPointF(x, 130))
        elif m["lightbar"] == "top":
            self._light(p, led, QPointF(172, 64), QPointF(268, 64))

        for el in self._elements:
            key, kind = el["key"], el["kind"]
            if kind == "touchpad":
                tp = el["rect"]
                p.setPen(QPen(_mix(qcolor("#3a414d"), qcolor(theme.ACCENT), self.glow[key]), 1.4))
                p.setBrush(qcolor("#20252d"))
                p.drawPath(self._shapes[key])
                for t in self.touch:
                    if t:
                        c = QPointF(tp.left() + 6 + (tp.width() - 12) * min(1, t[0] / 1919),
                                    tp.top() + 6 + (tp.height() - 12) * min(1, t[1] / 1079))
                        g = QRadialGradient(c, 14)
                        g.setColorAt(0, qcolor(theme.ACCENT, 0.55))
                        g.setColorAt(1, qcolor(theme.ACCENT, 0.0))
                        p.setPen(Qt.NoPen)
                        p.setBrush(g)
                        p.drawEllipse(c, 14, 14)
                        p.setBrush(qcolor("white"))
                        p.drawEllipse(c, 4, 4)
            elif kind in ("pill", "dpad"):
                p.setPen(QPen(line, 1) if kind == "dpad" else Qt.NoPen)
                p.setBrush(self._fill(key, btn))
                p.drawPath(self._shapes[key])
            elif kind == "face":
                self._face(p, el, btn, line, m["symbols"])
            elif kind == "stick":
                self._stick(p, el)
            elif kind == "home":
                c = QPointF(*el["center"])
                p.setPen(QPen(line, 1))
                p.setBrush(self._fill(key, btn))
                p.drawEllipse(c, el["r"], el["r"])
                if self.model == "xbox":
                    p.setPen(QPen(_mix(qcolor(theme.TEXT_2), qcolor("white"), self.glow[key]), 1.4))
                    p.setBrush(Qt.NoBrush)
                    p.drawEllipse(c, el["r"] - 4, el["r"] - 4)

        # interaction overlays
        p.setOpacity(1)
        for key in self.marked:
            if key in self._shapes:
                r = self._shapes[key].boundingRect()
                p.setPen(QPen(qcolor(theme.SURFACE), 1.5))
                p.setBrush(qcolor(theme.WARN))
                p.drawEllipse(QPointF(r.right() - 1, r.top() + 1), 4, 4)
        for key, col, width in ((self.hover, qcolor("white", 0.55), 1.6), (self.selected, qcolor(theme.ACCENT), 2.6)):
            if key and key in self._shapes:
                path = self._shapes[key]
                if self._el_kind(key) == "stick":
                    path = QPainterPath()
                    c = self._el(key)["center"]
                    path.addEllipse(QPointF(*c), 28, 28)
                p.setPen(QPen(col, width))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)

        if not lively and self.dim_message:
            p.setPen(qcolor(theme.TEXT_2))
            p.setFont(theme.font(10.5, 600))
            p.drawText(QRectF(0, 222, self.W, 68), Qt.AlignCenter, self.dim_message)

    def _el(self, key):
        return next(el for el in self._elements if el["key"] == key)

    def _el_kind(self, key):
        return self._el(key)["kind"]

    @staticmethod
    def _light(p, led, a, b):
        glow = QColor(led)
        glow.setAlphaF(0.25)
        p.setPen(QPen(glow, 7, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(a, b)
        p.setPen(QPen(led, 2.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(a, b)

    def _face(self, p, el, btn, line, symbols):
        name = el["key"]
        c = QPointF(*el["center"])
        r = el["r"]
        p.setPen(QPen(line, 1))
        p.setBrush(self._fill(name, btn))
        p.drawEllipse(c, r, r)
        glow = self.glow[name]
        if symbols == "xbox":
            letter, color = XBOX_FACE[name]
            p.setPen(_mix(qcolor(color), qcolor("white"), glow))
            p.setFont(theme.font(9, 700))
            p.drawText(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), Qt.AlignCenter, letter)
            return
        sym = _mix(qcolor(theme.TEXT_2), qcolor("white"), glow)
        p.setPen(QPen(sym, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if name == "cross":
            p.drawLine(c + QPointF(-4.5, -4.5), c + QPointF(4.5, 4.5))
            p.drawLine(c + QPointF(-4.5, 4.5), c + QPointF(4.5, -4.5))
        elif name == "circle":
            p.drawEllipse(c, 5, 5)
        elif name == "square":
            p.drawRect(QRectF(c.x() - 4.5, c.y() - 4.5, 9, 9))
        else:
            tri = QPainterPath()
            tri.moveTo(c + QPointF(0, -5.5))
            tri.lineTo(c + QPointF(5.2, 3.8))
            tri.lineTo(c + QPointF(-5.2, 3.8))
            tri.closeSubpath()
            p.drawPath(tri)

    def _stick(self, p, el):
        name = el["key"]
        cx, cy = el["center"]
        ax, ay = el["axes"]
        p.setPen(QPen(qcolor("#323946"), 1.2))
        p.setBrush(qcolor("#161a20"))
        p.drawEllipse(QPointF(cx, cy), el["r"], el["r"])
        knob = QPointF(cx + self.sticks[ax] * 10, cy + self.sticks[ay] * 10)
        g = QRadialGradient(knob + QPointF(-4, -5), 20)
        g.setColorAt(0, qcolor("#3a414d"))
        g.setColorAt(1, qcolor("#262b34"))
        p.setPen(QPen(_mix(qcolor("#444c5a"), qcolor(theme.ACCENT), self.glow[name]), 1.6 + self.glow[name]))
        p.setBrush(g)
        p.drawEllipse(knob, 17, 17)
        p.setPen(QPen(qcolor("#4a5261"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(knob, 11, 11)
