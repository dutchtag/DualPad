"""Switching the language rebuilds the window in that language, keeps the engine and saves the choice."""

import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

from dualpad.core import i18n, profiles  # noqa: E402
from dualpad.core.engine import Engine  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)


def pump(ms=50):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()


class LanguageSwitchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.patches = [mock.patch.object(profiles, "APP_DIR", d),
                        mock.patch.object(profiles, "PROFILE_DIR", os.path.join(d, "profiles")),
                        mock.patch.object(profiles, "SETTINGS_FILE", os.path.join(d, "settings.json")),
                        mock.patch.object(Engine, "scan", lambda self: None)]     # no hardware in tests
        for p in self.patches:
            p.start()
        i18n.set_language("nl")
        self.engine = Engine()

    def tearDown(self):
        self.engine.shutdown()
        for p in reversed(self.patches):
            p.stop()
        i18n.set_language("nl")
        i18n.misses.clear()
        self.tmp.cleanup()

    def test_switch_rebuilds_window_in_new_language(self):
        from dualpad.ui.main_window import WindowManager
        wm = WindowManager(self.engine)
        wm.win.show()
        pump()
        first = wm.win
        self.assertEqual(first.pages["overview"].title_label.text(), "Overzicht")

        first.pages["settings"]._set_language("en")      # what clicking 'English' does
        pump()
        self.assertIsNot(wm.win, first)
        self.assertEqual(wm.win.pages["overview"].title_label.text(), "Overview")
        self.assertEqual(wm.win.nav["help"].text_, "Solutions")
        self.assertEqual(wm.win.current, "settings")     # you stay on the settings page
        self.assertTrue(first.quitting)                  # old window retired
        self.assertEqual(len(self.engine.listeners), 1)  # and no longer listening to the engine
        self.assertEqual(profiles.load_settings()["language"], "en")

        wm.win.pages["settings"]._set_language("tr")
        pump()
        self.assertEqual(wm.win.pages["overview"].title_label.text(), "Genel bakış")
        self.assertEqual(wm.win.pages["settings"].lang.value(), "tr")
        self.assertEqual(len(self.engine.listeners), 1)

        wm.win.pages["settings"]._set_language("nl")
        pump()
        self.assertEqual(wm.win.pages["overview"].title_label.text(), "Overzicht")
        wm.win.retire()

    def test_default_profile_name_is_shown_translated_but_stored_in_dutch(self):
        i18n.set_language("en")
        self.assertEqual(profiles.display_name(profiles.DEFAULT_NAME), "Default")
        self.assertEqual(profiles.display_name("Racing"), "Racing")
        self.assertEqual(self.engine.profile["name"], "Standaard")


if __name__ == "__main__":
    unittest.main()
