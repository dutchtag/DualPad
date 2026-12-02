from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ..core.i18n import t
from .widgets import Banner, label


class Page(QScrollArea):
    """Scrollable page with a title block. Subclasses fill `self.layout_`.

    `requires` names a controller capability (gyro, touchpad, led, triggers, haptics). When the
    connected controller lacks it, a notice explains that instead of silently doing nothing."""

    title = ""
    subtitle = ""
    requires = None
    requires_text = ""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("content")
        self.setWidget(inner)
        outer = QVBoxLayout(inner)
        outer.setContentsMargins(36, 30, 36, 36)
        outer.setSpacing(18)
        head = QVBoxLayout()
        head.setSpacing(3)
        self.title_label = label(t(self.title), "pageTitle")
        self.subtitle_label = label(t(self.subtitle), "pageSubtitle", wrap=True)
        head.addWidget(self.title_label)
        head.addWidget(self.subtitle_label)
        outer.addLayout(head)
        self.layout_ = QVBoxLayout()
        self.layout_.setSpacing(16)
        outer.addLayout(self.layout_)
        outer.addStretch(1)
        self.cap_banner = Banner("info")
        self.cap_banner.hide()
        self.layout_.addWidget(self.cap_banner)

    def row(self, *widgets, stretches=None, spacing=16):
        lay = QHBoxLayout()
        lay.setSpacing(spacing)
        for i, w in enumerate(widgets):
            s = stretches[i] if stretches else 1
            if hasattr(w, "body"):
                # cards in a row get the height of the tallest one: keep content at the top
                w.body.addStretch(1)
            if isinstance(w, QWidget):
                lay.addWidget(w, s)
            else:
                lay.addLayout(w, s)
        self.layout_.addLayout(lay)
        return lay

    def update_caps(self, rt):
        if not self.requires:
            return
        missing = rt is not None and self.requires not in rt.dev.caps
        if missing:
            self.cap_banner.show_message(
                t("Je {model} {reason} De instellingen hieronder worden bewaard voor als je een controller "
                  "aansluit die het wel kan.", model=rt.dev.model, reason=t(self.requires_text)), "info")
        elif self.cap_banner.isVisible():
            self.cap_banner.hide()

    # hooks
    def on_frame(self, rt):
        """Called ~60x per second while the page is visible. rt = PadRuntime or None."""

    def on_profile_loaded(self):
        """The active profile changed (switch or import): refresh anything not bound via ctx.bind."""
