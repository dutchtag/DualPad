"""Main window: sidebar navigation, animated page stack, status chip, tray integration."""

import threading

from PySide6.QtCore import (QEasingCurve, QParallelAnimationGroup, QPoint, QPropertyAnimation, QRectF, QSize,
                            Qt, QTimer, Signal)
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMainWindow,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..core import profiles, winutil
from . import theme
from .context import Ctx
from .pages_controller import ButtonsPage, OverviewPage, SticksPage
from .pages_feel import GyroPage, HapticsPage, LightPage, TouchpadPage, TriggersPage
from .pages_manage import ProfilesPage, SettingsPage
from .pages_help import HelpPage
from .pages_polling import PollingPage
from .theme import Icon, qcolor
from .visuals import BatteryGlyph
from .widgets import Toast, label
from ..core import i18n
from ..core.i18n import N_, t

NAV = [
    (N_("Controller"), [("overview", N_("Overzicht"), Icon.HOME, OverviewPage),
                    ("buttons", N_("Knoppen"), Icon.GAMEPAD, ButtonsPage),
                    ("sticks", N_("Sticks en triggers"), Icon.SLIDERS, SticksPage),
                    ("polling", N_("Pollingrate"), Icon.SPEED, PollingPage)]),
    (N_("Gevoel"), [("triggers", N_("Adaptieve triggers"), Icon.BOLT, TriggersPage),
                ("haptics", N_("Trilling en haptiek"), Icon.VIBRATE, HapticsPage),
                ("light", N_("Lampje"), Icon.BULB, LightPage)]),
    (N_("Beweging"), [("gyro", N_("Gyro"), Icon.ROTATE, GyroPage),
                  ("touchpad", N_("Touchpad"), Icon.TOUCH, TouchpadPage)]),
    (N_("Beheer"), [("profiles", N_("Profielen"), Icon.LIBRARY, ProfilesPage),
                ("settings", N_("Instellingen"), Icon.SETTINGS, SettingsPage),
                ("help", N_("Oplossingen"), Icon.HELP, HelpPage)]),
]


from .branding import app_icon  # noqa: E402,F401  (the logo; re-exported for app.py)


class NavButton(QAbstractButton):
    def __init__(self, text, glyph):
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(38)
        self.text_, self.glyph = t(text), glyph
        self._hover = 0.0

    def enterEvent(self, e):
        self._hover = 1.0
        self.update()

    def leaveEvent(self, e):
        self._hover = 0.0
        self.update()

    def sizeHint(self):
        return QSize(200, 38)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(8, 2, -8, -2)
        if self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(theme.ACCENT, 0.13))
            p.drawRoundedRect(r, 8, 8)
            p.setBrush(qcolor(theme.ACCENT))
            p.drawRoundedRect(QRectF(r.left(), r.center().y() - 8, 3, 16), 1.5, 1.5)
        elif self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor("white", 0.04))
            p.drawRoundedRect(r, 8, 8)
        col = qcolor(theme.TEXT if (self.isChecked() or self._hover) else theme.TEXT_2)
        p.setPen(qcolor(theme.ACCENT) if self.isChecked() else col)
        p.setFont(theme.icon_font(11))
        p.drawText(QRectF(r.left() + 12, r.top(), 22, r.height()), Qt.AlignCenter, self.glyph)
        p.setPen(col)
        p.setFont(theme.font(10, 600 if self.isChecked() else 400))
        p.drawText(QRectF(r.left() + 44, r.top(), r.width() - 48, r.height()), Qt.AlignVCenter, self.text_)


class StatusChip(QWidget):
    """Bottom of the sidebar: connection dot, controller name, battery."""

    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("chip")
        self.setStyleSheet(f"#chip {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER};"
                           " border-radius: 10px; } #chip QLabel { background: transparent; }")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(10)
        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        lay.addWidget(self.dot)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.name = label(t("Geen controller"), "rowTitle")
        self.sub = label(t("Sluit aan via USB of Bluetooth"), "rowDesc")
        col.addWidget(self.name)
        col.addWidget(self.sub)
        lay.addLayout(col, 1)
        self.batt = BatteryGlyph()
        lay.addWidget(self.batt)
        self._state = None

    def set(self, rt, profile_name):
        if rt:
            s = rt.ds.state
            state = (rt.ds.model, rt.ds.connection, s.battery, s.charging, profile_name)
        else:
            state = (None, None, 0, "", profile_name)
        if state == self._state:
            return
        self._state = state
        if rt:
            self.dot.setStyleSheet(f"background: {theme.GOOD}; border-radius: 4px;")
            self.name.setText(rt.ds.model)
            self.sub.setText(f"{rt.ds.connection} · {s.battery}% · {profile_name}")
            self.batt.show()
            self.batt.set(s.battery, s.charging == "charging")
        else:
            self.dot.setStyleSheet(f"background: {theme.TEXT_3}; border-radius: 4px;")
            self.name.setText(t("Geen controller"))
            self.sub.setText(t("Profiel: {name}", name=profile_name))
            self.batt.hide()

    def mousePressEvent(self, e):
        self.clicked.emit()


class WindowManager:
    """Owns the main window and replaces it when the language changes (everything is rebuilt in the
    new language; the engine, controllers and virtual controllers keep running untouched)."""

    def __init__(self, engine, tray_hint=None):
        self.engine = engine
        self.tray_hint = tray_hint
        self.win = None
        self._make()

    def _make(self):
        w = MainWindow(self.engine, tray_hint=self.tray_hint)
        w.rebuild_requested.connect(self.rebuild)
        self.win = w
        return w

    def rebuild(self, lang):
        old = self.win
        i18n.set_language(lang)
        geometry, visible = old.geometry(), old.isVisible()
        new = self._make()
        new.setGeometry(geometry)
        new.show_page("settings", animate=False)
        old.retire()
        if visible:
            new.show()


class MainWindow(QMainWindow):
    conflicts_found = Signal(list)
    rebuild_requested = Signal(str)      # language code: the app replaces this window

    def __init__(self, engine, tray_hint=None):
        super().__init__()
        self.engine = engine
        self.ctx = Ctx(engine)
        self.quitting = False
        self.setWindowTitle(t("DualPad"))
        self.setWindowIcon(app_icon())
        self.resize(1240, 820)
        self.setMinimumSize(1020, 660)

        root = QWidget()
        root.setObjectName("content")
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # ---- sidebar
        side = QWidget()
        side.setObjectName("sidebar")
        side.setAttribute(Qt.WA_StyledBackground, True)
        side.setFixedWidth(236)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 18, 0, 14)
        sl.setSpacing(1)
        brand = QHBoxLayout()
        brand.setContentsMargins(18, 0, 18, 12)
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(30, 30))
        brand.addWidget(logo)
        bcol = QVBoxLayout()
        bcol.setSpacing(0)
        bcol.addWidget(label("DualPad", "brand"))
        bcol.addWidget(label(t("voor je DualSense"), "brandSub"))
        brand.addLayout(bcol, 1)
        sl.addLayout(brand)

        self.stack = QStackedWidget()
        self.pages = {}
        self.nav = {}
        for section, items in NAV:
            sl.addWidget(label(i18n.upper(t(section)), "navSection"))
            for key, text, glyph, cls in items:
                b = NavButton(text, glyph)
                b.clicked.connect(lambda _=False, k=key: self.show_page(k))
                sl.addWidget(b)
                self.nav[key] = b
                page = cls(self.ctx)
                self.pages[key] = page
                self.stack.addWidget(page)
        sl.addStretch(1)
        self.chip = StatusChip()
        self.chip.clicked.connect(lambda: self.show_page("overview"))
        chip_wrap = QHBoxLayout()
        chip_wrap.setContentsMargins(12, 0, 12, 0)
        chip_wrap.addWidget(self.chip)
        sl.addLayout(chip_wrap)
        lay.addWidget(side)
        lay.addWidget(self.stack, 1)

        self.toast = Toast(root)
        self.ctx.toast.connect(lambda text, glyph: self.toast.show_text(text, glyph or Icon.CHECK))
        self.ctx.navigate.connect(self.show_page)
        self.ctx.profile_switched.connect(self._on_profile_switched)
        self.ctx.profile_reloaded.connect(lambda: [pg.on_profile_loaded() for pg in self.pages.values()])
        self.ctx.notify.connect(self._on_notify)
        self.ctx.language_changed.connect(self.rebuild_requested.emit)
        self.conflicts_found.connect(self._set_conflicts)
        self.tray_hint = tray_hint

        self.current = None
        self.show_page("overview", animate=False)

        # ---- timers
        self._frame = 0
        self.timer = QTimer(self, timeout=self._on_frame)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.start(16)
        self.engine.scan()
        self._check_conflicts()

    # ------------------------------------------------------------------ navigation
    def show_page(self, key, animate=True):
        if key == self.current or key not in self.pages:
            return
        for k, b in self.nav.items():
            b.setChecked(k == key)
        page = self.pages[key]
        self.current = key
        self.stack.setCurrentWidget(page)
        page.verticalScrollBar().setValue(0)     # always open a page at the top
        self.setFocus()                          # don't let a text field grab focus and scroll down
        if animate:
            eff = QGraphicsOpacityEffect(page)
            page.setGraphicsEffect(eff)
            fade = QPropertyAnimation(eff, b"opacity", page)
            fade.setDuration(180)
            fade.setStartValue(0.0)
            fade.setEndValue(1.0)
            fade.setEasingCurve(QEasingCurve.OutCubic)
            # drop the effect afterwards: it costs performance on every repaint
            fade.finished.connect(lambda p=page: p.setGraphicsEffect(None))
            fade.start(QPropertyAnimation.DeleteWhenStopped)

    # ------------------------------------------------------------------ periodic
    def _on_frame(self):
        self._frame += 1
        rt = self.ctx.pad()
        if self.isVisible() and not self.isMinimized():
            page = self.pages[self.current]
            try:
                page.on_frame(rt)
            except Exception:
                import logging
                logging.getLogger(__name__).exception("page frame failed")
            if self._frame % 10 == 0:
                self.chip.set(rt, profiles.display_name(self.engine.profile["name"]))
            if self._frame % 30 == 0:
                page.update_caps(rt)
        if self._frame % 2 == 0:
            self.engine.tick()
        if self._frame % 90 == 0:
            self.engine.scan()
        if self._frame % 600 == 0:
            self._check_conflicts()

    def _check_conflicts(self):
        def work():
            exes = winutil.running_exes()
            self.conflicts_found.emit([winutil.running_conflicts(exes), "steam.exe" in exes])
        threading.Thread(target=work, daemon=True).start()

    def _set_conflicts(self, result):
        self.ctx.conflicts, self.ctx.steam_running = result

    def _on_notify(self, text, kind):
        glyph = Icon.WARNING if kind == "warn" else Icon.INFO
        if self.isVisible() and not self.isMinimized() and self.isActiveWindow():
            self.toast.show_text(text, glyph)
        elif self.tray_hint:
            self.tray_hint(text)

    def _on_profile_switched(self, name, manual, reason):
        self.ctx.load()
        for page in self.pages.values():
            page.on_profile_loaded()
        if not manual and self.engine.settings.get("notify_switch", True):
            text = (t("Profiel '{name}' voor {game}", name=profiles.display_name(name), game=reason) if reason
                    else t("Profiel '{name}' (terug)", name=profiles.display_name(name)))
            if self.isVisible() and not self.isMinimized():
                self.toast.show_text(text, Icon.LIBRARY)
            elif self.tray_hint:
                self.tray_hint(text)

    def showEvent(self, e):
        super().showEvent(e)
        winutil.dark_title_bar(int(self.winId()))

    def retire(self):
        """Shut this window down for good (it is being replaced by a new one)."""
        self.quitting = True
        self.timer.stop()
        self.ctx.flush()
        self.ctx.detach()
        self.close()
        self.deleteLater()

    def closeEvent(self, e):
        self.ctx.flush()
        if not self.quitting and self.engine.settings.get("close_to_tray", True) and self.tray_hint:
            e.ignore()
            self.hide()
            if not self.engine.settings.get("tray_hint_shown"):
                self.tray_hint(t("DualPad draait verder in het systeemvak."))
                self.engine.settings["tray_hint_shown"] = True
                self.engine.save_settings()
            return
        e.accept()
