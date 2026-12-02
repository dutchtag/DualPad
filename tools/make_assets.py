"""Generate the logo files in assets/: icon.ico (for the .exe), logo.png and banner.png (for GitHub).

Run: python tools/make_assets.py
"""

import io
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from dualpad.ui.branding import draw_logo, logo_image  # noqa: E402

OUT = os.path.join(ROOT, "assets")


def png_bytes(img):
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def write_ico(path, sizes=(16, 20, 24, 32, 40, 48, 64, 128, 256)):
    """Multi-size .ico with PNG-compressed entries (supported since Windows Vista)."""
    blobs = [png_bytes(logo_image(s)) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = b""
    for s, blob in zip(sizes, blobs):
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
    with open(path, "wb") as f:
        f.write(header + entries + b"".join(blobs))


def banner(path, w=1280, h=400):
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, QColor("#0f1218"))
    g.setColorAt(1, QColor("#161b26"))
    p.fillRect(img.rect(), g)
    draw_logo(p, QRectF(110, 90, 220, 220))
    p.setPen(QColor("#e9ebf0"))
    f = QFont("Segoe UI Variable Display")
    f.setPixelSize(96)
    f.setWeight(QFont.DemiBold)
    p.setFont(f)
    p.drawText(QRectF(380, 100, 860, 120), Qt.AlignLeft | Qt.AlignVCenter, "DualPad")
    f.setPixelSize(30)
    f.setWeight(QFont.Normal)
    p.setFont(f)
    p.setPen(QColor("#a4acba"))
    p.drawText(QRectF(384, 215, 860, 50), Qt.AlignLeft | Qt.AlignVCenter,
               "Your PlayStation and Xbox controller on Windows")
    f.setPixelSize(22)
    p.setFont(f)
    p.setPen(QColor("#7d9cff"))
    p.drawText(QRectF(384, 262, 860, 40), Qt.AlignLeft | Qt.AlignVCenter,
               "Adaptive triggers  ·  haptics  ·  gyro  ·  1000 Hz  ·  remapping")
    p.end()
    img.save(path)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    os.makedirs(OUT, exist_ok=True)
    write_ico(os.path.join(OUT, "icon.ico"))
    logo_image(512).save(os.path.join(OUT, "logo.png"))
    banner(os.path.join(OUT, "banner.png"))
    # a preview sheet with the small sizes, to check they stay readable
    sheet = QImage(560, 300, QImage.Format_ARGB32_Premultiplied)
    sheet.fill(QColor("#15191f"))
    p = QPainter(sheet)
    x = 20
    for s in (16, 24, 32, 48, 64, 128, 256):
        p.drawImage(x, 20, logo_image(s))
        x += s + 16
    p.end()
    sheet.save(os.path.join(OUT, "_preview.png"))
    print("assets written to", OUT)
