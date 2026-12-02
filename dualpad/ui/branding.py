"""The DualPad logo, drawn in code (no fonts or third-party artwork), so the window icon, the tray icon,
the .exe icon and the images in the README are all the same picture."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap, QTransform

from .pad_drawing import PS_BODY, _body

TOP = QColor("#7d9cff")
BOTTOM = QColor("#4b56d9")


def draw_logo(p, rect):
    """Paint the logo into `rect` (square) on painter `p`."""
    s = rect.width()
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(rect.topLeft())

    # tile
    g = QLinearGradient(0, 0, s, s)
    g.setColorAt(0, TOP)
    g.setColorAt(1, BOTTOM)
    tile = QPainterPath()
    tile.addRoundedRect(QRectF(0, 0, s, s), s * 0.23, s * 0.23)
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawPath(tile)
    # soft highlight on the upper half
    hl = QLinearGradient(0, 0, 0, s * 0.55)
    hl.setColorAt(0, QColor(255, 255, 255, 46))
    hl.setColorAt(1, QColor(255, 255, 255, 0))
    p.setBrush(hl)
    p.drawPath(tile)

    # controller silhouette (the same outline the app draws), centred
    body = _body(**PS_BODY)                       # 440 x 290 design space, body spans y 60..280
    br = body.boundingRect()
    scale = s * 0.80 / br.width()
    tr = QTransform()
    tr.translate(s / 2, s * 0.53)
    tr.scale(scale, scale)
    tr.translate(-br.center().x(), -br.center().y())
    shape = tr.map(body)

    # cut-outs: two sticks, a d-pad and four face buttons, in the tile colour
    holes = QPainterPath()
    for cx, cy, r in ((168, 180, 27), (272, 180, 27)):
        holes.addEllipse(QPointF(cx, cy), r, r)
    for x, y, w, h in ((96, 104, 22, 50), (82, 118, 50, 22)):
        holes.addRoundedRect(QRectF(x, y, w, h), 6, 6)
    for dx, dy in ((0, -22), (0, 22), (-22, 0), (22, 0)):
        holes.addEllipse(QPointF(332 + dx, 128 + dy), 10, 10)
    shape = shape.subtracted(tr.map(holes))

    p.setBrush(QColor(0, 0, 0, 40))                # small shadow for depth
    p.drawPath(shape.translated(0, s * 0.02))
    p.setBrush(QColor("white"))
    p.drawPath(shape)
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
