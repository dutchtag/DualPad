"""The DualPad logo, drawn in code (no fonts or third-party artwork), so the window icon, the tray icon,
the .exe icon and the images in the README are all the same picture.

Design: a dark tile with a violet-to-cyan glow and a controller drawn as a bold line, with two
stick dots in the brand gradient ("dual")."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient, QTransform)

from .pad_drawing import PS_BODY, _body

VIOLET = QColor("#8b5cf6")
CYAN = QColor("#22d3ee")
TILE_TOP = QColor("#1b1d33")
TILE_BOTTOM = QColor("#0d0f1c")


def _brand_gradient(x1, y1, x2, y2):
    g = QLinearGradient(x1, y1, x2, y2)
    g.setColorAt(0, VIOLET)
    g.setColorAt(1, CYAN)
    return g


def draw_logo(p, rect):
    """Paint the logo into `rect` (square) on painter `p`."""
    s = rect.width()
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(rect.topLeft())

    # dark tile with a soft coloured glow behind the controller
    tile = QPainterPath()
    tile.addRoundedRect(QRectF(0, 0, s, s), s * 0.23, s * 0.23)
    bg = QLinearGradient(0, 0, 0, s)
    bg.setColorAt(0, TILE_TOP)
    bg.setColorAt(1, TILE_BOTTOM)
    p.setPen(Qt.NoPen)
    p.setBrush(bg)
    p.drawPath(tile)
    glow = QRadialGradient(QPointF(s * 0.5, s * 0.55), s * 0.55)
    glow.setColorAt(0, QColor(123, 92, 255, 120))
    glow.setColorAt(0.6, QColor(34, 211, 238, 35))
    glow.setColorAt(1, QColor(0, 0, 0, 0))
    p.setBrush(glow)
    p.drawPath(tile)

    # controller outline (same outline the app draws), centred
    body = _body(**PS_BODY)
    br = body.boundingRect()
    scale = s * 0.74 / br.width()
    tr = QTransform()
    tr.translate(s / 2, s * 0.54)
    tr.scale(scale, scale)
    tr.translate(-br.center().x(), -br.center().y())
    shape = tr.map(body)
    line = max(1.2, s * 0.062)
    sb = shape.boundingRect()
    brand = _brand_gradient(sb.left(), sb.top(), sb.right(), sb.bottom())   # full violet-to-cyan over the pad
    pen = QPen(brand, line)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setBrush(Qt.NoBrush)
    p.setPen(pen)
    p.drawPath(shape)

    # the two sticks: solid dots, the 'dual' in DualPad
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("white"))
    for cx in (174, 266):
        c = tr.map(QPointF(cx, 150))
        p.drawEllipse(c, s * 0.06, s * 0.06)
    # small d-pad and face-button hints, only where there is room for them
    if s >= 48:
        p.setBrush(brand)
        d = tr.map(QPointF(108, 126))
        arm, w = s * 0.055, s * 0.022
        p.drawRoundedRect(QRectF(d.x() - w, d.y() - arm, 2 * w, 2 * arm), w * 0.6, w * 0.6)
        p.drawRoundedRect(QRectF(d.x() - arm, d.y() - w, 2 * arm, 2 * w), w * 0.6, w * 0.6)
        for dx, dy in ((0, -20), (0, 20), (-20, 0), (20, 0)):
            f = tr.map(QPointF(332 + dx, 126 + dy))
            p.drawEllipse(f, s * 0.019, s * 0.019)
    p.restore()


def logo_image(size):
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    draw_logo(p, QRectF(0, 0, size, size))
    p.end()
    return img


def app_icon():
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(QPixmap.fromImage(logo_image(size)))
    return icon
