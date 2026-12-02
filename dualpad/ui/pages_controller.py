"""Overview, button mapping and sticks/triggers pages."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ..core import profiles, winutil
from ..core.device_base import MODEL_BUTTONS, MODEL_NAMES
from ..core.device_base import label as button_label
from ..core.vpad import norm_axis, shape_stick, shape_trigger
from . import theme
from .pad_drawing import PadDrawing
from .page import Page
from .theme import Icon
from .visuals import BatteryGlyph, StickPreview
from .widgets import (Banner, Card, Combo, LevelMeter, Pill, Segmented, SettingRow, SliderRow, Toggle,
                      button, divider, icon_label, label)
from ..core import i18n
from ..core.i18n import N_, t

EMULATION_OPTIONS = [("xbox360", N_("Xbox 360")), ("ds4", N_("DualShock 4")), ("off", N_("Uit"))]
EMULATION_NAMES = dict(EMULATION_OPTIONS)
VPAD_MODES = [("games", N_("Tijdens games")), ("always", N_("Altijd")), ("manual", N_("Handmatig"))]
CHARGE_TEXT = {"charging": N_("Aan het laden"), "discharging": N_("Op batterij"), "full": N_("Volledig opgeladen"),
               "error": N_("Laadprobleem"), "unknown": "—", "wired": N_("Via kabel")}
# which drawn element shows a virtual-controller target
SLOT_FOR_TARGET = {"A": "cross", "B": "circle", "X": "square", "Y": "triangle", "LB": "l1", "RB": "r1",
                   "LT": "l2", "RT": "r2", "BACK": "create", "START": "options", "GUIDE": "ps",
                   "LS": "l3", "RS": "r3", "DPAD_UP": "dpad_up", "DPAD_DOWN": "dpad_down",
                   "DPAD_LEFT": "dpad_left", "DPAD_RIGHT": "dpad_right", "TOUCHPAD": "touchpad"}
TARGET_FOR_SLOT = {v: k for k, v in SLOT_FOR_TARGET.items()}


def vpad_mode_changed(ctx):
    ctx.engine.set_vpad_override(None)


class StatTile(QWidget):
    def __init__(self, caption, glyph):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(icon_label(glyph, 9.5, theme.TEXT_3))
        top.addWidget(label(i18n.upper(caption), "statLabel"))
        top.addStretch(1)
        lay.addLayout(top)
        val_row = QHBoxLayout()
        val_row.setSpacing(8)
        self.value = label("—", "statValue")
        val_row.addWidget(self.value)
        self.extra = QHBoxLayout()
        val_row.addLayout(self.extra)
        val_row.addStretch(1)
        lay.addLayout(val_row)
        self.sub = label("", "muted")
        lay.addWidget(self.sub)

    def set(self, value, sub=""):
        if self.value.text() != value:
            self.value.setText(value)
        if self.sub.text() != sub:
            self.sub.setText(sub)


# ============================================================================ overview

class OverviewPage(Page):
    title = N_("Overzicht")
    subtitle = N_("Je controller, het actieve profiel en de snelle instellingen in één blik.")

    def __init__(self, ctx):
        super().__init__(ctx)
        self._tick = 0
        self.banner = Banner()
        self.banner.hide()
        self.layout_.addWidget(self.banner)

        # ---- controller card with its own header: model name, connection, power button
        ctrl_card = Card(padding=16, spacing=8)
        head = QHBoxLayout()
        head.setSpacing(10)
        self.model_title = label(t("Geen controller"), "cardTitle")
        self.conn_pill = Pill("", "neutral")
        self.conn_pill.hide()
        self.power_btn = button(t("Uitzetten"), Icon.POWER, "ghost",
                                tooltip=t("Zet een Bluetooth-controller uit (spaart de batterij)"))
        self.power_btn.clicked.connect(self._power_off)
        self.power_btn.hide()
        head.addWidget(self.model_title)
        head.addWidget(self.conn_pill)
        head.addStretch(1)
        head.addWidget(self.power_btn)
        ctrl_card.add(head)
        self.view = PadDrawing("dualsense")
        self.view.setMinimumHeight(310)
        ctrl_card.add(self.view, 1)

        # ---- status tiles
        status = Card(padding=18, spacing=16)
        grid = QGridLayout()
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(18)
        self.t_batt = StatTile(t("Batterij"), Icon.BATTERY)
        self.batt_glyph = BatteryGlyph()
        self.t_batt.extra.addWidget(self.batt_glyph, 0, Qt.AlignVCenter)
        self.t_conn = StatTile(t("Verbinding"), Icon.LINK)
        self.t_rate = StatTile(t("Pollingrate"), Icon.SPEED)
        self.t_out = StatTile(t("Games zien"), Icon.GAMEPAD)
        for i, tile in enumerate((self.t_batt, self.t_conn, self.t_rate, self.t_out)):
            grid.addWidget(tile, i // 2, i % 2)
        status.add(grid)

        # ---- virtual controller
        self.vpad_pill = Pill("", "neutral")
        vcard = Card(t("Virtuele controller"), None, Icon.GAMEPAD, trailing=self.vpad_pill)
        self.vpad_text = label("", "muted", wrap=True)
        vcard.add(self.vpad_text)
        vb = QHBoxLayout()
        vb.setSpacing(8)
        self.vpad_btn = button(t("Nu verbinden"), Icon.LINK, "primary")
        self.vpad_btn.clicked.connect(self._toggle_vpad)
        self.vpad_auto = button(t("Automatisch"), Icon.REFRESH, "ghost")
        self.vpad_auto.clicked.connect(lambda: self.ctx.engine.set_vpad_override(None))
        vb.addWidget(self.vpad_btn)
        vb.addWidget(self.vpad_auto)
        vb.addStretch(1)
        vcard.add(vb)

        # ---- profile
        self.profile_combo = Combo(min_width=190)
        self.profile_combo.changed.connect(self._pick_profile)
        prof = Card(t("Actief profiel"), None, Icon.LIBRARY, trailing=self.profile_combo)
        self.profile_info = label("", "muted", wrap=True)
        prof.add(self.profile_info)

        right = QVBoxLayout()
        right.setSpacing(16)
        right.addWidget(status)
        right.addWidget(vcard)
        right.addWidget(prof)
        right.addStretch(1)
        self.row(ctrl_card, right, stretches=[3, 2])

        # ---- quick settings
        quick = Card(t("Snelle instellingen"), t("Gelden voor het actieve profiel."), Icon.BOLT)
        quick.add(SettingRow(t("Games zien de controller als"), t("DualShock 4 voor games die PlayStation-knoppen "
                             "tonen. Uit = geen virtuele controller."),
                             ctx.bind(Segmented(EMULATION_OPTIONS), "emulation")))
        quick.add(SettingRow(t("Virtuele controller verbinden"), t("Tijdens games: pas als een game op de voorgrond "
                             "staat, zodat Steam en Windows niet meteen een nieuwe controller zien."),
                             ctx.bind_setting(Segmented(VPAD_MODES, compact=True), "vpad_mode",
                                              after=lambda _v: vpad_mode_changed(ctx))))
        quick.add(divider())
        quick.add(SettingRow(t("Gyro richten"), t("Richt door de controller te bewegen."),
                             ctx.bind(Toggle(), "gyro.enabled"), Icon.ROTATE))
        quick.add(SettingRow(t("Touchpad als muis"), t("Bedien Windows met het touchpad."),
                             ctx.bind(Toggle(), "touchpad.mouse"), Icon.TOUCH))
        quick.add(SettingRow(t("Geluid naar haptiek"), t("Voel het geluid van games en muziek in je handen."),
                             ctx.bind(Toggle(), "haptics.enabled"), Icon.VIBRATE))
        self.layout_.addWidget(quick)

        ctx.profiles_changed.connect(self._fill_profiles)
        ctx.profile_switched.connect(lambda *_: self._fill_profiles())
        ctx.edited.connect(lambda path: path == "games" and self._fill_profiles())
        self._fill_profiles()

    # ------------------------------------------------------------------ actions
    def _fill_profiles(self):
        c = self.profile_combo
        c.blockSignals(True)
        c.clear()
        for p in self.ctx.engine.profiles:
            c.addItem(profiles.display_name(p["name"]), p["name"])
        c.setValue(self.ctx.profile["name"])
        c.blockSignals(False)
        games = self.ctx.profile["games"]
        auto = self.ctx.engine.settings.get("auto_switch", True)
        parts = []
        if games:
            shown = ", ".join(games[:3])
            parts.append(t("Wordt automatisch actief bij {games} en {more} meer.", games=shown, more=len(games) - 3)
                         if len(games) > 3 else t("Wordt automatisch actief bij {games}.", games=shown))
        parts.append(t("Automatisch wisselen per game staat aan.") if auto else
                     t("Automatisch wisselen per game staat uit."))
        self.profile_info.setText(" ".join(parts))

    def _pick_profile(self, name):
        if name:
            self.ctx.engine.switch_profile(name, manual=True)

    def _toggle_vpad(self):
        e = self.ctx.engine
        e.set_vpad_override(not e.vpad_wanted)

    def _power_off(self):
        rt = self.ctx.pad()
        if rt and not self.ctx.engine.power_off(rt):
            self.ctx.toast.emit(t("Uitzetten lukte niet"), Icon.WARNING)

    # ------------------------------------------------------------------ live
    def on_frame(self, rt):
        if rt and rt.kind != self.view.model:
            self.view.set_model(rt.kind)
        self.view.set_data(rt.dev.state if rt else None, bool(rt), rt.dev.output.led if rt else None)
        self.view.advance()
        self._tick += 1
        if self._tick % 6:
            return
        e = self.ctx.engine
        p = self.ctx.profile
        if rt:
            s = rt.dev.state
            self.model_title.setText(rt.dev.model)
            self.conn_pill.set(rt.dev.connection, "info")
            self.conn_pill.show()
            self.power_btn.setVisible(bool(rt.dev.bluetooth and rt.dev.mac))
            self.t_batt.set(f"{s.battery}%" if s.charging != "wired" else t("Kabel"), t(CHARGE_TEXT.get(s.charging, "")))
            self.batt_glyph.set(s.battery, s.charging == "charging")
            self.t_conn.set(rt.dev.connection, rt.dev.mac or rt.dev.model)
            hz = rt.dev.reports_per_sec
            self.t_rate.set(f"{hz:.0f} Hz" if hz else "—", t("{ms} ms per melding", ms=f"{1000 / hz:.2f}") if hz else "")
        else:
            self.model_title.setText(t("Geen controller"))
            self.conn_pill.hide()
            self.power_btn.hide()
            for tile in (self.t_batt, self.t_conn, self.t_rate):
                tile.set("—", "")
            self.batt_glyph.set(0, False)

        # virtual controller state
        emu = p["emulation"]
        connected = e.vpad_wanted and emu != "off"
        mode = e.settings.get("vpad_mode", "games")
        if emu == "off":
            self.t_out.set(t("Echte controller"), t("Geen virtuele controller"))
            self.vpad_pill.set(t("Uit in dit profiel"), "neutral")
            self.vpad_text.setText(t("Dit profiel maakt geen virtuele controller. Games zien alleen je echte "
                                     "controller; knoppen naar toetsen, gyro en touchpad werken wel."))
        elif connected:
            ok = any(r.vpad for r in e.pads.values())
            self.t_out.set(t(EMULATION_NAMES[emu]), t("Verbonden") if ok else (t("Wacht op controller") if not rt
                                                                         else t("Kan niet starten")))
            self.vpad_pill.set(t("Verbonden"), "good")
            self.vpad_text.setText(t("Games zien nu een {name}-controller.", name=t(EMULATION_NAMES[emu])))
        else:
            self.t_out.set(t(EMULATION_NAMES[emu]), t("Nog niet verbonden"))
            self.vpad_pill.set(t("Wacht") if mode == "games" else t("Losgekoppeld"), "neutral")
            self.vpad_text.setText(
                t("Wordt pas verbonden als een game op de voorgrond staat (volledig scherm, of gekoppeld aan een "
                "profiel). Zo ziet Steam niet meteen een extra controller.") if mode == "games" and
                e.vpad_override is None else t("Klik op Nu verbinden zodra je gaat spelen."))
        self.vpad_btn.setText(t("Loskoppelen") if connected else t("Nu verbinden"))
        self.vpad_btn.setObjectName("" if connected else "primary")
        self.vpad_btn.style().unpolish(self.vpad_btn)
        self.vpad_btn.style().polish(self.vpad_btn)
        self.vpad_btn.setEnabled(emu != "off")
        self.vpad_auto.setVisible(e.vpad_override is not None and mode != "manual")
        self._update_banner(rt)

    def _update_banner(self, rt):
        e = self.ctx.engine
        if e.hid_error:
            self.banner.show_message(e.hid_error, "bad")
        elif self.ctx.conflicts:
            names = " en ".join(self.ctx.conflicts)
            self.banner.show_message(
                t("{names} draait ook. Twee programma's tegelijk geven dubbele invoer en wisselende lampjes.",
                  names=names),
                "warn", t("{name} afsluiten", name=self.ctx.conflicts[0]), self._close_conflict)
        elif rt is None:
            self.banner.show_message(t("Sluit je controller aan met een USB-kabel of koppel hem via Bluetooth. "
                                     "DualSense, DualShock 4 en Xbox-controllers worden herkend."), "info")
        elif rt.vpad_error and self.ctx.profile["emulation"] != "off" and e.vpad_wanted:
            self.banner.show_message(t("De virtuele controller start niet. Waarschijnlijk ontbreekt ViGEmBus."),
                                     "warn", t("Naar installatie"), lambda: self.ctx.navigate.emit("settings"))
        else:
            self.banner.hide()

    def _close_conflict(self):
        exe = {"DS4Windows": "DS4Windows.exe", "DSX": "DSX.exe", "DualSenseX": "DualSenseX.exe"}
        name = self.ctx.conflicts[0]
        winutil.stop_process(exe.get(name, name + ".exe"))
        self.ctx.conflicts = self.ctx.conflicts[1:]
        self.ctx.toast.emit(t("{name} is afgesloten", name=name), Icon.CHECK)


# ============================================================================ button mapping

def target_combo(emulation):
    c = Combo(min_width=230)
    c.addItem(profiles.target_label("none"), "none")
    groups = [(t("Controller"), profiles.PAD_TARGETS), (t("Muis"), profiles.MOUSE_TARGETS),
              (t("Toetsenbord"), profiles.KEY_TARGETS), (t("Speciaal"), profiles.ACTION_TARGETS)]
    if emulation == "off":
        groups = groups[1:]
    for group, targets in groups:
        c.add_header(i18n.upper(group))
        for target in targets:
            c.addItem(profiles.target_label_for(target, emulation), target)
    return c


class ButtonsPage(Page):
    title = N_("Knoppen")
    subtitle = (N_("Klik links op een knop van je controller en daarna rechts op de knop die de game moet krijgen. "
                "Of kies een toets, muisknop of speciale actie."))

    def __init__(self, ctx):
        super().__init__(ctx)
        self.selected = "cross"
        self.input_model = "dualsense"

        reset_all = button(t("Alles standaard"), Icon.REFRESH)
        reset_all.clicked.connect(self._reset_all)
        card = Card(t("Knoppen indelen"), None, Icon.GAMEPAD, trailing=reset_all)
        draw_row = QHBoxLayout()
        draw_row.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(6)
        lh = QHBoxLayout()
        self.in_title = label(t("Jouw controller"), "rowTitle")
        lh.addWidget(self.in_title)
        lh.addStretch(1)
        self.model_pick = Segmented([("dualsense", t("DualSense")), ("ds4", t("DualShock 4")), ("xbox", t("Xbox"))],
                                    compact=True)
        self.model_pick.setValue("dualsense")
        self.model_pick.changed.connect(self._pick_model)
        lh.addWidget(self.model_pick)
        left.addLayout(lh)
        self.in_draw = PadDrawing("dualsense", interactive=True)
        self.in_draw.dim_message = ""
        self.in_draw.setMinimumHeight(270)
        self.in_draw.tooltip_fn = self._in_tooltip
        self.in_draw.clicked.connect(self._select)
        left.addWidget(self.in_draw, 1)

        right = QVBoxLayout()
        right.setSpacing(6)
        self.out_title = label("", "rowTitle")
        right.addWidget(self.out_title)
        self.out_draw = PadDrawing("xbox", interactive=True)
        self.out_draw.dim_message = ""
        self.out_draw.setMinimumHeight(270)
        self.out_draw.tooltip_fn = self._out_tooltip
        self.out_draw.clicked.connect(self._assign_slot)
        self.out_off = label(t("Dit profiel maakt geen virtuele controller. Kies hieronder een toets, muisknop "
                             "of speciale actie."), "muted", wrap=True)
        self.out_off.setAlignment(Qt.AlignCenter)
        right.addWidget(self.out_draw, 1)
        right.addWidget(self.out_off, 1)

        draw_row.addLayout(left, 1)
        draw_row.addLayout(right, 1)
        card.add(draw_row)
        card.add(divider())

        # ---- selected button editor
        ed = QHBoxLayout()
        ed.setSpacing(12)
        self.sel_label = label("", "cardTitle")
        self.sel_label.setMinimumWidth(150)
        ed.addWidget(self.sel_label)
        ed.addWidget(label("→", "muted"))
        self.sel_combo = target_combo("xbox360")
        self.sel_combo.changed.connect(self._combo_assign)
        ed.addWidget(self.sel_combo)
        sel_reset = button(t("Standaard"), Icon.REFRESH, "ghost")
        sel_reset.clicked.connect(self._reset_selected)
        ed.addWidget(sel_reset)
        ed.addStretch(1)
        card.add(ed)
        self.hint = label("", "muted", wrap=True)
        card.add(self.hint)
        self.layout_.addWidget(card)

        # ---- all buttons as a list
        self.list_card = Card(t("Alle knoppen"), t("Oranje stip = afwijkend van standaard."), Icon.APPS)
        self.grid_holder = QWidget()
        self.grid = QGridLayout(self.grid_holder)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(24)
        self.grid.setVerticalSpacing(6)
        self.list_card.add(self.grid_holder)
        self.layout_.addWidget(self.list_card)
        self.combos = {}
        self._emulation = None
        self._rebuild()
        ctx.edited.connect(self._on_edited)

    # ------------------------------------------------------------------ building
    def _rebuild(self):
        """(Re)create the drawings and list for the current input model and emulation."""
        emu = self.ctx.profile["emulation"]
        self._emulation = emu
        self.in_draw.set_model(self.input_model)
        self.in_title.setText(t("Jouw controller · {name}", name=t(MODEL_NAMES[self.input_model])))
        if emu == "off":
            self.out_draw.hide()
            self.out_off.show()
            self.out_title.setText(t("Wat games zien · niets (emulatie uit)"))
        else:
            self.out_draw.set_model("xbox" if emu == "xbox360" else "ds4")
            self.out_draw.show()
            self.out_off.hide()
            self.out_title.setText(t("Wat games zien · {name}", name="Xbox 360" if emu == "xbox360" else "DualShock 4"))
        # editor combo for the current emulation
        old = self.sel_combo
        self.sel_combo = target_combo(emu)
        self.sel_combo.changed.connect(self._combo_assign)
        old.parentWidget().layout().replaceWidget(old, self.sel_combo)
        old.deleteLater()
        # list
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.combos = {}
        self.names = {}
        keys = MODEL_BUTTONS[self.input_model]
        half = (len(keys) + 1) // 2
        for i, b in enumerate(keys):
            col, r = (0, i) if i < half else (1, i - half)
            name = label(button_label(self.input_model, b), "rowTitle")
            self.names[b] = name
            combo = target_combo(emu)
            combo.setValue(self.ctx.get(f"mapping.{b}"))
            combo.changed.connect(lambda v, k=b: self._assign(k, v))
            self.combos[b] = combo
            self.grid.addWidget(name, r, col * 2)
            self.grid.addWidget(combo, r, col * 2 + 1)
        self.grid.setColumnStretch(1, 1)
        self.grid.setColumnStretch(3, 1)
        if self.selected not in keys:
            self.selected = keys[0]
        self._refresh()

    def _refresh(self):
        mapping = self.ctx.profile["mapping"]
        changed = {k for k, v in mapping.items() if v != profiles.DEFAULT_MAPPING.get(k)}
        self.in_draw.marked = changed & set(MODEL_BUTTONS[self.input_model])
        self.in_draw.selected = self.selected
        target = mapping.get(self.selected, "none")
        self.out_draw.selected = SLOT_FOR_TARGET.get(target)
        self.in_draw.update()
        self.out_draw.update()
        self.sel_label.setText(button_label(self.input_model, self.selected))
        self.sel_combo.setValue(target)
        for b, combo in self.combos.items():
            combo.setValue(mapping.get(b, "none"))
            self.names[b].setText(button_label(self.input_model, b) + ("  •" if b in changed else ""))
            self.names[b].setStyleSheet(f"color: {theme.WARN};" if b in changed else "")
        group = profiles.target_group(target)
        if self._emulation == "off" or group in ("Muis", "Toetsenbord", "Speciaal"):
            self.hint.setText(t("Klik rechts op een knop om hem te koppelen, of kies hierboven een toets, "
                              "muisknop of speciale actie.") if self._emulation != "off" else "")
        else:
            self.hint.setText(t("Klik rechts op een andere knop om te wisselen. Hover over een knop om te zien "
                              "wat hij doet."))

    # ------------------------------------------------------------------ interaction
    def _pick_model(self, model):
        self.input_model = model
        self._rebuild()

    def _select(self, key):
        self.selected = key
        self._refresh()

    def _assign(self, source, target):
        if target is None:
            return
        self.ctx.set(f"mapping.{source}", target)
        self._refresh()

    def _assign_slot(self, slot):
        target = TARGET_FOR_SLOT.get(slot)
        if target:
            self._assign(self.selected, target)
            self.ctx.toast.emit(f"{button_label(self.input_model, self.selected)} → "
                                f"{profiles.target_label_for(target, self._emulation)}", Icon.CHECK)  # names only

    def _combo_assign(self, target):
        self._assign(self.selected, target)

    def _reset_selected(self):
        self._assign(self.selected, profiles.DEFAULT_MAPPING[self.selected])

    def _reset_all(self):
        for b, target in profiles.DEFAULT_MAPPING.items():
            self.ctx.profile["mapping"][b] = target
        self.ctx.touch("mapping")
        self._refresh()
        self.ctx.toast.emit(t("Standaardindeling hersteld"), Icon.CHECK)

    def _on_edited(self, path):
        if path == "emulation":
            self._rebuild()

    def on_profile_loaded(self):
        self._rebuild()

    # ------------------------------------------------------------------ tooltips
    def _in_tooltip(self, key):
        target = self.ctx.profile["mapping"].get(key, "none")
        return (f"<b>{button_label(self.input_model, key)}</b> → "
                f"{profiles.target_label_for(target, self._emulation)}<br><span style='color:{theme.TEXT_3}'>"
                + t("Klik om te wijzigen") + "</span>")

    def _out_tooltip(self, slot):
        target = TARGET_FOR_SLOT.get(slot, "")
        sel = button_label(self.input_model, self.selected)
        return (f"<b>{profiles.target_label_for(target, self._emulation)}</b><br>"
                f"<span style='color:{theme.TEXT_3}'>" + t("Klik om {button} hieraan te koppelen", button=sel)
                + "</span>")

    # ------------------------------------------------------------------ live
    def on_frame(self, rt):
        if rt and rt.kind != self.input_model and self.model_pick.value() != rt.kind:
            self.model_pick.setValue(rt.kind)
            self._pick_model(rt.kind)
        self.model_pick.setVisible(rt is None)
        self.in_draw.set_data(rt.dev.state if rt else None, bool(rt), rt.dev.output.led if rt else None)
        self.in_draw.advance()
        live = {SLOT_FOR_TARGET[t] for t in (rt.frame.buttons if rt else ()) if t in SLOT_FOR_TARGET}
        if rt:
            if rt.frame.lt > 0.05:
                live.add("l2")
            if rt.frame.rt > 0.05:
                live.add("r2")
        self.out_draw.live_keys = live
        self.out_draw.set_data(None, True)
        self.out_draw.advance()


# ============================================================================ sticks

class SticksPage(Page):
    title = N_("Sticks en triggers")
    subtitle = N_("Dode zones, gevoeligheid en hoe snel de sticks reageren. Beweeg de sticks om het effect te zien.")

    def __init__(self, ctx):
        super().__init__(ctx)
        self.previews = {}
        cards = []
        for side, title in (("left_stick", t("Linker stick")), ("right_stick", t("Rechter stick"))):
            preview = StickPreview()
            self.previews[side] = preview
            card = Card(title, t("Holle cirkel = jouw stick, gevulde = wat de game krijgt."), Icon.TARGET)
            body = QHBoxLayout()
            body.setSpacing(20)
            body.addWidget(preview, 0, Qt.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(10)
            col.addWidget(ctx.bind(SliderRow(t("Dode zone"), 0, 40, "{:.0f}%",
                                             desc=t("Negeert kleine bewegingen rond het midden (drift).")),
                                   f"{side}.deadzone"))
            col.addWidget(ctx.bind(SliderRow(t("Buitenrand"), 0, 20, "{:.0f}%",
                                             desc=t("Bereik 100% al vóór de rand.")), f"{side}.outer"))
            col.addWidget(ctx.bind(SliderRow(t("Anti-dode zone"), 0, 40, "{:.0f}%",
                                             desc=t("Begin boven de dode zone van de game zelf.")),
                                   f"{side}.anti_deadzone"))
            body.addLayout(col, 1)
            card.add(body)
            curve = ctx.bind(Segmented(list(profiles.CURVE_LABELS.items()), compact=True), f"{side}.curve")
            card.add(SettingRow(t("Reactiecurve"), t("Precies = fijner richten, Snel = sneller op volle snelheid."), curve))
            card.add(SettingRow(t("Y-as omkeren"), None, ctx.bind(Toggle(), f"{side}.invert_y")))
            cards.append(card)
        self.row(*cards)

        trig = Card(t("Triggers (L2 / R2)"), t("Wanneer een trigger begint te tellen en wanneer hij als volledig "
                    "ingedrukt geldt."), Icon.SLIDERS)
        cols = QHBoxLayout()
        cols.setSpacing(28)
        left = QVBoxLayout()
        left.addWidget(ctx.bind(SliderRow(t("Dode zone"), 0, 30, "{:.0f}%"), "trigger_deadzone"))
        left.addWidget(ctx.bind(SliderRow(t("Volledig bij"), 50, 100, "{:.0f}%",
                                          desc=t("Lager = minder ver indrukken voor 100%.")), "trigger_max"))
        cols.addLayout(left, 1)
        meters = QVBoxLayout()
        meters.setSpacing(8)
        self.meters = {}
        for key, name in (("l2", t("L2 naar game")), ("r2", t("R2 naar game"))):
            meters.addWidget(label(name, "rowDesc"))
            m = LevelMeter(height=8)
            self.meters[key] = m
            meters.addWidget(m)
        meters.addStretch(1)
        cols.addLayout(meters, 1)
        trig.add(cols)
        self.layout_.addWidget(trig)

    def on_frame(self, rt):
        p = self.ctx.profile
        s = rt.dev.state if rt else None
        for side, (xk, yk) in (("left_stick", ("lx", "ly")), ("right_stick", ("rx", "ry"))):
            cfg = p[side]
            if s:
                x, y = getattr(s, xk), getattr(s, yk)
                raw = (norm_axis(x), norm_axis(y) * (-1 if cfg["invert_y"] else 1))
                out = shape_stick(x, y, cfg)
            else:
                raw, out = (0.0, 0.0), (0.0, 0.0)
            self.previews[side].set_values(raw, out, cfg["deadzone"] / 100, cfg["outer"] / 100)
        for key in ("l2", "r2"):
            v = shape_trigger(getattr(s, key), p["trigger_deadzone"], p["trigger_max"]) if s else 0.0
            self.meters[key].set_level(v)
