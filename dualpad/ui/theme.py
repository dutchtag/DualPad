"""Colours, fonts, icons and the application stylesheet."""

from PySide6.QtGui import QColor, QFont

BG = "#0d0f13"
SIDEBAR = "#111418"
SURFACE = "#15191f"
SURFACE_2 = "#1b2027"
SURFACE_3 = "#222831"
BORDER = "#232931"
BORDER_STRONG = "#2e3540"
TEXT = "#e9ebf0"
TEXT_2 = "#a4acba"
TEXT_3 = "#6c7484"
ACCENT = "#5b8cff"
ACCENT_HOVER = "#7aa1ff"
ACCENT_PRESSED = "#4a78e6"
GOOD = "#3ecf8e"
WARN = "#f5a524"
BAD = "#f05a5a"

FONT = "Segoe UI Variable Text"
FONT_DISPLAY = "Segoe UI Variable Display"
ICON_FONT = "Segoe Fluent Icons"


class Icon:
    HOME = ""
    GAMEPAD = ""
    SLIDERS = ""
    BOLT = ""
    ROTATE = ""
    TOUCH = ""
    VIBRATE = ""
    BULB = ""
    LIBRARY = ""
    SETTINGS = ""
    ADD = ""
    DELETE = ""
    EDIT = ""
    COPY = ""
    IMPORT = ""
    EXPORT = ""
    REFRESH = ""
    CHECK = ""
    WARNING = ""
    INFO = ""
    BLUETOOTH = ""
    USB = ""
    POWER = ""
    MOUSE = ""
    SHIELD = ""
    FOLDER = ""
    PLAY = ""
    SPEED = ""
    TARGET = ""
    HIDE = ""
    VIEW = ""
    COLOR = ""
    APPS = ""
    DOWNLOAD = ""
    CHEVRON = ""
    LINK = ""
    PULSE = ""
    VOLUME = ""
    BATTERY = ""
    GLOBE = ""
    HELP = ""
    SEARCH = ""
    CHEVRON_DOWN = ""
    CHEVRON_RIGHT = ""


def font(size=10, weight=QFont.Normal, display=False):
    f = QFont(FONT_DISPLAY if display else FONT)
    f.setPointSizeF(size)
    f.setWeight(QFont.Weight(weight) if isinstance(weight, int) else weight)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def icon_font(size=12):
    f = QFont(ICON_FONT)
    f.setPointSizeF(size)
    return f


def qcolor(hex_or_rgb, alpha=None):
    c = QColor(hex_or_rgb) if isinstance(hex_or_rgb, str) else QColor(*hex_or_rgb)
    if alpha is not None:
        c.setAlphaF(alpha)
    return c


STYLESHEET = f"""
* {{
    font-family: "{FONT}";
    font-size: 10pt;
    color: {TEXT};
    outline: none;
}}
QMainWindow, #content {{ background: {BG}; }}
QToolTip {{
    background: {SURFACE_3}; color: {TEXT}; border: 1px solid {BORDER_STRONG};
    padding: 6px 8px; border-radius: 6px;
}}

/* ---------- sidebar ---------- */
#sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
#brand {{ font-family: "{FONT_DISPLAY}"; font-size: 13pt; font-weight: 600; }}
#brandSub {{ color: {TEXT_3}; font-size: 8.5pt; }}
#navSection {{ color: {TEXT_3}; font-size: 8pt; font-weight: 600; letter-spacing: 0.6px;
              padding: 14px 14px 4px 14px; }}

/* ---------- page ---------- */
#pageTitle {{ font-family: "{FONT_DISPLAY}"; font-size: 19pt; font-weight: 600; }}
#pageSubtitle {{ color: {TEXT_2}; font-size: 10pt; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}

#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; }}
#cardTitle {{ font-family: "{FONT_DISPLAY}"; font-size: 11.5pt; font-weight: 600; }}
#cardSubtitle {{ color: {TEXT_3}; font-size: 9pt; }}
#rowTitle {{ font-size: 10pt; }}
#rowDesc {{ color: {TEXT_3}; font-size: 9pt; }}
#divider {{ background: {BORDER}; max-height: 1px; min-height: 1px; border: none; }}
#muted {{ color: {TEXT_3}; }}
#secondary {{ color: {TEXT_2}; }}
#statValue {{ font-family: "{FONT_DISPLAY}"; font-size: 17pt; font-weight: 600; }}
#statLabel {{ color: {TEXT_3}; font-size: 8.5pt; font-weight: 600; letter-spacing: 0.5px; }}
#valueLabel {{ color: {TEXT_2}; font-size: 9.5pt; }}

/* ---------- buttons ---------- */
QPushButton {{
    background: {SURFACE_2}; border: 1px solid {BORDER_STRONG}; border-radius: 8px;
    padding: 7px 14px; color: {TEXT};
}}
QPushButton:hover {{ background: {SURFACE_3}; border-color: #3a4250; }}
QPushButton:pressed {{ background: {SURFACE}; }}
QPushButton:disabled {{ color: {TEXT_3}; background: {SURFACE}; border-color: {BORDER}; }}
QPushButton#primary {{ background: {ACCENT}; border: 1px solid {ACCENT}; color: white; font-weight: 600; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; }}
QPushButton#primary:pressed {{ background: {ACCENT_PRESSED}; }}
QPushButton#danger {{ color: {BAD}; }}
QPushButton#danger:hover {{ background: rgba(240,90,90,0.12); border-color: rgba(240,90,90,0.5); }}
QPushButton#ghost {{ background: transparent; border: 1px solid transparent; color: {TEXT_2}; }}
QPushButton#ghost:hover {{ background: {SURFACE_2}; color: {TEXT}; }}

/* ---------- inputs ---------- */
QComboBox, QLineEdit, QSpinBox {{
    background: {SURFACE_2}; border: 1px solid {BORDER_STRONG}; border-radius: 8px;
    padding: 6px 10px; min-height: 20px; selection-background-color: {ACCENT};
}}
QComboBox:hover, QLineEdit:hover {{ border-color: #3a4250; }}
QComboBox:focus, QLineEdit:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: none; }}
QComboBox QAbstractItemView {{
    background: {SURFACE_2}; border: 1px solid {BORDER_STRONG}; border-radius: 8px; padding: 4px;
    selection-background-color: rgba(91,140,255,0.22); selection-color: {TEXT};
}}
QComboBox QAbstractItemView::item {{ min-height: 26px; padding: 2px 8px; border-radius: 5px; }}

QSlider::groove:horizontal {{ height: 4px; background: {SURFACE_3}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: white; width: 10px; margin: -6px 0; border-radius: 8px;
    border: 3px solid {ACCENT};
}}
QSlider {{ min-height: 18px; }}
QSlider::handle:horizontal:hover {{ border-color: {ACCENT_HOVER}; }}
QSlider::sub-page:horizontal:disabled {{ background: {BORDER_STRONG}; }}
QSlider::handle:horizontal:disabled {{ border-color: {BORDER_STRONG}; }}

QListWidget {{
    background: transparent; border: none; padding: 0;
}}
QListWidget::item {{ border-radius: 8px; padding: 9px 10px; margin: 1px 0; color: {TEXT_2}; }}
QListWidget::item:hover {{ background: {SURFACE_2}; color: {TEXT}; }}
QListWidget::item:selected {{ background: rgba(91,140,255,0.16); color: {TEXT}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {BORDER_STRONG}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #3d4553; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QPlainTextEdit {{
    background: {BG}; border: 1px solid {BORDER}; border-radius: 8px; padding: 8px;
    font-family: "Cascadia Mono", "Consolas"; font-size: 9pt; color: {TEXT_2};
}}

QMenu {{ background: {SURFACE_2}; border: 1px solid {BORDER_STRONG}; border-radius: 8px; padding: 5px; }}
QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 5px; }}
QMenu::item:selected {{ background: rgba(91,140,255,0.2); }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 6px; }}

QDialog {{ background: {SURFACE}; }}
QMessageBox {{ background: {SURFACE}; }}
QMessageBox QLabel {{ color: {TEXT}; }}
#banner {{ border-radius: 10px; }}
"""
