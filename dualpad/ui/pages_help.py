"""Solutions page: an automatic quick check plus a searchable list of common problems and fixes."""

import threading
import time

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..core import polling, setup_tools
from ..core.i18n import N_, t
from . import theme
from .page import Page
from .theme import Icon
from .widgets import Card, Pill, button, divider, icon_css, icon_label, label

# ---------------------------------------------------------------------------- problems
# Each problem: title, why it happens, steps, and actions (label, action key).
PROBLEMS = [
    dict(title=N_("De controller wordt niet gevonden"),
         why=N_("DualPad ziet geen DualSense, DualShock 4 of Xbox-controller."),
         steps=[N_("Gebruik een USB-kabel die data doorgeeft; sommige kabels laden alleen op."),
                N_("Via Bluetooth: houd PS + Create (of Share) ingedrukt tot het lampje snel knippert en koppel hem in "
                   "Windows-instellingen → Bluetooth."),
                N_("Sluit DS4Windows en DSX af; die kunnen de controller voor zichzelf houden."),
                N_("Gebruik je HidHide? Klik dan op 'Controller verbergen voor games' bij Instellingen; dat geeft "
                   "DualPad opnieuw toegang."),
                N_("Klik op 'Opnieuw zoeken'.")],
         actions=[(N_("Opnieuw zoeken"), "rescan"), (N_("Naar instellingen"), "go:settings")]),
    dict(title=N_("Games reageren niet op de controller"),
         why=N_("De game ziet de virtuele controller niet, of die is nog niet verbonden."),
         steps=[N_("Kijk bij Overzicht of de virtuele controller 'Verbonden' is. Staat er 'Wacht'? Hij verbindt pas "
                   "tijdens een game; klik dan op 'Nu verbinden'."),
                N_("Controleer of ViGEmBus geïnstalleerd is (zie Snelle controle hierboven)."),
                N_("Staat 'Games zien de controller als' op Uit? Kies dan Xbox 360 of DualShock 4."),
                N_("In Steam-games: probeer Steam Input voor die game aan of uit te zetten.")],
         actions=[(N_("Nu verbinden"), "vpad_on"), (N_("Naar Overzicht"), "go:overview")]),
    dict(title=N_("Dubbele invoer of twee controllers in een game"),
         why=N_("De game ziet zowel je echte controller als de virtuele controller van DualPad."),
         steps=[N_("Verberg de echte controller voor games met HidHide (DualPad houdt zelf toegang)."),
                N_("Sluit DS4Windows en DSX af; die maken ook een virtuele controller."),
                N_("In Steam: zet Steam Input voor die game uit.")],
         actions=[(N_("Controller verbergen voor games"), "hidhide"), (N_("Naar instellingen"), "go:settings")]),
    dict(title=N_("Het touchpad beweegt de muis terwijl dat uit staat"),
         why=N_("Dat doet Steam, niet DualPad: Steam gebruikt het touchpad als muis zolang je in Windows zit "
                "(desktopindeling)."),
         steps=[N_("Zet het uit in Steam → Instellingen → Controller → Desktopindeling."),
                N_("Of verberg de controller voor Steam met HidHide."),
                N_("Of sluit Steam als je het niet gebruikt.")],
         actions=[(N_("Verbergen voor Steam"), "hidhide"), (N_("Naar Touchpad"), "go:touchpad")]),
    dict(title=N_("Steam ziet een extra controller zodra DualPad start"),
         why=N_("De virtuele controller verbindt meteen, en Steam meldt elke nieuwe controller."),
         steps=[N_("Zet 'Virtuele controller verbinden' op 'Tijdens games'. Dan verbindt hij pas als een game op de "
                   "voorgrond staat."),
                N_("Of kies 'Handmatig' en verbind hem zelf via Overzicht of het systeemvak.")],
         actions=[(N_("Alleen tijdens games verbinden"), "vpad_games"), (N_("Naar instellingen"), "go:settings")]),
    dict(title=N_("Ik voel geen haptiek bij geluid"),
         why=N_("Echte haptiek gebruikt de geluidskanalen van de DualSense; dat werkt alleen onder bepaalde voorwaarden."),
         steps=[N_("Echte haptiek werkt alleen met een DualSense via een USB-kabel. Via Bluetooth gebruikt DualPad de "
                   "trilmotoren."),
                N_("De controller mag niet je standaard-geluidsapparaat in Windows zijn; kies je speakers of koptelefoon."),
                N_("Zet de sterkte hoger en speel geluid af: de meter 'Geluid' moet bewegen."),
                N_("Sluit DS4Windows en DSX af; die sturen de haptiek ook aan."),
                N_("Klik op 'Test haptiek' om te voelen of de trilspoelen werken.")],
         actions=[(N_("Test haptiek"), "haptic_test"), (N_("Naar Trilling en haptiek"), "go:haptics")]),
    dict(title=N_("De adaptieve triggers doen niets"),
         why=N_("Alleen de DualSense heeft adaptieve triggers, en een ander programma of de game kan ze overschrijven."),
         steps=[N_("Controleer dat je een DualSense gebruikt (de DualShock 4 en Xbox-controllers hebben ze niet)."),
                N_("Sluit DS4Windows en DSX af."),
                N_("Sommige games zetten zelf triggereffecten; in die game winnen die."),
                N_("Kies een voorbeeld zoals 'Shooter' en druk R2 in om het te voelen.")],
         actions=[(N_("Naar Adaptieve triggers"), "go:triggers")]),
    dict(title=N_("Het richtkruis loopt weg (gyro)"),
         why=N_("Elke gyro heeft een kleine afwijking; die haalt DualPad weg met kalibratie."),
         steps=[N_("Leg de controller plat en stil neer en klik op 'Nu kalibreren'."),
                N_("Verhoog 'Gladstrijken' als het richten trilt."),
                N_("Zet 'Wanneer actief' op 'Knop ingedrukt' (bijvoorbeeld L2), dan richt de gyro alleen als je mikt.")],
         actions=[(N_("Nu kalibreren"), "calibrate"), (N_("Naar Gyro"), "go:gyro")]),
    dict(title=N_("De pollingrate blijft 250 Hz"),
         why=N_("Hoger dan 250 Hz kan alleen via USB met de hidusbf-driver."),
         steps=[N_("Gebruik een USB-kabel; via Bluetooth werkt het niet."),
                N_("hidusbf moet geïnstalleerd en actief zijn op je controller (zie Snelle controle)."),
                N_("Steek na het instellen de USB-kabel van de controller opnieuw in."),
                N_("Sluit Steam tijdens het instellen; Steam houdt de controller vast."),
                N_("Gaat hij nog niet omhoog? Kies de variant 'Met patch' (daarvoor moet Geheugenintegriteit uit).")],
         actions=[(N_("Naar Pollingrate"), "go:polling")]),
    dict(title=N_("hidusbf: 'Device doesn't restart after 10 seconds'"),
         why=N_("De hidusbf-service is nog niet geïnstalleerd, of een programma houdt de controller vast."),
         steps=[N_("Klik in DualPad bij Pollingrate op 'Service installeren' en wacht op 'in orde'."),
                N_("Sluit Steam en laat DualPad de controller vrijgeven."),
                N_("Klik daarna niet op Restart, maar steek de USB-kabel van de controller opnieuw in.")],
         actions=[(N_("Naar Pollingrate"), "go:polling")]),
    dict(title=N_("hidusbf: 'Install Service' doet niets"),
         why=N_("Op sommige pc's installeert hidusbf Setup de service niet."),
         steps=[N_("Klik in DualPad bij Pollingrate op 'Service installeren'. Dat doet hetzelfde en test meteen of Windows "
                   "de driver laadt."),
                N_("Staat er 'in orde'? Steek dan de USB-kabel van de controller opnieuw in.")],
         actions=[(N_("Naar Pollingrate"), "go:polling")]),
    dict(title=N_("De controller werkt niet meer via USB na hidusbf"),
         why=N_("Het hidusbf-filter staat op de controller, maar de driver laadt niet."),
         steps=[N_("Klik op 'Alles terugzetten' bij Pollingrate en steek daarna de kabel opnieuw in."),
                N_("Of open hidusbf, haal het vinkje bij 'Filter On Device' weg en klik op Restart."),
                N_("Via Bluetooth blijft de controller gewoon werken.")],
         actions=[(N_("Naar Pollingrate"), "go:polling")]),
    dict(title=N_("Het lampje wisselt of doet niet wat ik instel"),
         why=N_("Een ander programma stuurt het lampje ook aan, of een lampjesmodus staat aan."),
         steps=[N_("Sluit DS4Windows en DSX af."),
                N_("Steam kan het lampje ook aansturen; zet dat uit bij Steam → Instellingen → Controller."),
                N_("Staat 'Laat zien' op Batterij? Dan volgt de kleur de lading. Kies 'Vaste kleur'."),
                N_("Rood knipperen betekent een bijna lege batterij (onder 15%).")],
         actions=[(N_("Naar Lampje"), "go:light")]),
    dict(title=N_("Bluetooth-controller verbindt niet of valt weg"),
         why=N_("Bluetooth is gevoelig voor afstand, storing en oude koppelingen."),
         steps=[N_("Verwijder de controller in Windows → Bluetooth en koppel opnieuw (PS + Create ingedrukt houden)."),
                N_("Blijf dichter bij de pc; USB 3-poorten en dongles vlak bij de ontvanger storen soms."),
                N_("Laad de controller op; bij een lege batterij valt hij vaker weg."),
                N_("Voor de beste verbinding: gebruik een USB-kabel.")],
         actions=[(N_("Opnieuw zoeken"), "rescan")]),
    dict(title=N_("Knoppen doen iets anders dan verwacht"),
         why=N_("Er is een knop omgezet, of een ander profiel is actief (automatisch per game)."),
         steps=[N_("Kijk welk profiel actief is (Overzicht of systeemvak)."),
                N_("Op de pagina Knoppen hebben aangepaste knoppen een oranje stip."),
                N_("Klik op 'Alles standaard' om de indeling te herstellen.")],
         actions=[(N_("Naar Knoppen"), "go:buttons"), (N_("Naar Profielen"), "go:profiles")]),
]


class ProblemCard(QFrame):
    """Collapsible problem with steps and action buttons."""

    def __init__(self, problem, run_action):
        super().__init__()
        self.setObjectName("card")
        self.problem = problem
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(10)
        self.chev = icon_label(Icon.CHEVRON_RIGHT, 9, theme.TEXT_3)
        self.chev.setFixedWidth(18)
        head.addWidget(self.chev)
        head.addWidget(label(t(problem["title"]), "rowTitle"), 1)
        lay.addLayout(head)
        self.body = QWidget()
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(28, 2, 0, 4)
        bl.setSpacing(6)
        bl.addWidget(label(t(problem["why"]), "muted", wrap=True))
        for i, s in enumerate(problem["steps"], 1):
            bl.addWidget(label(f"{i}.  {t(s)}", "secondary", wrap=True))
        acts = QHBoxLayout()
        acts.setSpacing(8)
        for j, (text, key) in enumerate(problem["actions"]):
            b = button(t(text), None, "primary" if j == 0 else None)
            b.clicked.connect(lambda _=False, k=key: run_action(k))
            acts.addWidget(b)
        acts.addStretch(1)
        bl.addSpacing(4)
        bl.addLayout(acts)
        lay.addWidget(self.body)
        self.body.hide()
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, e):
        if e.position().y() < 44:          # click on the header row
            self.set_open(not self.body.isVisible())

    def set_open(self, on):
        self.body.setVisible(on)
        self.chev.setText(Icon.CHEVRON_DOWN if on else Icon.CHEVRON_RIGHT)

    def matches(self, query):
        p = self.problem
        text = " ".join([t(p["title"]), t(p["why"])] + [t(s) for s in p["steps"]]).lower()
        return all(w in text for w in query.lower().split())


class CheckRow(QWidget):
    """One line of the quick check: status dot, text, optional fix button."""

    def __init__(self, title):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 3, 0, 3)
        lay.setSpacing(12)
        self.icon = label("")
        self.icon.setFixedWidth(22)
        lay.addWidget(self.icon)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(title, "rowTitle"))
        self.detail = label("", "rowDesc", wrap=True)
        col.addWidget(self.detail)
        lay.addLayout(col, 1)
        self.btn = button("")
        self.btn.hide()
        lay.addWidget(self.btn)
        self._cb = None
        self._state = None
        self.btn.clicked.connect(lambda: self._cb and self._cb())

    def set(self, kind, detail, action=None, callback=None):
        state = (kind, detail, action)
        if state == self._state:
            return
        self._state = state
        glyph, color = {"good": (Icon.CHECK, theme.GOOD), "warn": (Icon.WARNING, theme.WARN),
                        "bad": (Icon.WARNING, theme.BAD), "info": (Icon.INFO, theme.TEXT_2)}[kind]
        self.icon.setText(glyph)
        self.icon.setStyleSheet(icon_css(11, color))
        self.detail.setText(detail)
        self._cb = callback
        self.btn.setVisible(bool(action))
        if action:
            self.btn.setText(action)


class _Bridge(QObject):
    status = Signal(dict)
    done = Signal(str)


class HelpPage(Page):
    title = N_("Oplossingen")
    subtitle = N_("Loopt iets niet zoals het moet? De snelle controle kijkt automatisch mee; daaronder staan "
                  "oplossingen voor veelvoorkomende problemen.")

    def __init__(self, ctx):
        super().__init__(ctx)
        self._tick = 0
        self._slow = {"vigem": None, "hidhide": None, "hidusbf": None}
        self.bridge = _Bridge()
        self.bridge.status.connect(self._slow.update)
        self.bridge.done.connect(lambda msg: self.ctx.toast.emit(msg, Icon.INFO))

        check = Card(t("Snelle controle"), t("Wordt elke paar seconden bijgewerkt."), Icon.PULSE)
        self.rows = {}
        for key, title in (("controller", t("Controller")), ("driver", t("ViGEmBus (virtuele controller)")),
                           ("vpad", t("Virtuele controller")), ("others", t("Andere controllerprogramma's")),
                           ("steam", t("Steam")), ("hidusbf", t("Pollingrate (hidusbf)")),
                           ("haptics", t("Echte haptiek"))):
            row = CheckRow(title)
            self.rows[key] = row
            if self.rows and len(self.rows) > 1:
                check.add(divider())
            check.add(row)
        self.layout_.addWidget(check)

        self.search = QLineEdit()
        self.search.setPlaceholderText(t("Zoek een probleem, bijv. 'touchpad' of 'haptiek'…"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.layout_.addWidget(self.search)
        self.cards = [ProblemCard(p, self.run_action) for p in PROBLEMS]
        for c in self.cards:
            self.layout_.addWidget(c)
        self.none_found = label(t("Niets gevonden. Probeer een ander woord."), "muted")
        self.none_found.hide()
        self.layout_.addWidget(self.none_found)
        self._refresh_slow()

    # ------------------------------------------------------------------ actions
    def run_action(self, key):
        e = self.ctx.engine
        if key.startswith("go:"):
            self.ctx.navigate.emit(key[3:])
        elif key == "rescan":
            e.reclaim_controllers()
            self.ctx.toast.emit(t("Opnieuw gezocht naar controllers"), Icon.REFRESH)
        elif key == "vpad_on":
            e.set_vpad_override(True)
            self.ctx.toast.emit(t("Virtuele controller verbonden"), Icon.CHECK)
        elif key == "vpad_games":
            e.settings["vpad_mode"] = "games"
            e.save_settings()
            e.set_vpad_override(None)
            self.ctx.toast.emit(t("Verbindt nu alleen tijdens games"), Icon.CHECK)
        elif key == "calibrate":
            if not self.ctx.pad():
                self.ctx.toast.emit(t("Geen controller verbonden"), Icon.WARNING)
                return
            e.calibrate_gyro()
            self.ctx.toast.emit(t("Kalibreren… leg de controller 2 seconden stil neer"), Icon.REFRESH)
        elif key == "haptic_test":
            rt = self.ctx.pad()
            if not rt or rt.kind != "dualsense" or rt.dev.bluetooth is not False:
                self.ctx.toast.emit(t("Echte haptiek werkt alleen met een DualSense via USB"), Icon.WARNING)
                return
            threading.Thread(target=self._bg, args=(e.test_haptics, t("Haptiek getest")), daemon=True).start()
        elif key == "hidhide":
            if not setup_tools.component_installed("hidhide"):
                self.ctx.navigate.emit("settings")
                self.ctx.toast.emit(t("Installeer eerst HidHide"), Icon.INFO)
                return
            threading.Thread(target=self._bg, args=(lambda: setup_tools.hidhide_hide_controllers(lambda _m: None),
                                                    t("Controller verborgen voor games en Steam")),
                             daemon=True).start()

    def _bg(self, fn, done_text):
        try:
            fn()
            self.bridge.done.emit(done_text)
        except Exception as ex:
            self.bridge.done.emit(t("Fout: {error}", error=ex))

    def _filter(self, text):
        shown = 0
        for c in self.cards:
            ok = c.matches(text) if text.strip() else True
            c.setVisible(ok)
            if ok and text.strip():
                c.set_open(True)
            elif not text.strip():
                c.set_open(False)
            shown += ok
        self.none_found.setVisible(shown == 0)

    # ------------------------------------------------------------------ quick check
    def _refresh_slow(self):
        """Registry checks run in a thread so the window never stutters."""
        def work():
            try:
                st = polling.hidusbf_status()
            except Exception:
                st = None
            self.bridge.status.emit({"vigem": setup_tools.component_installed("vigembus"),
                                     "hidhide": setup_tools.component_installed("hidhide"),
                                     "hidusbf": st, "at": time.monotonic()})
        threading.Thread(target=work, daemon=True).start()

    def on_frame(self, rt):
        self._tick += 1
        if self._tick % 20:
            return
        if self._tick % 300 == 0:
            self._refresh_slow()
        e = self.ctx.engine
        r = self.rows
        # controller
        if rt:
            r["controller"].set("good", t("{model} verbonden via {conn}", model=rt.dev.model, conn=rt.dev.connection))
        elif e.controllers_released:
            r["controller"].set("warn", t("DualPad heeft de controller losgelaten (voor hidusbf)."),
                                t("Weer verbinden"), lambda: self.run_action("rescan"))
        else:
            r["controller"].set("bad", t("Geen controller gevonden. Sluit hem aan via USB of Bluetooth."),
                                t("Opnieuw zoeken"), lambda: self.run_action("rescan"))
        # driver
        vigem = self._slow["vigem"]
        if vigem is None:
            r["driver"].set("info", t("Controleren…"))
        elif vigem:
            r["driver"].set("good", t("Geïnstalleerd"))
        else:
            r["driver"].set("bad", t("Ontbreekt: games zien geen virtuele controller."), t("Installeren"),
                            lambda: self.ctx.navigate.emit("settings"))
        # virtual controller
        emu = self.ctx.profile["emulation"]
        if emu == "off":
            r["vpad"].set("info", t("Uit in dit profiel."))
        elif rt and rt.vpad_error and e.vpad_wanted:
            r["vpad"].set("bad", t("Start niet: {error}", error=rt.vpad_error[:80]))
        elif e.vpad_wanted:
            r["vpad"].set("good", t("Verbonden"))
        else:
            r["vpad"].set("info", t("Wacht op een game (verbindt automatisch)."), t("Nu verbinden"),
                          lambda: self.run_action("vpad_on"))
        # other tools
        if self.ctx.conflicts:
            r["others"].set("warn", t("{names} draait ook: kans op dubbele invoer.", names=", ".join(self.ctx.conflicts)),
                            t("Naar Overzicht"), lambda: self.ctx.navigate.emit("overview"))
        else:
            r["others"].set("good", t("Geen DS4Windows of DSX actief."))
        # steam
        if self.ctx.steam_running:
            r["steam"].set("info", t("Steam draait. Steam kan het touchpad, het lampje of de controller zelf gebruiken."))
        else:
            r["steam"].set("good", t("Steam draait niet."))
        # hidusbf
        st = self._slow["hidusbf"]
        if st is None:
            r["hidusbf"].set("info", t("Controleren…"))
        elif st["filtered"] and not st["service"]:
            r["hidusbf"].set("bad", t("Ingesteld op je controller, maar de service ontbreekt. Steek de kabel niet "
                                      "opnieuw in voordat dit is opgelost."), t("Naar Pollingrate"),
                             lambda: self.ctx.navigate.emit("polling"))
        elif st["filtered"]:
            hz = rt.dev.reports_per_sec if rt else 0
            r["hidusbf"].set("good", t("Actief") + (f" · {hz:.0f} Hz" if hz else ""))
        else:
            r["hidusbf"].set("info", t("Niet in gebruik (standaard 250 Hz)."), t("Verhogen"),
                             lambda: self.ctx.navigate.emit("polling"))
        # haptics
        if rt and rt.kind == "dualsense" and rt.dev.bluetooth is False:
            r["haptics"].set("good", t("Mogelijk: DualSense via USB."))
        elif rt and rt.kind == "dualsense":
            r["haptics"].set("info", t("Via Bluetooth: DualPad gebruikt de trilmotoren in plaats van echte haptiek."))
        else:
            r["haptics"].set("info", t("Alleen met een DualSense via USB."))
