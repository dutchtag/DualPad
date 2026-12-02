"""Adaptive triggers, rumble/haptics, light bar, gyro and touchpad pages."""

import threading

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QColorDialog, QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ..core import triggers
from . import theme
from .page import Page
from .theme import Icon, qcolor
from .visuals import GyroPreview, TriggerPreview
from .widgets import (Banner, Card, Combo, LevelMeter, Pill, Segmented, SettingRow, SliderRow, Toggle, button,
                      divider, label)
from ..core.i18n import N_, t

# ============================================================================ adaptive triggers

TRIGGER_MODES = [("off", N_("Uit")), ("feedback", N_("Weerstand")), ("weapon", N_("Wapen")), ("vibration", N_("Trillen"))]
MODE_HELP = {
    "off": N_("De trigger voelt zoals normaal."),
    "feedback": N_("Gelijkmatige weerstand vanaf een gekozen punt, zoals een rem of een veer."),
    "weapon": N_("Weerstand die opbouwt en dan wegvalt met een klik, zoals een trekker."),
    "vibration": N_("De trigger trilt vanaf een gekozen punt, zoals een machinegeweer of ABS."),
}
PARAM_TEXT = {
    "position": (N_("Begin"), "{:.0f}"), "strength": (N_("Kracht"), "{:.0f}"), "start": (N_("Begin"), "{:.0f}"),
    "end": (N_("Klikpunt"), "{:.0f}"), "amplitude": (N_("Sterkte"), "{:.0f}"), "frequency": (N_("Frequentie"), "{:.0f} Hz"),
}
PRESETS = [
    (N_("Shooter"), {"mode": "feedback", "position": 2, "strength": 3},
     {"mode": "weapon", "start": 4, "end": 7, "strength": 7}),
    (N_("Racen"), {"mode": "feedback", "position": 1, "strength": 6},
     {"mode": "feedback", "position": 3, "strength": 3}),
    (N_("Boog spannen"), {"mode": "off"}, {"mode": "feedback", "position": 0, "strength": 8}),
    (N_("Machinegeweer"), {"mode": "feedback", "position": 2, "strength": 2},
     {"mode": "vibration", "position": 3, "amplitude": 7, "frequency": 16}),
    (N_("Pistool"), {"mode": "off"}, {"mode": "weapon", "start": 2, "end": 4, "strength": 8}),
    (N_("Alles uit"), {"mode": "off"}, {"mode": "off"}),
]


class TriggerCard(Card):
    def __init__(self, ctx, side, title):
        super().__init__(title, None, Icon.BOLT)
        self.ctx, self.side = ctx, side
        self.mode = Segmented(TRIGGER_MODES)
        self.mode.changed.connect(self._mode_changed)
        self.add(self.mode)
        self.help = label("", "muted", wrap=True)
        self.add(self.help)
        self.preview = TriggerPreview()
        self.add(self.preview)
        self.sliders = {}
        holder = QVBoxLayout()
        holder.setSpacing(10)
        all_params = {}
        for _builder, params in triggers.EFFECTS.values():
            for name, lo, hi, _d in params:
                all_params[name] = (lo, hi)
        for name, (lo, hi) in all_params.items():
            text, fmt = PARAM_TEXT[name]
            s = SliderRow(t(text), lo, hi, fmt)
            s.changed.connect(lambda v, n=name: self._param_changed(n, v))
            self.sliders[name] = s
            holder.addWidget(s)
        self.add(holder)
        self.load()

    def spec(self):
        return self.ctx.profile[self.side]

    def load(self):
        spec = self.spec()
        mode = spec.get("mode", "off")
        self.mode.setValue(mode)
        _b, params = triggers.EFFECTS.get(mode, triggers.EFFECTS["off"])
        names = {n for n, *_ in params}
        for name, s in self.sliders.items():
            s.setVisible(name in names)
        for name, lo, hi, default in params:
            self.sliders[name].setValue(spec.get(name, default))
        self.help.setText(t(MODE_HELP.get(mode, "")))
        self.preview.set_spec(self._full_spec())

    def _full_spec(self):
        spec = dict(self.spec())
        _b, params = triggers.EFFECTS.get(spec.get("mode", "off"), triggers.EFFECTS["off"])
        for name, _lo, _hi, default in params:
            spec.setdefault(name, default)
        return spec

    def _mode_changed(self, mode):
        self.ctx.profile[self.side] = {"mode": mode} | {k: v for k, v in self.spec().items() if k != "mode"}
        self.ctx.touch(self.side)
        self.load()

    def _param_changed(self, name, value):
        spec = self.spec()
        spec[name] = int(value)
        if spec.get("mode") == "weapon":
            # keep the click point after the start
            if name == "start" and spec.get("end", 7) <= value:
                spec["end"] = min(8, int(value) + 1)
                self.sliders["end"].setValue(spec["end"])
            if name == "end" and spec.get("start", 4) >= value:
                spec["start"] = max(2, int(value) - 1)
                self.sliders["start"].setValue(spec["start"])
        self.ctx.touch(self.side)
        self.preview.set_spec(self._full_spec())


class TriggersPage(Page):
    title = N_("Adaptieve triggers")
    subtitle = N_("Geef L2 en R2 weerstand of een klik. Wijzigingen voel je meteen: druk de trigger in om te testen.")
    requires = "triggers"
    requires_text = N_("heeft geen adaptieve triggers; dat kan alleen de DualSense.")

    def __init__(self, ctx):
        super().__init__(ctx)
        self.cards = {"left_trigger": TriggerCard(ctx, "left_trigger", t("L2 (links)")),
                      "right_trigger": TriggerCard(ctx, "right_trigger", t("R2 (rechts)"))}
        self.row(*self.cards.values())

        presets = Card(t("Voorbeelden"), t("Een startpunt om mee te beginnen. Daarna kun je alles bijstellen."),
                       Icon.APPS)
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, (name, left, right) in enumerate(PRESETS):
            b = button(t(name))
            b.clicked.connect(lambda _=False, n=name, l=left, r=right: self._preset(n, l, r))
            grid.addWidget(b, 0, i)
        presets.add(grid)
        self.layout_.addWidget(presets)

    def _preset(self, name, left, right):
        self.ctx.profile["left_trigger"] = dict(left)
        self.ctx.profile["right_trigger"] = dict(right)
        self.ctx.touch("triggers")
        for c in self.cards.values():
            c.load()
        self.ctx.toast.emit(t("Voorbeeld '{name}' toegepast", name=t(name)), Icon.CHECK)

    def on_profile_loaded(self):
        for c in self.cards.values():
            c.load()

    def on_frame(self, rt):
        s = rt.ds.state if rt else None
        self.cards["left_trigger"].preview.set_position(s.l2 / 255 if s else 0)
        self.cards["right_trigger"].preview.set_position(s.r2 / 255 if s else 0)


# ============================================================================ rumble & haptics

class HapticsPage(Page):
    title = N_("Trilling en haptiek")
    subtitle = N_("Trilling uit games, en geluid omzetten naar gevoel, zoals op een PS5.")

    def __init__(self, ctx):
        super().__init__(ctx)
        self._tick = 0
        rumble = Card(t("Trilling uit games"), t("Wat games naar de virtuele controller sturen."), Icon.VIBRATE)
        rumble.add(ctx.bind(SliderRow(t("Sterkte"), 0, 100, "{:.0f}%"), "rumble_strength"))
        test = button(t("Test trilling"), Icon.PLAY)
        test.clicked.connect(self._test_rumble)
        rumble.add(SettingRow(t("Even testen"), t("Laat de controller een halve seconde trillen."), test))
        self.layout_.addWidget(rumble)

        self.state_pill = Pill(t("Uit"))
        audio = Card(t("Geluid naar haptiek"), t("Vangt het geluid van je pc op (games, muziek, video) en laat je "
                     "het voelen."), Icon.VOLUME, trailing=self.state_pill)
        audio.add(SettingRow(t("Aan"), None, ctx.bind(Toggle(), "haptics.enabled")))
        audio.add(divider())
        audio.add(SettingRow(
            t("Uitvoer"),
            t("Echte haptiek gebruikt de trilspoelen in de grepen (fijn en precies, alleen via USB). "
            "Trilmotoren werkt ook via Bluetooth. Automatisch kiest zelf."),
            ctx.bind(Segmented([("auto", t("Automatisch")), ("haptic", t("Echte haptiek")), ("rumble", t("Trilmotoren"))],
                               compact=True), "haptics.mode")))
        audio.add(SettingRow(t("Focus"), t("Bas voelt vooral explosies en beats, Gebalanceerd ook stemmen en details."),
                             ctx.bind(Segmented([("bass", t("Bas")), ("balanced", t("Gebalanceerd"))], compact=True),
                                      "haptics.focus")))
        audio.add(ctx.bind(SliderRow(t("Sterkte"), 0, 100, "{:.0f}%"), "haptics.strength"))
        meters = QGridLayout()
        meters.setHorizontalSpacing(14)
        meters.setVerticalSpacing(8)
        self.m_in = LevelMeter(theme.TEXT_2)
        self.m_out = LevelMeter(theme.ACCENT)
        meters.addWidget(label(t("Geluid"), "rowDesc"), 0, 0)
        meters.addWidget(self.m_in, 0, 1)
        meters.addWidget(label(t("Naar controller"), "rowDesc"), 1, 0)
        meters.addWidget(self.m_out, 1, 1)
        meters.setColumnStretch(1, 1)
        audio.add(meters)
        self.status = label("", "muted", wrap=True)
        audio.add(self.status)
        test_h = button(t("Test haptiek"), Icon.PLAY)
        test_h.clicked.connect(self._test_haptics)
        audio.add(SettingRow(t("Haptiek testen"), t("Een korte puls op de trilspoelen (controller via USB)."), test_h))
        self.layout_.addWidget(audio)

    def _test_rumble(self):
        rt = self.ctx.pad()
        if not rt:
            self.ctx.toast.emit(t("Geen controller verbonden"), Icon.WARNING)
            return
        rt.ds.update_output(rumble_left=200, rumble_right=160)
        QTimer.singleShot(500, lambda: self.ctx.engine._push_rumble(rt))

    def _test_haptics(self):
        rt = self.ctx.pad()
        if not rt or rt.kind != "dualsense" or rt.dev.bluetooth is not False:
            self.ctx.toast.emit(t("Echte haptiek werkt alleen met een DualSense via USB"), Icon.WARNING)
            return

        def run():
            try:
                self.ctx.engine.test_haptics()
            except Exception as e:
                self.ctx.engine.notify(str(e), "warn")
        threading.Thread(target=run, daemon=True).start()

    def on_frame(self, rt):
        h = self.ctx.engine.haptics
        self.m_in.set_level(h.input_level if h else 0)
        self.m_out.set_level(h.output_level if h else 0)
        self._tick += 1
        if self._tick % 15:
            return
        e = self.ctx.engine
        cfg = self.ctx.profile["haptics"]
        if h is None:
            self.state_pill.set(t("Niet beschikbaar"), "bad")
            self.status.setText(e.haptics_error or "")
        elif not cfg["enabled"]:
            self.state_pill.set(t("Uit"), "neutral")
            self.status.setText("")
        elif h.mode:
            self.state_pill.set(t("Echte haptiek") if h.mode == "haptic" else t("Trilmotoren"), "good")
            self.status.setText(t("Luistert naar: {device}", device=h.source_name))
        else:
            self.state_pill.set(t("Fout"), "bad")
            self.status.setText(e.haptics_error or t("Bezig met starten…"))


# ============================================================================ light bar

class Swatch(QPushButton):
    def __init__(self, rgb):
        super().__init__()
        self.rgb = rgb
        self.selected = False
        self.setFixedSize(30, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(15, 15)
        if self.selected:
            p.setPen(QPen(qcolor("white"), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 13.5, 13.5)
        elif self.underMouse():
            p.setPen(QPen(qcolor(theme.TEXT_3), 1.5))
            p.drawEllipse(c, 13.5, 13.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(*self.rgb))
        p.drawEllipse(c, 10, 10)


class PlayerLeds(QWidget):
    """Five clickable dots mirroring the LEDs under the touchpad."""

    changed = Signal(object)

    def __init__(self):
        super().__init__()
        self.mask = 0
        self.setFixedSize(5 * 26, 22)
        self.setCursor(Qt.PointingHandCursor)

    def value(self):
        return self.mask

    def setValue(self, v):
        self.mask = int(v) & 0x1F
        self.update()

    def mousePressEvent(self, e):
        i = int(e.position().x() // 26)
        if 0 <= i < 5:
            self.mask ^= 1 << i
            self.update()
            self.changed.emit(self.mask)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for i in range(5):
            on = bool(self.mask & (1 << i))
            r = QRectF(i * 26 + 4, 7, 18, 8)
            p.setPen(QPen(qcolor(theme.BORDER_STRONG), 1))
            p.setBrush(qcolor("white") if on else qcolor(theme.SURFACE_3))
            p.drawRoundedRect(r, 4, 4)


class LightPage(Page):
    title = N_("Lampje")
    subtitle = N_("Kleur van de lichtbalk, de spelerlampjes en wat het lampje laat zien.")
    requires = "led"
    requires_text = N_("heeft geen lichtbalk die DualPad kan aansturen.")
    COLORS = [(40, 110, 255), (0, 200, 255), (0, 220, 120), (255, 200, 0), (255, 110, 0),
              (255, 30, 40), (255, 60, 180), (150, 70, 255), (255, 255, 255)]

    def __init__(self, ctx):
        super().__init__(ctx)
        card = Card(t("Lichtbalk"), None, Icon.BULB)
        card.add(SettingRow(t("Laat zien"), t("Batterij = groen, oranje of rood afhankelijk van de lading."),
                            ctx.bind(Segmented([("static", t("Vaste kleur")), ("battery", t("Batterij")),
                                                ("off", t("Uit"))]), "led_mode")))
        card.add(divider())
        sw = QHBoxLayout()
        sw.setSpacing(4)
        self.swatches = []
        for rgb in self.COLORS:
            s = Swatch(rgb)
            s.clicked.connect(lambda _=False, c=rgb: self._set_color(c))
            self.swatches.append(s)
            sw.addWidget(s)
        sw.addSpacing(10)
        custom = button(t("Eigen kleur…"), Icon.COLOR)
        custom.clicked.connect(self._custom)
        sw.addWidget(custom)
        sw.addStretch(1)
        card.add(label(t("Kleur"), "rowTitle"))
        card.add(sw)
        card.add(divider())
        card.add(SettingRow(t("Pulseren tijdens laden"), None, ctx.bind(Toggle(), "charge_pulse")))
        card.add(SettingRow(t("Rood knipperen bij bijna lege batterij"), t("Onder 15%."),
                            ctx.bind(Toggle(), "low_battery_flash")))
        self.layout_.addWidget(card)

        pl = Card(t("Spelerlampjes"), t("De vijf witte lampjes onder het touchpad."), Icon.APPS)
        pl.add(SettingRow(t("Welke lampjes"), t("Klik om aan of uit te zetten."), ctx.bind(PlayerLeds(), "player_leds")))
        pl.add(SettingRow(t("Helderheid"), None, ctx.bind(
            Segmented([(0, t("Hoog")), (1, t("Middel")), (2, t("Laag"))], compact=True), "led_brightness")))
        self.layout_.addWidget(pl)
        self._mark()
        ctx.edited.connect(lambda path: path == "led" and self._mark())

    def _set_color(self, rgb):
        self.ctx.set("led", list(rgb))
        if self.ctx.profile["led_mode"] != "static":
            self.ctx.set("led_mode", "static")
        self._mark()

    def _custom(self):
        c = QColorDialog.getColor(QColor(*self.ctx.profile["led"]), self, t("Kleur van de lichtbalk"))
        if c.isValid():
            self._set_color([c.red(), c.green(), c.blue()])

    def _mark(self):
        cur = tuple(self.ctx.profile["led"])
        for s in self.swatches:
            s.selected = s.rgb == cur
            s.update()

    def on_profile_loaded(self):
        self._mark()


# ============================================================================ gyro

GYRO_BUTTONS = [("l2", "L2"), ("r2", "R2"), ("l1", "L1"), ("r1", "R1"), ("touch", N_("Touchpad aanraken")),
                ("l3", "L3"), ("r3", "R3"), ("cross", N_("Kruisje")), ("square", N_("Vierkantje")),
                ("circle", N_("Rondje")), ("triangle", N_("Driehoekje")), ("mute", N_("Mute"))]


class GyroPage(Page):
    title = N_("Gyro")
    subtitle = N_("Richt door de controller te kantelen en te draaien. Fijn voor shooters: grof met de stick, fijn met gyro.")
    requires = "gyro"
    requires_text = N_("heeft geen bewegingssensor (gyro).")

    def __init__(self, ctx):
        super().__init__(ctx)
        main = Card(t("Gyro richten"), None, Icon.ROTATE, trailing=ctx.bind(Toggle(), "gyro.enabled"))
        self.output = ctx.bind(Segmented([("mouse", t("Muis")), ("stick", t("Rechter stick"))]), "gyro.output")
        main.add(SettingRow(t("Stuurt"), t("Muis werkt het preciest in pc-games. Rechter stick werkt in elke game "
                            "met controllersteun."), self.output))
        self.activation = ctx.bind(Segmented([("always", t("Altijd")), ("hold", t("Knop ingedrukt")),
                                              ("toggle", t("Aan/uit met knop"))], compact=True), "gyro.activation")
        main.add(SettingRow(t("Wanneer actief"), None, self.activation))
        self.btn = ctx.bind(Combo(GYRO_BUTTONS, min_width=180), "gyro.button")
        self.btn_row = SettingRow(t("Activeerknop"), t("Tip: L2 (richten) zet gyro alleen aan als je mikt."), self.btn)
        main.add(self.btn_row)

        sens = Card(t("Gevoeligheid"), None, Icon.SLIDERS)
        sens.add(ctx.bind(SliderRow(t("Horizontaal"), 0.5, 30, "{:.1f}", scale=10), "gyro.sens_x"))
        sens.add(ctx.bind(SliderRow(t("Verticaal"), 0.5, 30, "{:.1f}", scale=10), "gyro.sens_y"))
        sens.add(ctx.bind(SliderRow(t("Gladstrijken"), 0, 100, "{:.0f}%",
                                    desc=t("Haalt trillen uit kleine bewegingen. Snelle bewegingen blijven direct.")),
                          "gyro.smoothing"))
        self.stick_min = ctx.bind(SliderRow(t("Minimale stickuitslag"), 0, 50, "{:.0f}%",
                                            desc=t("Zodat kleine bewegingen niet in de dode zone van de game vallen.")),
                                  "gyro.stick_min")
        sens.add(self.stick_min)
        sens.add(SettingRow(t("Horizontaal omkeren"), None, ctx.bind(Toggle(), "gyro.invert_x")))
        sens.add(SettingRow(t("Verticaal omkeren"), None, ctx.bind(Toggle(), "gyro.invert_y")))
        self.row(main, sens)

        test = Card(t("Testen en kalibreren"), t("Beweeg de controller: het vizier volgt zoals de muis zou doen. "
                    "Loopt het weg terwijl je stilhoudt? Kalibreer dan."), Icon.TARGET)
        self.preview = GyroPreview()
        test.add(self.preview)
        cal = button(t("Kalibreren"), Icon.REFRESH)
        cal.clicked.connect(self._calibrate)
        self.cal_status = label(t("Leg de controller plat en stil neer en klik op Kalibreren."), "muted", wrap=True)
        test.add(SettingRow(t("Kalibratie"), None, cal))
        test.add(self.cal_status)
        self.layout_.addWidget(test)
        ctx.edited.connect(self._visibility)
        self._visibility()

    def _visibility(self, *_):
        g = self.ctx.profile["gyro"]
        self.stick_min.setVisible(g["output"] == "stick")
        self.btn_row.setEnabled(g["activation"] != "always")

    def on_profile_loaded(self):
        self._visibility()

    def _calibrate(self):
        if not self.ctx.pad():
            self.ctx.toast.emit(t("Geen controller verbonden"), Icon.WARNING)
            return
        self.ctx.engine.calibrate_gyro()
        self.cal_status.setText(t("Bezig… niet bewegen."))

    def on_frame(self, rt):
        if rt is None or rt.gyro is None:
            return
        g = rt.gyro
        cfg = self.ctx.profile["gyro"]
        names = dict(GYRO_BUTTONS)
        if not cfg["enabled"]:
            self.preview.idle_text = t("Gyro staat uit. Zet hem aan met de schakelaar hierboven.")
        elif cfg["activation"] == "hold":
            self.preview.idle_text = t("Houd {button} in om te richten", button=t(names.get(cfg['button'], cfg['button'])))
        elif cfg["activation"] == "toggle":
            self.preview.idle_text = t("Druk op {button} om aan te zetten", button=t(names.get(cfg['button'], cfg['button'])))
        # g.active is computed by the reader thread with the same rules the output uses
        self.preview.feed(g.rate[0], g.rate[1], bool(g.active), cfg, 1 / 60)
        if self.cal_status.text().startswith("Bezig") and not g.calibrating:
            self.cal_status.setText(t("Gekalibreerd. Het vizier hoort nu stil te staan als je niet beweegt."))


# ============================================================================ touchpad

class TouchView(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(150)
        self.touches = []
        self.clicked = False

    def set(self, touches, clicked):
        if (touches, clicked) != (self.touches, self.clicked):
            self.touches, self.clicked = touches, clicked
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h = self.height() - 2
        w = min(self.width() - 2, h * 16 / 9 * 1.25)
        r = QRectF((self.width() - w) / 2, 1, w, h)
        p.setPen(QPen(qcolor(theme.ACCENT if self.clicked else theme.BORDER_STRONG), 1.5))
        p.setBrush(qcolor(theme.SURFACE_2))
        p.drawRoundedRect(r, 14, 14)
        for i, (x, y) in enumerate(self.touches):
            c = QPointF(r.left() + 8 + (r.width() - 16) * x / 1919, r.top() + 8 + (r.height() - 16) * y / 1079)
            p.setPen(Qt.NoPen)
            p.setBrush(qcolor(theme.ACCENT, 0.25))
            p.drawEllipse(c, 16, 16)
            p.setBrush(qcolor(theme.ACCENT))
            p.drawEllipse(c, 6, 6)
            p.setPen(qcolor(theme.TEXT_2))
            p.setFont(theme.font(8))
            p.drawText(c + QPointF(12, -10), str(i + 1))


class TouchpadPage(Page):
    title = N_("Touchpad")
    subtitle = N_("Gebruik het touchpad als laptop-touchpad: bewegen, tikken om te klikken en scrollen met twee vingers.")
    requires = "touchpad"
    requires_text = N_("heeft geen touchpad.")

    def __init__(self, ctx):
        super().__init__(ctx)
        self._tick = 0
        self.steam = Banner("info")
        self.steam.hide()
        self.layout_.addWidget(self.steam)
        card = Card(t("Touchpad als muis"), None, Icon.TOUCH, trailing=ctx.bind(Toggle(), "touchpad.mouse"))
        card.add(ctx.bind(SliderRow(t("Snelheid"), 0.2, 4.0, "{:.1f}×", scale=10), "touchpad.sensitivity"))
        card.add(SettingRow(t("Tikken om te klikken"), t("Eén vinger = linksklik, twee vingers = rechtsklik."),
                            ctx.bind(Toggle(), "touchpad.tap_click")))
        card.add(SettingRow(t("Scrollen met twee vingers"), None, ctx.bind(Toggle(), "touchpad.scroll")))
        self.view = TouchView()
        live = Card(t("Live"), t("Indrukken = klikken. Indrukken met twee vingers = rechtsklik."), Icon.VIEW)
        live.add(self.view)
        self.row(card, live)

    def _hide_from_steam(self):
        from ..core import setup_tools
        if not setup_tools.component_installed("hidhide"):
            self.ctx.navigate.emit("settings")
            self.ctx.toast.emit(t("Installeer eerst HidHide"), Icon.INFO)
            return

        def run():
            try:
                setup_tools.hidhide_hide_controllers(lambda _m: None)
                self.ctx.engine.notify(t("Controller verborgen voor Steam en games"))
            except Exception as e:
                self.ctx.engine.notify(t("Verbergen lukte niet: {error}", error=e), "warn")
        threading.Thread(target=run, daemon=True).start()

    def on_frame(self, rt):
        self._tick += 1
        if self._tick % 30 == 1:
            if self.ctx.steam_running and not self.ctx.profile["touchpad"]["mouse"]:
                self.steam.show_message(
                    t("Beweegt de muis nog met het touchpad terwijl dit uit staat? Dat doet Steam, niet DualPad: "
                    "Steam gebruikt het touchpad als muis zolang je in Windows zit (desktopindeling). Zet dat uit in "
                    "Steam → Instellingen → Controller → Desktopindeling, of verberg de controller voor Steam."),
                    "info", t("Verbergen voor Steam"), self._hide_from_steam)
            else:
                self.steam.hide()
        if rt is None:
            self.view.set([], False)
            return
        s = rt.ds.state
        self.view.set([(t.x, t.y) for t in s.touches if t.active], bool(s.buttons.get("touchpad")))
