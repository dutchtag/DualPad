"""Shared UI context: binds controls to profile keys and relays engine events as Qt signals."""

from PySide6.QtCore import QObject, QTimer, Signal


class Ctx(QObject):
    profile_switched = Signal(str, bool, str)   # name, manual, reason (exe)
    profiles_changed = Signal()
    pads_changed = Signal()
    foreground = Signal(str)
    edited = Signal(str)                        # path that changed
    toast = Signal(str, str)                    # text, glyph
    navigate = Signal(str)                      # page key
    notify = Signal(str, str)                   # text, kind (from the engine: connect, battery, actions)
    vpad_state = Signal(bool)
    profile_reloaded = Signal()                 # profile changed outside the UI (button action)
    language_changed = Signal(str)              # rebuild the window in this language

    def __init__(self, engine):
        super().__init__()
        self.engine = engine
        self.conflicts = []                     # other controller tools that are running
        self.steam_running = False
        self._bindings = []                     # (control, path)
        self._setting_bindings = []             # (control, settings key)
        self._save_timer = QTimer(self, singleShot=True, interval=500, timeout=self._save)
        engine.subscribe(self._on_engine_event)

    def detach(self):
        """Stop listening to the engine (the window is being replaced, e.g. after a language switch)."""
        if self._on_engine_event in self.engine.listeners:
            self.engine.listeners.remove(self._on_engine_event)
        self._save_timer.stop()

    # ------------------------------------------------------------------ engine events
    def _on_engine_event(self, event, data):
        if event == "profile_switched":
            self.profile_switched.emit(data["name"], data["manual"], data.get("reason", ""))
        elif event == "profiles_changed":
            self.profiles_changed.emit()
        elif event == "pads_changed":
            self.pads_changed.emit()
        elif event == "foreground":
            self.foreground.emit(data["exe"])
        elif event == "notify":
            self.notify.emit(data["text"], data.get("kind", "info"))
        elif event == "vpad_state":
            self.vpad_state.emit(data["connected"])
        elif event == "profile_edited":
            self.load()
            self.profile_reloaded.emit()

    # ------------------------------------------------------------------ app settings
    def bind_setting(self, control, key, after=None):
        """Bind a control to an app-wide setting (not a profile key)."""
        control.setValue(self.engine.settings.get(key))
        self._setting_bindings.append((control, key))

        def changed(v):
            self.engine.settings[key] = v
            self.engine.save_settings()
            for other, k in self._setting_bindings:      # same setting shown on another page
                if k == key and other is not control:
                    other.setValue(v)
            if after:
                after(v)
        control.changed.connect(changed)
        return control

    # ------------------------------------------------------------------ profile access
    @property
    def profile(self):
        return self.engine.profile

    def get(self, path):
        node = self.engine.profile
        for part in path.split("."):
            node = node[part]
        return node

    def set(self, path, value, source=None):
        parts = path.split(".")
        node = self.engine.profile
        for part in parts[:-1]:
            node = node[part]
        if node.get(parts[-1]) == value:
            return
        node[parts[-1]] = value
        # keep other controls bound to the same key in sync (e.g. overview + detail page)
        for control, p in self._bindings:
            if p == path and control is not source:
                control.setValue(value)
        self.engine.profile_edited()
        self._save_timer.start()
        self.edited.emit(path)

    def touch(self, path=""):
        """Call after editing the profile directly (lists, nested dicts)."""
        self.engine.profile_edited()
        self._save_timer.start()
        self.edited.emit(path)

    def _save(self):
        self.engine.save_profile()

    def flush(self):
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._save()

    def bind(self, control, path):
        self._bindings.append((control, path))
        control.setValue(self.get(path))
        control.changed.connect(lambda v, c=control, p=path: self.set(p, v, source=c))
        return control

    def load(self):
        for control, path in self._bindings:
            try:
                control.setValue(self.get(path))
            except (KeyError, TypeError):
                pass

    # ------------------------------------------------------------------ devices
    def pad(self):
        """The controller shown in the UI: the first PlayStation controller, else any, else None."""
        # A controller can be visible over Bluetooth and USB at the same time (cable plugged in while
        # still paired): prefer the connection that is actually sending reports.
        pads = sorted(self.engine.pads.values(),
                      key=lambda rt: (rt.dev.reports_per_sec < 1, rt.kind not in ("dualsense", "ds4")))
        return pads[0] if pads else None
