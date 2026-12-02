"""Polling rate page: live measurement and raising it (hidusbf over USB, interval over Bluetooth)."""

import threading

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QMessageBox, QPlainTextEdit, QSizePolicy, QVBoxLayout, QWidget

from ..core import polling, setup_tools
from . import theme
from .page import Page
from .theme import Icon, qcolor
from .widgets import Card, Combo, Pill, Segmented, SettingRow, button, divider, label
from ..core import i18n
from ..core.i18n import N_, t

BT_INTERVALS = [(1, "1 ms · 1000 Hz"), (2, "2 ms · 500 Hz"), (3, "3 ms · 333 Hz"), (4, N_("4 ms · 250 Hz (standaard)")),
                (5, "5 ms · 200 Hz"), (8, "8 ms · 125 Hz")]


class RateGraph(QWidget):
    """Reports per second over the last ~90 seconds, with guide lines at the usual rates."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.values = []

    def set_values(self, values):
        values = list(values)
        if values != self.values:
            self.values = values
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(44, 10, -8, -20)
        top = max([250.0] + self.values) * 1.18
        levels = [lv for lv in (125, 250, 500, 1000, 2000, 4000, 8000) if lv <= top]
        p.setFont(theme.font(8))
        for lv in levels:
            y = r.bottom() - r.height() * lv / top
            p.setPen(QPen(qcolor(theme.BORDER_STRONG), 1, Qt.DashLine))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(qcolor(theme.TEXT_3))
            p.drawText(QRectF(0, y - 8, 38, 16), Qt.AlignRight | Qt.AlignVCenter, f"{lv}")
        p.setPen(qcolor(theme.TEXT_3))
        p.drawText(QRectF(r.left(), r.bottom() + 4, 120, 14), Qt.AlignLeft, t("90 s geleden"))
        p.drawText(QRectF(r.right() - 60, r.bottom() + 4, 60, 14), Qt.AlignRight, t("nu"))
        vals = self.values[-90:]
        if len(vals) < 2:
            p.setPen(qcolor(theme.TEXT_3))
            p.drawText(r, Qt.AlignCenter, t("Meten… (een paar seconden)"))
            return
        step = r.width() / 89
        x0 = r.right() - step * (len(vals) - 1)
        pts = [QPointF(x0 + i * step, r.bottom() - r.height() * min(v, top) / top) for i, v in enumerate(vals)]
        line = QPainterPath(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        area = QPainterPath(line)
        area.lineTo(pts[-1].x(), r.bottom())
        area.lineTo(pts[0].x(), r.bottom())
        area.closeSubpath()
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        g.setColorAt(0, qcolor(theme.ACCENT, 0.30))
        g.setColorAt(1, qcolor(theme.ACCENT, 0.0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(area)
        p.setPen(QPen(qcolor(theme.ACCENT), 2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(line)
        p.setBrush(qcolor(theme.ACCENT))
        p.drawEllipse(pts[-1], 3.5, 3.5)


class _Bridge(QObject):
    log = Signal(str)
    done = Signal()


class PollingPage(Page):
    title = N_("Pollingrate")
    subtitle = (N_("Hoe vaak per seconde je controller zijn stand doorgeeft. Hoger = minder vertraging. "
                "Standaard is dat 250 Hz (elke 4 ms)."))

    def __init__(self, ctx):
        super().__init__(ctx)
        self._tick = 0
        self._busy = False
        self._warned = False
        self.bridge = _Bridge()
        self.bridge.log.connect(lambda t: self.log.appendPlainText(t))
        self.bridge.done.connect(self._done)

        # ---- measurement
        self.nominal_pill = Pill("", "neutral")
        meas = Card(t("Gemeten"), t("Live gemeten uit de meldingen die DualPad van de controller ontvangt."),
                    Icon.SPEED, trailing=self.nominal_pill)
        nums = QHBoxLayout()
        nums.setSpacing(36)
        self.vals = {}
        for key, cap in (("hz", t("Pollingrate")), ("interval", t("Interval")), ("jitter", t("Spreiding")),
                         ("range", t("Min – max"))):
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(label(i18n.upper(cap), "statLabel"))
            v = label("—", "statValue")
            self.vals[key] = v
            col.addWidget(v)
            nums.addLayout(col)
        nums.addStretch(1)
        meas.add(nums)
        self.graph = RateGraph()
        meas.add(self.graph)
        self.meas_note = label("", "muted", wrap=True)
        meas.add(self.meas_note)
        self.layout_.addWidget(meas)

        # ---- USB via hidusbf
        self.svc_pill = Pill("…")
        self.filter_pill = Pill("…")
        usb = Card(t("Verhogen via USB (500 of 1000 Hz)"), t("Met het gratis hulpprogramma hidusbf. De driver is "
                   "ondertekend door Microsoft. DualPad downloadt en controleert het en opent het klaar voor gebruik."),
                   Icon.USB)
        pills = QHBoxLayout()
        pills.setSpacing(8)
        pills.addWidget(label("hidusbf:", "muted"))
        pills.addWidget(self.svc_pill)
        pills.addWidget(label(t("Op je controller:"), "muted"))
        pills.addWidget(self.filter_pill)
        pills.addStretch(1)
        refresh = button(t("Vernieuwen"), Icon.REFRESH, "ghost")
        refresh.clicked.connect(self.refresh_status)
        pills.addWidget(refresh)
        usb.add(pills)
        usb.add(divider())
        self.variant = Segmented([(False, t("Zonder patch (aanbevolen)")), (True, t("Met patch"))], compact=True)
        self.variant.setValue(False)
        usb.add(SettingRow(t("Variant"), t("Begin zonder patch: die werkt met Geheugenintegriteit (Windows-beveiliging) "
                           "aan. Gaat de rate niet omhoog, kies dan 'Met patch'; daarvoor moet Geheugenintegriteit "
                           "uit (Windows-beveiliging → Apparaatbeveiliging → Kernisolatie)."), self.variant))
        steps = QVBoxLayout()
        steps.setSpacing(4)
        steps.addWidget(label(t("Zo werkt het"), "rowTitle"))
        for i, s in enumerate(polling.HIDUSBF_STEPS, 1):
            steps.addWidget(label(f"{i}.  {t(s)}", "secondary", wrap=True))
        usb.add(steps)
        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.go = button(t("hidusbf downloaden en openen"), Icon.DOWNLOAD, "primary")
        self.go.clicked.connect(self._start)
        page_btn = button(t("Downloadpagina"), Icon.LINK, "ghost")
        page_btn.clicked.connect(lambda: __import__("webbrowser").open(polling.HIDUSBF_PAGE))
        btns.addWidget(self.go)
        btns.addWidget(page_btn)
        btns.addStretch(1)
        usb.add(btns)
        fix = QHBoxLayout()
        fix.setSpacing(8)
        self.svc_btn = button(t("Service installeren"), Icon.SHIELD)
        self.svc_btn.setToolTip(t("Doet wat 'Install Service' in hidusbf hoort te doen, en test daarna of Windows "
                                "de driver laadt. Gebruik dit als 'Install Service' niets doet."))
        self.svc_btn.clicked.connect(lambda: self._run(polling.install_service))
        undo = button(t("Alles terugzetten"), Icon.DELETE, "danger")
        undo.setToolTip(t("Haalt hidusbf van je controller en verwijdert de service en driver."))
        undo.clicked.connect(self._revert)
        fix.addWidget(label(t("Doet 'Install Service' niets?"), "muted"))
        fix.addWidget(self.svc_btn)
        fix.addStretch(1)
        fix.addWidget(undo)
        usb.add(fix)
        rel = QHBoxLayout()
        rel.setSpacing(10)
        self.release_pill = Pill("", "neutral")
        self.release_btn = button(t("Controller vrijgeven"), Icon.LINK)
        self.release_btn.clicked.connect(self._toggle_release)
        rel.addWidget(label(t("DualPad en de controller:"), "muted"))
        rel.addWidget(self.release_pill)
        rel.addWidget(self.release_btn)
        rel.addStretch(1)
        usb.add(rel)
        usb.add(label(t("hidusbf kan de controller alleen herstarten als geen enkel programma hem vasthoudt. "
                        "DualPad laat hem automatisch los zodra je hidusbf opent; sluit ook Steam even af. "
                        "Klaar? Klik op 'Controller weer verbinden'."), "muted", wrap=True))
        usb.add(label(t(polling.HIDUSBF_UNDO), "muted", wrap=True))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFocusPolicy(Qt.ClickFocus)
        self.log.setMaximumHeight(90)
        self.log.setPlaceholderText(t("Voortgang verschijnt hier."))
        usb.add(self.log)
        self.layout_.addWidget(usb)

        # ---- Bluetooth
        bt = Card(t("Bluetooth"), None, Icon.BLUETOOTH)
        bt.add(SettingRow(t("DualShock 4 (PS4) via Bluetooth"), t("Hoe vaak de PS4-controller meldt. Sneller kost iets "
                          "meer batterij."),
                          ctx.bind_setting(Combo(BT_INTERVALS, min_width=220), "ds4_bt_poll_ms",
                                           after=lambda _v: ctx.engine.apply_bt_poll())))
        bt.add(label(t("De DualSense bepaalt via Bluetooth zelf zijn snelheid; die kun je niet verhogen. Wil je "
                       "1000 Hz, gebruik dan een USB-kabel met hidusbf."), "muted", wrap=True))
        self.layout_.addWidget(bt)
        self.refresh_status()
        self._update_release()

    # ------------------------------------------------------------------ hidusbf
    def refresh_status(self):
        if hasattr(self, "svc_btn"):
            self.svc_btn.setObjectName("")
        try:
            st = polling.hidusbf_status()
        except Exception:
            st = {"service": False, "filtered": False, "devices": []}
        self.svc_pill.set(t("Geïnstalleerd") if st["service"] else t("Niet geïnstalleerd"),
                          "good" if st["service"] else "neutral")
        if st["filtered"] and not st["service"]:
            # filter registered on the controller but the driver is missing: after the next
            # restart/replug Windows cannot start the controller over USB
            self.filter_pill.set(t("Ingesteld, maar service ontbreekt"), "bad")
            self.log.appendPlainText(
                t("Let op: hidusbf staat ingesteld op je controller, maar de hidusbf-service is niet "
                "geïnstalleerd. Klik in hidusbf Setup op 'Install Service' en daarna op 'Restart'. "
                "Anders werkt de controller via USB niet meer na opnieuw aansluiten. Wil je stoppen: haal "
                "het vinkje bij 'Filter On Device' weg en klik op 'Restart'.")) if not self._warned else None
            self._warned = True
            self.svc_btn.setObjectName("primary")
        elif st["filtered"]:
            self.filter_pill.set(t("Actief"), "good")
        elif st["devices"]:
            self.filter_pill.set(t("Niet ingesteld"), "neutral")
        else:
            self.filter_pill.set(t("Geen Sony-controller via USB gezien"), "neutral")
        if hasattr(self, "svc_btn"):
            self.svc_btn.style().unpolish(self.svc_btn)
            self.svc_btn.style().polish(self.svc_btn)

    def _start(self):
        if self._busy:
            return
        box = QMessageBox(self)
        box.setWindowTitle("hidusbf")
        box.setText(t("hidusbf downloaden van github.com/LordOfMice/hidusbf en de installatie openen?\n\n"
                      "Je kiest de pollingrate daarna zelf in het hidusbf-venster (de stappen staan op deze pagina). "
                      "Dit verandert een driver-instelling van je controller; je kunt het altijd terugzetten."))
        ok = box.addButton(t("Downloaden en openen"), QMessageBox.AcceptRole)
        box.addButton(t("Annuleren"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not ok:
            return
        self._busy = True
        self.go.setEnabled(False)
        patched = bool(self.variant.value())
        self.ctx.engine.release_controllers()
        self.log.appendPlainText(t("DualPad heeft de controller losgelaten, zodat hidusbf hem kan herstarten."))
        self._update_release()

        def work():
            try:
                setup = polling.prepare_hidusbf(self.bridge.log.emit, patched=patched)
                self.bridge.log.emit(t("hidusbf Setup openen… klik op Ja in de Windows-melding."))
                code = setup_tools.run_elevated(setup, wait=False)
                if code == 1223:
                    self.bridge.log.emit(t("Geannuleerd: geen toestemming gegeven."))
                else:
                    self.bridge.log.emit(t("Volg nu de stappen hierboven in het hidusbf-venster."))
            except Exception as e:
                self.bridge.log.emit(t("Fout: {error}", error=e))
            finally:
                self.bridge.done.emit()
        threading.Thread(target=work, daemon=True).start()

    def _run(self, fn):
        if self._busy:
            return
        self._busy = True
        self.go.setEnabled(False)

        def work():
            try:
                fn(self.bridge.log.emit)
            except Exception as e:
                self.bridge.log.emit(t("Fout: {error}", error=e))
            finally:
                self.bridge.done.emit()
        threading.Thread(target=work, daemon=True).start()

    def _revert(self):
        box = QMessageBox(self)
        box.setWindowTitle(t("Alles terugzetten"))
        box.setText(t("hidusbf van je controller halen en de service en driver verwijderen?\n\n"
                    "Steek daarna de kabel van de controller opnieuw in. Hij werkt dan weer op 250 Hz."))
        ok = box.addButton(t("Terugzetten"), QMessageBox.AcceptRole)
        box.addButton(t("Annuleren"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is ok:
            self._warned = False
            self._run(polling.revert_all)

    def _done(self):
        self._busy = False
        self.go.setEnabled(True)
        self.refresh_status()

    def _toggle_release(self):
        e = self.ctx.engine
        if e.controllers_released:
            e.reclaim_controllers()
            self.log.appendPlainText(t("Controller weer verbonden met DualPad."))
            self.refresh_status()
        else:
            e.release_controllers()
            self.log.appendPlainText(t("DualPad heeft de controller losgelaten (maximaal 10 minuten)."))
        self._update_release()

    def _update_release(self):
        released = self.ctx.engine.controllers_released
        self.release_pill.set(t("Losgelaten") if released else t("Verbonden"), "warn" if released else "good")
        self.release_btn.setText(t("Controller weer verbinden") if released else t("Controller vrijgeven"))
        self.release_btn.setObjectName("primary" if released else "")
        self.release_btn.style().unpolish(self.release_btn)
        self.release_btn.style().polish(self.release_btn)

    # ------------------------------------------------------------------ live
    def on_frame(self, rt):
        self._tick += 1
        if self._tick % 15:
            return
        if self._tick % 300 == 0:
            self.refresh_status()
        if self._tick % 30 == 0:
            self._update_release()
        meter = getattr(rt.dev, "meter", None) if rt else None
        st = meter.stats() if meter else None
        if not st:
            for v in self.vals.values():
                v.setText("—")
            self.graph.set_values(meter.history if meter else [])
            self.nominal_pill.set(t("Geen meting"), "neutral")
            self.meas_note.setText(t("Sluit een DualSense of DualShock 4 aan om te meten.") if rt is None or meter
                                   else t("Xbox-controllers lopen via XInput; daar is de echte pollingrate niet te meten."))
            return
        hz = st["hz"]
        nom = polling.nominal(hz)
        self.vals["hz"].setText(f"{hz:.0f} Hz")
        self.vals["interval"].setText(f"{st['interval_ms']:.2f} ms")
        self.vals["jitter"].setText(f"± {st['jitter_ms']:.2f} ms")
        self.vals["range"].setText(f"{st['min_ms']:.1f} – {st['max_ms']:.1f} ms")
        self.graph.set_values(meter.history)
        raised = nom > 260
        self.nominal_pill.set(t("{hz} Hz · verhoogd", hz=nom) if raised else t("{hz} Hz · standaard", hz=nom),
                              "good" if raised else "neutral")
        conn = rt.dev.connection
        if raised:
            note = t("Je {model} draait via {conn} op {hz} Hz.", model=rt.dev.model, conn=conn, hz=nom)
        elif conn == "USB":
            note = t("Je {model} draait via USB op de standaard {hz} Hz. Met hidusbf hieronder kan dat naar 1000 Hz.",
                     model=rt.dev.model, hz=nom)
        else:
            note = t("Via {conn} gemeten: {hz} Hz.", conn=conn, hz=nom)
        if st["jitter_ms"] > st["interval_ms"] * 0.5:
            note += " " + t("De spreiding is groot; een andere USB-poort (direct op het moederbord) helpt vaak.")
        self.meas_note.setText(note)
