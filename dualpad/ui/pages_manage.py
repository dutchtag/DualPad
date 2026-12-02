"""Profiles and settings/installation pages."""

import os
import sys
import threading

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QInputDialog, QListWidget, QListWidgetItem, QMenu,
                               QMessageBox, QPlainTextEdit, QVBoxLayout)

from .. import __version__
from ..core import i18n, profiles, setup_tools, winutil
from . import theme
from .page import Page
from .theme import Icon
from .widgets import Card, Combo, Pill, Segmented, SettingRow, Toggle, button, divider, label
from ..core.i18n import N_, t


def ask_text(parent, title, prompt, text=""):
    dlg = QInputDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLabelText(prompt)
    dlg.setTextValue(text)
    dlg.setOkButtonText("OK")
    dlg.setCancelButtonText(t("Annuleren"))
    dlg.resize(380, dlg.sizeHint().height())
    if dlg.exec():
        return dlg.textValue().strip()
    return None


def confirm(parent, title, text, ok=None, danger=False):
    ok = ok or t("Doorgaan")
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    yes = box.addButton(ok, QMessageBox.AcceptRole)
    box.addButton(t("Annuleren"), QMessageBox.RejectRole)
    if danger:
        yes.setObjectName("danger")
    box.exec()
    return box.clickedButton() is yes


class SettingToggle(Toggle):
    """Toggle bound to an app setting instead of a profile key."""

    def __init__(self, ctx, key):
        super().__init__(ctx.engine.settings.get(key, False))
        self.changed.connect(lambda v: (ctx.engine.settings.__setitem__(key, v), ctx.engine.save_settings()))


# ============================================================================ profiles

class ProfilesPage(Page):
    title = N_("Profielen")
    subtitle = (N_("Een profiel bewaart al je instellingen. Koppel games aan een profiel en DualPad wisselt "
                "vanzelf als je de game start."))

    def __init__(self, ctx):
        super().__init__(ctx)
        # ---- list
        left = Card(t("Je profielen"), t("Klik op een profiel om het te gebruiken en te bewerken."), Icon.LIBRARY)
        self.list = QListWidget()
        self.list.setMinimumHeight(260)
        self.list.itemClicked.connect(self._picked)
        left.add(self.list, 1)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        for text, glyph, fn, kind in ((t("Nieuw"), Icon.ADD, self._new, "primary"),
                                      (t("Dupliceren"), Icon.COPY, self._duplicate, None),
                                      (t("Hernoemen"), Icon.EDIT, self._rename, None)):
            b = button(text, glyph, kind)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch(1)
        self.del_btn = button(t("Verwijderen"), Icon.DELETE, "danger")
        self.del_btn.clicked.connect(self._delete)
        bar.addWidget(self.del_btn)
        left.add(bar)
        bar2 = QHBoxLayout()
        bar2.setSpacing(8)
        imp = button(t("Importeren"), Icon.IMPORT, "ghost")
        imp.clicked.connect(self._import)
        exp = button(t("Exporteren"), Icon.EXPORT, "ghost")
        exp.clicked.connect(self._export)
        bar2.addWidget(imp)
        bar2.addWidget(exp)
        bar2.addStretch(1)
        left.add(bar2)

        # ---- games
        add = button(t("Game toevoegen"), Icon.ADD)
        add.clicked.connect(self._add_game_menu)
        self.add_btn = add
        right = Card(t("Games bij dit profiel"), None, Icon.GAMEPAD, trailing=add)
        self.games_hint = label("", "muted", wrap=True)
        right.add(self.games_hint)
        self.games = QListWidget()
        self.games.setMinimumHeight(170)
        right.add(self.games, 1)
        rem = button(t("Geselecteerde verwijderen"), Icon.DELETE, "ghost")
        rem.clicked.connect(self._remove_game)
        right.add(rem)
        right.add(divider())
        right.add(SettingRow(t("Automatisch wisselen per game"), t("Terug naar je gekozen profiel als de game sluit."),
                             SettingToggle(ctx, "auto_switch")))
        right.add(SettingRow(t("Melding bij wisselen"), None, SettingToggle(ctx, "notify_switch")))
        self.fg = label("", "muted")
        right.add(self.fg)
        self.row(left, right)

        ctx.profiles_changed.connect(self.refresh)
        ctx.profile_switched.connect(lambda *_: self.refresh())
        ctx.foreground.connect(lambda exe: self.fg.setText(t("Nu op de voorgrond: {exe}", exe=exe or "—")))
        self.refresh()

    # ------------------------------------------------------------------ list
    def refresh(self):
        self.list.clear()
        cur = self.ctx.profile
        for p in self.ctx.engine.profiles:
            n = len(p["games"])
            text = profiles.display_name(p["name"]) + ("   ·   " + (t("1 game") if n == 1 else t("{n} games", n=n)) if n else "")
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, p["name"])
            if p is cur:
                f = theme.font(10, 600)
                it.setFont(f)
            self.list.addItem(it)
            if p is cur:
                it.setSelected(True)
                self.list.setCurrentItem(it)
        self.del_btn.setEnabled(cur["name"] != profiles.DEFAULT_NAME)
        self.games.clear()
        for g in cur["games"]:
            self.games.addItem(QListWidgetItem(g))
        self.games_hint.setText(
            t("Als een van deze programma's op de voorgrond staat, wordt '{name}' actief.",
              name=profiles.display_name(cur["name"]))
            if cur["games"] else
            t("Nog geen games. Voeg er een toe om '{name}' automatisch te laten starten.",
              name=profiles.display_name(cur["name"])))

    def _picked(self, item):
        self.ctx.flush()
        self.ctx.engine.switch_profile(item.data(Qt.UserRole), manual=True)

    def _unique_name(self, prompt, start=""):
        name = ask_text(self, t("Profiel"), prompt, start)
        if not name:
            return None
        taken = {n.lower() for p in self.ctx.engine.profiles for n in (p["name"], profiles.display_name(p["name"]))}
        if name.lower() in taken:
            QMessageBox.warning(self, t("Profiel"), t("Er bestaat al een profiel met die naam."))
            return None
        return name

    def _new(self):
        name = self._unique_name(t("Naam van het nieuwe profiel:"))
        if name:
            self.ctx.flush()
            p = self.ctx.engine.create_profile(name)
            self.ctx.engine.switch_profile(p["name"])
            self.ctx.toast.emit(t("Profiel '{name}' gemaakt", name=name), Icon.CHECK)

    def _duplicate(self):
        self.ctx.flush()
        name = self._unique_name(t("Naam van de kopie:"), profiles.display_name(self.ctx.profile["name"]) + t(" (kopie)"))
        if name:
            p = self.ctx.engine.create_profile(name, copy_from=self.ctx.profile)
            self.ctx.engine.switch_profile(p["name"])
            self.ctx.toast.emit(t("Kopie '{name}' gemaakt", name=name), Icon.CHECK)

    def _rename(self):
        cur = self.ctx.profile
        if cur["name"] == profiles.DEFAULT_NAME:
            QMessageBox.information(self, t("Profiel"), t("Het standaardprofiel kun je niet hernoemen. "
                                    "Maak een kopie als je een eigen versie wilt."))
            return
        name = self._unique_name(t("Nieuwe naam:"), cur["name"])
        if name:
            self.ctx.flush()
            self.ctx.engine.rename_profile(cur, name)

    def _delete(self):
        cur = self.ctx.profile
        if confirm(self, t("Profiel verwijderen"),
                   t("Profiel '{name}' verwijderen? Dit kan niet ongedaan worden gemaakt.", name=cur["name"]),
                   t("Verwijderen"), danger=True):
            self.ctx.flush()
            self.ctx.engine.delete_profile(cur)

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(self, t("Profiel importeren"), "", "DualPad-profiel (*.json)")
        if path:
            try:
                p = self.ctx.engine.import_profile(path)
                self.ctx.toast.emit(t("'{name}' geïmporteerd", name=p["name"]), Icon.CHECK)
            except Exception as e:
                QMessageBox.warning(self, t("Importeren"), t("Dit bestand kon niet worden gelezen.") + f"\n\n{e}")

    def _export(self):
        self.ctx.flush()
        cur = self.ctx.profile
        path, _ = QFileDialog.getSaveFileName(self, t("Profiel exporteren"), f"{cur['name']}.json",
                                              "DualPad-profiel (*.json)")
        if path:
            profiles.export_profile(cur, path)
            self.ctx.toast.emit(t("Profiel geëxporteerd"), Icon.CHECK)

    # ------------------------------------------------------------------ games
    def _add_game_menu(self):
        menu = QMenu(self)
        apps = winutil.windowed_apps()
        if apps:
            head = menu.addAction(t("Open programma's"))
            head.setEnabled(False)
            for exe, title in apps[:20]:
                short = title if len(title) <= 42 else title[:40] + "…"
                menu.addAction(f"{short}   ({exe})", lambda e=exe: self._add_game(e))
            menu.addSeparator()
        menu.addAction(t("Bladeren naar een .exe-bestand…"), self._browse_game)
        menu.exec(self.add_btn.mapToGlobal(self.add_btn.rect().bottomLeft()))

    def _browse_game(self):
        path, _ = QFileDialog.getOpenFileName(self, t("Game kiezen"), "", "Programma's (*.exe)")
        if path:
            self._add_game(os.path.basename(path))

    def _add_game(self, exe):
        exe = exe.lower()
        owner = next((p for p in self.ctx.engine.profiles if exe in p["games"]), None)
        if owner is self.ctx.profile:
            return
        if owner is not None:
            if not confirm(self, t("Game toevoegen"),
                       t("{exe} hoort nu bij '{owner}'. Verplaatsen naar '{target}'?", exe=exe, owner=profiles.display_name(owner["name"]),
                         target=profiles.display_name(self.ctx.profile["name"])), t("Verplaatsen")):
                return
            owner["games"].remove(exe)
            profiles.save_profile(owner)
        self.ctx.profile["games"] = sorted(set(self.ctx.profile["games"]) | {exe})
        self.ctx.touch("games")
        self.refresh()
        self.ctx.profiles_changed.emit()

    def _remove_game(self):
        for it in self.games.selectedItems():
            if it.text() in self.ctx.profile["games"]:
                self.ctx.profile["games"].remove(it.text())
        self.ctx.touch("games")
        self.refresh()


# ============================================================================ settings / installation

class _Bridge(QObject):
    log = Signal(str)
    done = Signal()


class SettingsPage(Page):
    title = N_("Instellingen")
    subtitle = N_("Opstarten, drivers en hulpmiddelen.")

    def __init__(self, ctx):
        super().__init__(ctx)
        self.bridge = _Bridge()
        self.bridge.log.connect(self._log)
        self.bridge.done.connect(self.refresh_status)
        self._busy = False

        lang = Card(t("Taal"), t("De taal van DualPad. Het venster wordt meteen in de nieuwe taal opnieuw opgebouwd."),
                    Icon.GLOBE)
        self.lang = Segmented([(code, name) for code, name in i18n.LANGUAGES.items()])
        self.lang.setValue(i18n.language())
        self.lang.changed.connect(self._set_language)
        lang.add(self.lang)
        self.layout_.addWidget(lang)

        general = Card(t("Algemeen"), None, Icon.SETTINGS)
        self.autostart = Toggle(winutil.autostart_enabled())
        self.autostart.changed.connect(self._set_autostart)
        general.add(SettingRow(t("Starten met Windows"), t("DualPad start op de achtergrond als je inlogt."),
                               self.autostart))
        general.add(SettingRow(t("Geminimaliseerd starten"), t("Alleen het icoon in het systeemvak."),
                               SettingToggle(ctx, "start_minimized")))
        general.add(SettingRow(t("Sluiten naar systeemvak"), t("Het kruisje verbergt het venster; DualPad blijft werken."),
                               SettingToggle(ctx, "close_to_tray")))
        self.layout_.addWidget(general)

        from .pages_controller import VPAD_MODES, vpad_mode_changed
        games = Card(t("Games en controllers"), None, Icon.GAMEPAD)
        games.add(SettingRow(
            t("Virtuele controller verbinden"),
            t("Tijdens games: pas als een game op de voorgrond staat (volledig scherm of gekoppeld aan een profiel). "
            "Zo zien Steam en Windows niet meteen een extra controller als DualPad start."),
            ctx.bind_setting(Segmented(VPAD_MODES, compact=True), "vpad_mode",
                             after=lambda _v: vpad_mode_changed(ctx))))
        games.add(SettingRow(t("Blijf verbonden na de game"), t("Hoe lang na het verlaten van een game (bijv. alt-tab)."),
                             ctx.bind_setting(Combo([(30, t("30 seconden")), (60, t("1 minuut")), (180, t("3 minuten")),
                                                     (600, t("10 minuten"))], min_width=150), "vpad_linger")))
        games.add(divider())
        games.add(SettingRow(t("DualShock 4 (PS4) herkennen"), None, SettingToggle(ctx, "ps4_input")))
        games.add(SettingRow(t("Xbox-controllers herkennen"), t("Voor knoppen naar toetsen en profielen. Een Xbox-controller "
                             "van DS4Windows wordt dan ook gezien als Xbox-controller."),
                             SettingToggle(ctx, "xbox_input")))
        self.layout_.addWidget(games)

        notes = Card(t("Meldingen en batterij"), None, Icon.BATTERY)
        notes.add(SettingRow(t("Melding bij verbinden en loskoppelen"), None, SettingToggle(ctx, "notify_connect")))
        notes.add(SettingRow(t("Waarschuwing bij bijna lege batterij"), t("Bij 20% en 10%."),
                             SettingToggle(ctx, "notify_battery")))
        notes.add(SettingRow(t("Bluetooth-controller uitzetten na stilstand"), t("Spaart de batterij als je even weg bent."),
                             ctx.bind_setting(Combo([(0, t("Nooit")), (5, t("5 minuten")), (10, t("10 minuten")),
                                                     (15, t("15 minuten")), (30, t("30 minuten"))], min_width=150),
                                              "idle_off_minutes")))
        self.layout_.addWidget(notes)

        drivers = Card(t("Drivers en onderdelen"), t("Downloads komen van de officiële GitHub-pagina's en worden "
                       "gecontroleerd (SHA-256 en digitale handtekening) voordat Windows om toestemming vraagt."),
                       Icon.SHIELD)
        self.status = {}
        rows = [
            ("vigembus", t("ViGEmBus"), t("Nodig voor de virtuele Xbox- of DualShock 4-controller."),
             t("Installeren"), lambda: self._install("vigembus")),
            ("hidhide", t("HidHide"), t("Verbergt de echte controller voor games, tegen dubbele invoer."),
             t("Installeren"), lambda: self._install("hidhide")),
            ("hidusbf", "hidusbf", t("Verhoogt de USB-pollingrate (250 → 1000 Hz). Instellen op de pagina Pollingrate."),
             t("Naar Pollingrate"), self._hidusbf),
            ("pip", t("Python-onderdelen"), t("hidapi, vgamepad, Qt, audio."), t("Bijwerken"), self._pip),
        ]
        if getattr(sys, "frozen", False):          # the .exe bundles its Python parts: nothing to update
            rows = [r for r in rows if r[0] != "pip"]
        for i, (key, title, desc, action, fn) in enumerate(rows):
            pill = Pill("…")
            b = button(action)
            b.clicked.connect(fn)
            line = QHBoxLayout()
            line.setSpacing(10)
            line.addWidget(pill)
            line.addWidget(b)
            row = SettingRow(title, desc)
            row.layout().addLayout(line)
            self.status[key] = (pill, b)
            if i:
                drivers.add(divider())
            drivers.add(row)
        self.layout_.addWidget(drivers)

        hh = Card(t("Dubbele invoer voorkomen"), t("Games zien anders zowel je echte DualSense als de virtuele "
                  "controller. HidHide verbergt de echte; DualPad houdt zelf toegang."), Icon.HIDE)
        line = QHBoxLayout()
        line.setSpacing(8)
        hide = button(t("Controller verbergen voor games"), Icon.HIDE, "primary")
        hide.clicked.connect(lambda: self._run(setup_tools.hidhide_hide_controllers))
        unhide = button(t("Weer zichtbaar maken"), Icon.VIEW)
        unhide.clicked.connect(lambda: self._run(setup_tools.hidhide_unhide_controllers))
        line.addWidget(hide)
        line.addWidget(unhide)
        line.addStretch(1)
        hh.add(line)
        self.layout_.addWidget(hh)

        about = Card(t("Over DualPad"), t("Versie {version}", version=__version__), Icon.INFO)
        line = QHBoxLayout()
        line.setSpacing(8)
        data = button(t("Gegevensmap openen"), Icon.FOLDER, "ghost")
        data.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(profiles.visible_data_dir())))
        line.addWidget(data)
        line.addStretch(1)
        about.add(line)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMinimumHeight(140)
        self.log_box.setPlaceholderText(t("Hier verschijnt wat installaties en HidHide doen."))
        about.add(self.log_box)
        self.layout_.addWidget(about)
        self.refresh_status()

    # ------------------------------------------------------------------ status
    def refresh_status(self):
        self._busy = False
        pk = setup_tools.python_packages_ok()
        states = {
            "vigembus": setup_tools.component_installed("vigembus"),
            "hidhide": setup_tools.component_installed("hidhide"),
            "hidusbf": setup_tools.hidusbf_installed(),
            "pip": all(pk.values()),
        }
        for key, ok in states.items():
            if key not in self.status:          # e.g. no Python row in the .exe
                continue
            pill, b = self.status[key]
            pill.set(t("Geïnstalleerd") if ok else (t("Optioneel") if key in ("hidusbf", "hidhide") else t("Ontbreekt")),
                     "good" if ok else ("neutral" if key in ("hidusbf", "hidhide") else "bad"))
            if key in ("vigembus", "hidhide"):
                b.setText(t("Opnieuw installeren") if ok else t("Installeren"))

    def _log(self, text):
        self.log_box.appendPlainText(text)

    def _run(self, fn, *args):
        if self._busy:
            self.ctx.toast.emit(t("Even wachten, er loopt al iets"), Icon.INFO)
            return
        self._busy = True

        def worker():
            try:
                fn(*args, self.bridge.log.emit)
            except Exception as e:
                self.bridge.log.emit(t("Fout: {error}", error=e))
            finally:
                self.bridge.done.emit()
        threading.Thread(target=worker, daemon=True).start()

    def _install(self, key):
        c = setup_tools.COMPONENTS[key]
        if confirm(self, t("Installeren"),
                   t("{name} downloaden van github.com/{repo} en installeren?\n\nHet bestand wordt eerst "
                     "gecontroleerd. Daarna vraagt Windows om toestemming.", name=t(c["label"]), repo=c["repo"]),
                   t("Downloaden en installeren")):
            self._run(setup_tools.install_component, key)

    def _pip(self):
        self._run(lambda log: setup_tools.install_python_packages(log))

    def _hidusbf(self):
        self.ctx.navigate.emit("polling")

    def _set_language(self, code):
        self.ctx.engine.settings["language"] = code
        self.ctx.engine.save_settings()
        self.ctx.language_changed.emit(code)

    def _set_autostart(self, on):
        try:
            winutil.set_autostart(on)
            self.ctx.toast.emit(t("Start nu mee met Windows") if on else t("Start niet meer mee met Windows"), Icon.CHECK)
        except OSError as e:
            self.autostart.setValue(not on)
            QMessageBox.warning(self, t("Starten met Windows"), str(e))
