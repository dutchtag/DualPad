"""Reusable widgets with a consistent look. All value controls share the same interface:
`value()`, `setValue(v)` and a `changed` signal, so pages can bind them to profile keys."""

from PySide6.QtCore import (Property, QEasingCurve, QPoint, QPropertyAnimation, QRectF, QSize, Qt,
                            QTimer, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QComboBox, QFrame, QGraphicsOpacityEffect,
                               QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget)

from ..core.i18n import t
from . import theme
from .theme import qcolor


def icon_css(size, color, extra=""):
    # the app stylesheet sets a font for every widget, so the icon font must be set in CSS too
    return (f"font-family: '{theme.ICON_FONT}'; font-size: {size}pt; color: {color};"
            f" background: transparent; {extra}")


def icon_label(glyph, size=12, color=theme.TEXT_2):
    lbl = QLabel(glyph)
    lbl.setStyleSheet(icon_css(size, color))
    lbl.setAlignment(Qt.AlignCenter)
    lbl.setMinimumWidth(int(size * 2.2))
    return lbl


def label(text, obj=None, wrap=False):
    lbl = QLabel(text)
    if obj:
        lbl.setObjectName(obj)
    lbl.setWordWrap(wrap)
    return lbl


def divider():
    f = QFrame()
    f.setObjectName("divider")
    return f


def button(text, glyph=None, kind=None, tooltip=None):
    b = QPushButton(text)
    if glyph:
        b.setIcon(glyph_icon(glyph, qcolor("white" if kind == "primary" else theme.TEXT_2)))
        b.setIconSize(QSize(14, 14))
    if kind:
        b.setObjectName(kind)
    if tooltip:
        b.setToolTip(tooltip)
    b.setCursor(Qt.PointingHandCursor)
    return b


_icon_cache = {}


def glyph_icon(glyph, color, size=32):
    from PySide6.QtGui import QIcon, QPixmap
    key = (glyph, color.name(), size)
    if key not in _icon_cache:
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.TextAntialiasing)
        f = theme.icon_font(1)
        f.setPixelSize(int(size * 0.8))
        p.setFont(f)
        p.setPen(color)
        p.drawText(pm.rect(), Qt.AlignCenter, glyph)
        p.end()
        _icon_cache[key] = QIcon(pm)
    return _icon_cache[key]


# ---------------------------------------------------------------------------- layout blocks

class Card(QFrame):
    """Rounded surface. Optional header with icon, title, subtitle and a trailing widget."""

    def __init__(self, title=None, subtitle=None, glyph=None, trailing=None, padding=18, spacing=12):
        super().__init__()
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(spacing)
        if title:
            head = QHBoxLayout()
            head.setSpacing(12)
            if glyph:
                badge = icon_label(glyph, 12, theme.ACCENT)
                badge.setFixedSize(34, 34)
                badge.setStyleSheet(icon_css(12, theme.ACCENT,
                                             "background: rgba(91,140,255,0.12); border-radius: 9px;"))
                head.addWidget(badge, 0, Qt.AlignVCenter)
            col = QVBoxLayout()
            col.setSpacing(1)
            col.addWidget(label(title, "cardTitle"))
            if subtitle:
                col.addWidget(label(subtitle, "cardSubtitle", wrap=True))
            head.addLayout(col, 1)
            if trailing is not None:
                head.addWidget(trailing, 0, Qt.AlignVCenter)
            self.body.addLayout(head)

    def add(self, w, stretch=0):
        if isinstance(w, QWidget):
            self.body.addWidget(w, stretch)
        else:
            self.body.addLayout(w, stretch)
        return w


class SettingRow(QWidget):
    """Title + description on the left, a control on the right."""

    def __init__(self, title, desc=None, control=None, glyph=None):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(14)
        if glyph:
            ic = icon_label(glyph, 12, theme.TEXT_2)
            ic.setFixedSize(30, 30)
            lay.addWidget(ic, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.title = label(title, "rowTitle")
        col.addWidget(self.title)
        if desc:
            self.desc = label(desc, "rowDesc", wrap=True)
            col.addWidget(self.desc)
        lay.addLayout(col, 1)
        if control is not None:
            lay.addWidget(control, 0, Qt.AlignVCenter | Qt.AlignRight)
        self.control = control


# ---------------------------------------------------------------------------- toggle

class Toggle(QAbstractButton):
    changed = Signal(object)

    def __init__(self, checked=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(42, 24)
        self._pos = 1.0 if checked else 0.0
        # NB: must not be called "pos": that is QWidget's own position property, and animating
        # it would move the whole switch to the left edge of its row
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._on_toggled)

    def _on_toggled(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()
        if not self.signalsBlocked():
            self.changed.emit(on)

    def _get_knob(self):
        return self._pos

    def _set_knob(self, v):
        self._pos = v
        self.update()

    knob = Property(float, _get_knob, _set_knob)

    def value(self):
        return self.isChecked()

    def setValue(self, v):
        self.blockSignals(True)
        self.setChecked(bool(v))
        self.blockSignals(False)
        self._anim.stop()
        self._pos = 1.0 if v else 0.0
        self.update()

    def sizeHint(self):
        return QSize(42, 24)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        off, on = qcolor(theme.SURFACE_3), qcolor(theme.ACCENT)
        if not self.isEnabled():
            on = qcolor(theme.BORDER_STRONG)
        t = self._pos
        track = QColor.fromRgbF(off.redF() + (on.redF() - off.redF()) * t,
                                off.greenF() + (on.greenF() - off.greenF()) * t,
                                off.blueF() + (on.blueF() - off.blueF()) * t)
        p.setPen(QPen(qcolor(theme.BORDER_STRONG) if t < 0.5 else track, 1))
        p.setBrush(track)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 6
        x = r.left() + 3 + (r.width() - d - 6) * t
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("white") if t > 0.5 or self.underMouse() else qcolor(theme.TEXT_2))
        p.drawEllipse(QRectF(x, r.top() + 3, d, d))

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)


# ---------------------------------------------------------------------------- segmented

class Segmented(QWidget):
    changed = Signal(object)

    def __init__(self, options, compact=False):
        """options: list of (key, text)."""
        super().__init__()
        self.setObjectName("segmented")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = {}
        for key, text in options:
            text = t(text)
            b = QPushButton(text)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setProperty("key", key)
            pad = "5px 10px" if compact else "6px 14px"
            b.setStyleSheet(
                f"QPushButton {{ background: transparent; border: none; border-radius: 6px; padding: {pad};"
                f" color: {theme.TEXT_2}; }}"
                f"QPushButton:hover {{ color: {theme.TEXT}; background: rgba(255,255,255,0.04); }}"
                f"QPushButton:checked {{ background: {theme.SURFACE_3}; color: {theme.TEXT}; font-weight: 600; }}")
            # reserve room for the bold 'selected' text so it never gets clipped
            bold = QFontMetrics(theme.font(10, QFont.DemiBold))
            b.setMinimumWidth(bold.horizontalAdvance(text) + (24 if compact else 32))
            self.group.addButton(b)
            lay.addWidget(b)
            self.buttons[key] = b
        self.setStyleSheet(f"#segmented {{ background: {theme.SURFACE_2}; border: 1px solid {theme.BORDER};"
                           " border-radius: 9px; }")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.group.buttonClicked.connect(lambda b: self.changed.emit(b.property("key")))

    def value(self):
        b = self.group.checkedButton()
        return b.property("key") if b else None

    def setValue(self, key):
        b = self.buttons.get(key)
        if b:
            b.setChecked(True)


# ---------------------------------------------------------------------------- slider

class SliderRow(QWidget):
    """Label + slider + live value. Works on floats via `scale` (value = int / scale)."""

    changed = Signal(object)

    def __init__(self, title, lo, hi, fmt="{:.0f}", scale=1, desc=None, step=1):
        super().__init__()
        self.scale = scale
        self.fmt = fmt
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(label(title, "rowTitle"))
        if desc:
            col.addWidget(label(desc, "rowDesc", wrap=True))
        top.addLayout(col, 1)
        self.val = label("", "valueLabel")
        self.val.setMinimumWidth(56)
        self.val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        top.addWidget(self.val, 0, Qt.AlignTop)
        lay.addLayout(top)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(int(lo * scale), int(hi * scale))
        self.slider.setSingleStep(step)
        self.slider.setPageStep(max(1, int((hi - lo) * scale / 10)))
        self.slider.setCursor(Qt.PointingHandCursor)
        lay.addWidget(self.slider)
        self.slider.valueChanged.connect(self._moved)

    def _moved(self, raw):
        self.val.setText(self.fmt.format(raw / self.scale))
        if not self.signalsBlocked():
            v = raw / self.scale
            self.changed.emit(v if self.scale != 1 else int(v))

    def value(self):
        v = self.slider.value() / self.scale
        return v if self.scale != 1 else int(v)

    def setValue(self, v):
        self.blockSignals(True)
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(v * self.scale)))
        self.slider.blockSignals(False)
        self.blockSignals(False)
        self.val.setText(self.fmt.format(self.slider.value() / self.scale))


# ---------------------------------------------------------------------------- combo

class Combo(QComboBox):
    """QComboBox with a drawn chevron; items carry data. Supports group headers."""

    changed = Signal(object)

    def __init__(self, items=None, min_width=None):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        if min_width:
            self.setMinimumWidth(min_width)
        self.setMaxVisibleItems(16)
        for data, text in items or []:
            self.addItem(t(text), data)
        self.currentIndexChanged.connect(self._emit)

    def add_header(self, text):
        self.addItem(text, None)
        idx = self.count() - 1
        item = self.model().item(idx)
        item.setEnabled(False)
        f = theme.font(8.5, QFont.DemiBold)
        item.setFont(f)
        item.setForeground(qcolor(theme.TEXT_3))

    def _emit(self, _i):
        if not self.signalsBlocked():
            self.changed.emit(self.currentData())

    def value(self):
        return self.currentData()

    def setValue(self, data):
        self.blockSignals(True)
        i = self.findData(data)
        if i >= 0:
            self.setCurrentIndex(i)
        self.blockSignals(False)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(qcolor(theme.TEXT_2), 1.6)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        cx, cy = self.width() - 16, self.height() / 2
        path = QPainterPath()
        path.moveTo(cx - 4, cy - 2)
        path.lineTo(cx, cy + 2)
        path.lineTo(cx + 4, cy - 2)
        p.drawPath(path)


# ---------------------------------------------------------------------------- meters / badges

class LevelMeter(QWidget):
    """Thin horizontal bar with smooth easing toward the target value."""

    def __init__(self, color=theme.ACCENT, height=6):
        super().__init__()
        self.setFixedHeight(height)
        self.color = qcolor(color)
        self._v = 0.0
        self.target = 0.0

    def set_level(self, v):
        self.target = max(0.0, min(1.0, v))
        k = 0.5 if self.target > self._v else 0.15
        nv = self._v + (self.target - self._v) * k
        if abs(nv - self._v) > 0.002:
            self._v = nv
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        rad = r.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor(theme.SURFACE_3))
        p.drawRoundedRect(r, rad, rad)
        if self._v > 0.005:
            w = max(r.height(), r.width() * self._v)
            p.setBrush(self.color)
            p.drawRoundedRect(QRectF(r.left(), r.top(), w, r.height()), rad, rad)


class Pill(QLabel):
    """Small status badge: kind = good | warn | bad | info | neutral."""

    COLORS = {
        "good": (theme.GOOD, "rgba(62,207,142,0.12)"),
        "warn": (theme.WARN, "rgba(245,165,36,0.12)"),
        "bad": (theme.BAD, "rgba(240,90,90,0.12)"),
        "info": (theme.ACCENT, "rgba(91,140,255,0.13)"),
        "neutral": (theme.TEXT_2, "rgba(255,255,255,0.05)"),
    }

    def __init__(self, text="", kind="neutral"):
        super().__init__(text)
        self.set(text, kind)

    def set(self, text, kind="neutral"):
        fg, bg = self.COLORS.get(kind, self.COLORS["neutral"])
        self.setText(text)
        self.setStyleSheet(f"color: {fg}; background: {bg}; border-radius: 10px; padding: 3px 10px;"
                           " font-size: 8.5pt; font-weight: 600;")


class Banner(QFrame):
    """Inline message with icon, text and optional action button."""

    def __init__(self, kind="warn"):
        super().__init__()
        self.setObjectName("banner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 10, 10)
        lay.setSpacing(12)
        self.icon = icon_label(theme.Icon.WARNING, 12)
        lay.addWidget(self.icon, 0, Qt.AlignTop)
        self.text = label("", wrap=True)
        lay.addWidget(self.text, 1)
        self.action = QPushButton()
        self.action.setCursor(Qt.PointingHandCursor)
        self.action.hide()
        lay.addWidget(self.action, 0, Qt.AlignVCenter)
        self._cb = None
        self.action.clicked.connect(lambda: self._cb and self._cb())
        self.set_kind(kind)

    def set_kind(self, kind):
        fg, bg = Pill.COLORS.get(kind, Pill.COLORS["neutral"])
        glyph = {"warn": theme.Icon.WARNING, "bad": theme.Icon.WARNING,
                 "info": theme.Icon.INFO, "good": theme.Icon.CHECK}.get(kind, theme.Icon.INFO)
        self.icon.setText(glyph)
        self.icon.setStyleSheet(icon_css(12, fg))
        c = qcolor(fg)
        border = f"rgba({c.red()},{c.green()},{c.blue()},0.35)"
        self.setStyleSheet(f"#banner {{ background: {bg}; border: 1px solid {border}; border-radius: 10px; }}"
                           f"#banner > QLabel {{ background: transparent; }}")

    def show_message(self, text, kind="warn", action=None, callback=None):
        self.set_kind(kind)
        self.text.setText(text)
        self._cb = callback
        self.action.setVisible(bool(action))
        if action:
            self.action.setText(action)
        self.show()


# ---------------------------------------------------------------------------- toast

class Toast(QFrame):
    """Small notification that fades in at the bottom of its parent and disappears by itself."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setStyleSheet(f"QFrame {{ background: {theme.SURFACE_3}; border: 1px solid {theme.BORDER_STRONG};"
                           " border-radius: 10px; } QLabel { background: transparent; }")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 16, 10)
        lay.setSpacing(10)
        self.icon = icon_label(theme.Icon.CHECK, 11, theme.ACCENT)
        lay.addWidget(self.icon)
        self.text = QLabel()
        lay.addWidget(self.text)
        self.effect = QGraphicsOpacityEffect(self)
        self.effect.setOpacity(0)
        self.setGraphicsEffect(self.effect)
        self.anim = QPropertyAnimation(self.effect, b"opacity", self)
        self.anim.setDuration(180)
        self.move_anim = QPropertyAnimation(self, b"pos", self)
        self.move_anim.setDuration(220)
        self.move_anim.setEasingCurve(QEasingCurve.OutCubic)
        self.timer = QTimer(self, singleShot=True, timeout=self._hide)
        self.hide()

    def show_text(self, text, glyph=theme.Icon.CHECK, ms=2600):
        self.icon.setText(glyph)
        warn = glyph == theme.Icon.WARNING
        self.icon.setStyleSheet(icon_css(11, theme.WARN if warn else theme.ACCENT))
        self.text.setText(text)
        self.adjustSize()
        par = self.parentWidget()
        end = QPoint(par.width() - self.width() - 24, par.height() - self.height() - 22)
        self.show()
        self.raise_()
        self.move_anim.stop()
        self.move_anim.setStartValue(end + QPoint(0, 12))
        self.move_anim.setEndValue(end)
        self.move_anim.start()
        self.anim.stop()
        self.anim.setStartValue(self.effect.opacity())
        self.anim.setEndValue(1.0)
        self.anim.start()
        self.timer.start(ms)

    def _hide(self):
        self.anim.stop()
        self.anim.setStartValue(self.effect.opacity())
        self.anim.setEndValue(0.0)
        self.anim.start()
        self.anim.finished.connect(self._done)

    def _done(self):
        try:
            self.anim.finished.disconnect(self._done)
        except (RuntimeError, TypeError):
            pass
        if self.effect.opacity() < 0.05:
            self.hide()


def hbox(*widgets, spacing=10, margins=(0, 0, 0, 0), stretch_last=False):
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for w in widgets:
        if w is None:
            lay.addStretch(1)
        elif isinstance(w, QWidget):
            lay.addWidget(w)
        else:
            lay.addLayout(w)
    if stretch_last:
        lay.addStretch(1)
    return lay


def expanding(w):
    w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    return w
