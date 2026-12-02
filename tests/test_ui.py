import os
import sys
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from dualpad.ui.pad_drawing import PadDrawing  # noqa: E402
from dualpad.ui.widgets import SettingRow, Toggle  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)


def pump(ms):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()


class ToggleTests(unittest.TestCase):
    def test_toggle_stays_in_place_when_clicked(self):
        """Regression: the knob animation used to animate the widget's own 'pos' and fling it left."""
        t = Toggle()
        row = SettingRow("Titel", "Uitleg", t)
        row.resize(600, 60)
        row.show()
        pump(50)
        before = t.geometry()
        changes = []
        t.changed.connect(changes.append)
        QTest.mouseClick(t, Qt.LeftButton)
        pump(300)
        self.assertEqual(t.geometry(), before)
        self.assertTrue(t.isChecked())
        self.assertEqual(changes, [True])
        self.assertAlmostEqual(t._pos, 1.0)


class DrawingTests(unittest.TestCase):
    def test_hit_test_finds_buttons_on_every_model(self):
        for model, key, point in (("dualsense", "cross", (332, 153)), ("ds4", "touchpad", (220, 100)),
                                  ("xbox", "ps", (220, 88))):
            d = PadDrawing(model, interactive=True)
            d.resize(440, 290)
            self.assertEqual(d.key_at(QPoint(*point)), key, model)

    def test_click_emits_key(self):
        d = PadDrawing("xbox", interactive=True)
        d.resize(440, 290)
        got = []
        d.clicked.connect(got.append)
        QTest.mouseClick(d, Qt.LeftButton, pos=QPoint(318, 145))
        self.assertEqual(got, ["cross"])        # the A button on an Xbox controller


if __name__ == "__main__":
    unittest.main()
