"""Shared look: palette, fonts, icons, styles and small helpers used by every window."""

from __future__ import annotations

import os
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap

from . import themes, winapi
from .classify import CODE, COLOR, EMAIL, IMAGE, LINK, PATH, TEXT

SNIPPET = "snippet"

DATA = winapi.data_dir()
DB_PATH = os.path.join(DATA, "clipvault.db")
SETTINGS_PATH = os.path.join(DATA, "settings.json")
LOG_PATH = os.path.join(DATA, "error.log")

KIND_LABELS = {TEXT: "Text", LINK: "Link", EMAIL: "Email", COLOR: "Colour", CODE: "Code", PATH: "Path",
               IMAGE: "Image", SNIPPET: "Snippet"}
FILTERS = [("All", "all"), ("Pinned", "pinned"), ("Snippets", SNIPPET), ("Text", TEXT), ("Links", LINK),
           ("Code", CODE), ("Images", IMAGE), ("Colours", COLOR), ("Emails", EMAIL), ("Paths", PATH)]
MONO_KINDS = {CODE, PATH}
ROLE_ID = Qt.ItemDataRole.UserRole.value + 1

# The current palette. apply_palette() swaps it; everything reads P[...] at paint time.
P: dict = {}
MOTION = {"on": True}


def apply_palette(pal: dict) -> None:
    P.clear()
    P.update(pal)


apply_palette(themes.THEMES["Riso Night"])


def kind_color(kind: str) -> str:
    if kind == SNIPPET:
        return P["ACCENT"]
    return P["kinds"].get(kind, P["MUTED"])


def kv(x) -> int:
    """Qt enum -> int, whichever enum flavour this PySide6 build uses."""
    return x if isinstance(x, int) else int(getattr(x, "value", x))


def ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    c = 2.2
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def fluent() -> bool:
    """Windows-style (Fluent) look, as opposed to the playful Riso print look."""
    return P.get("style") != "riso"


def families() -> list[str]:
    if fluent():
        return ["Segoe UI Variable Text", "Segoe UI"]
    return ["Bahnschrift", "Segoe UI Variable Text", "Segoe UI"]  # printed-label voice for Riso


def css_family() -> str:
    return ", ".join(f'"{f}"' for f in families())


def ui_font(size: float, weight=None, mono: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(["Cascadia Mono", "Consolas"] if mono else families())
    f.setPointSizeF(size)
    if weight is not None:
        f.setWeight(weight)
    return f


def log_error(text: str) -> None:
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("\n[%Y-%m-%d %H:%M:%S]\n") + text)
    except OSError:
        pass


def split_image_text(clip) -> str:
    parts = (clip.text or "").split("\n", 1)
    return parts[1].strip() if len(parts) > 1 else ""


# --------------------------------------------------------------------- icon
def icon_pixmap(size: int = 256, accent: str | None = None, ink: str | None = None) -> QPixmap:
    """The ClipVault mark: a tile in the accent colour holding a small stack of clips."""
    from PySide6.QtGui import QLinearGradient
    accent = accent or P["ACCENT"]
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    s = size / 64
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QColor(themes.mix(accent, "#ffffff", 0.12)))
    grad.setColorAt(1, QColor(themes.mix(accent, "#000000", 0.28)))
    p.setBrush(grad)
    p.drawRoundedRect(QRectF(2 * s, 2 * s, 60 * s, 60 * s), 14 * s, 14 * s)
    white = QColor("#ffffff")
    if size >= 24:  # the stack behind the front card
        for i, alpha in ((2, 70), (1, 130)):
            white.setAlpha(alpha)
            p.setBrush(white)
            p.drawRoundedRect(QRectF((16 + 4 * i) * s, (17 - 4 * i) * s, 30 * s, 34 * s), 4 * s, 4 * s)
    white.setAlpha(255)
    p.setBrush(white)
    p.drawRoundedRect(QRectF(16 * s, 17 * s, 30 * s, 34 * s), 4 * s, 4 * s)
    dark = QColor(themes.mix(accent, "#000000", 0.35))
    p.setBrush(dark)
    p.drawRoundedRect(QRectF(24 * s, 13 * s, 14 * s, 8 * s), 3 * s, 3 * s)
    pen = QPen(QColor(accent), max(1.0, 3.2 * s))
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    for y, end in ((30, 39), (37, 39), (44, 32)):
        p.drawLine(QPointF(22 * s, y * s), QPointF(end * s, y * s))
    p.end()
    return pm


def app_icon(accent: str | None = None, ink: str | None = None) -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 256):
        icon.addPixmap(icon_pixmap(size, accent, ink))
    return icon


def theme_swatch(name: str, w: int = 132, h: int = 78) -> QPixmap:
    """A tiny drawing of the vault in a given theme, for the theme picker."""
    t = themes.resolve(name, winapi.system_dark(), winapi.system_accent())
    pm = QPixmap(w, h)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    if name == themes.AUTO:  # half dark, half light
        dark = themes.windows_theme(True, winapi.system_accent())
        light = themes.windows_theme(False, winapi.system_accent())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(dark["BG"]))
        p.drawRoundedRect(QRectF(0, 0, w, h), 9, 9)
        p.setClipRect(QRectF(w / 2, 0, w / 2, h))
        p.setBrush(QColor(light["BG"]))
        p.drawRoundedRect(QRectF(0, 0, w, h), 9, 9)
        p.setClipping(False)
        t = dark
    else:
        p.setPen(QPen(QColor(t["LINE"]), 1))
        p.setBrush(QColor(t["BG"]))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 9, 9)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t["PANEL"]))
        p.drawRoundedRect(QRectF(w * 0.56, 22, w * 0.4, h - 28), 5, 5)
        p.setBrush(QColor(t["RAISED"]))
        p.drawRoundedRect(QRectF(6, 30, w * 0.47, 14), 4, 4)
        p.setBrush(QColor(t["FAINT"]))
        for i, y in enumerate((36, 52, 64)):
            p.drawRoundedRect(QRectF(16, y - 2, w * (0.3 if i else 0.34), 4), 2, 2)
        p.setBrush(QColor(t["MUTED"]))
        p.drawRoundedRect(QRectF(10, 10, w * 0.5, 5), 2.5, 2.5)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(t["ACCENT"]))
    p.drawRoundedRect(QRectF(6, 32, 2.5, 10), 1.2, 1.2)
    for i in range(3):
        p.drawEllipse(QRectF(w - 14 - i * 11, 8, 7, 7))
    p.end()
    return pm


def app_name(exe: str) -> str:
    name = exe[:-4] if exe.lower().endswith(".exe") else exe
    pretty = {"chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "code": "VS Code",
              "explorer": "Explorer", "notepad": "Notepad", "winword": "Word", "excel": "Excel",
              "powerpnt": "PowerPoint", "discord": "Discord", "slack": "Slack", "telegram": "Telegram",
              "whatsapp": "WhatsApp", "windowsterminal": "Terminal", "cmd": "Command Prompt",
              "pycharm64": "PyCharm", "figma": "Figma", "spotify": "Spotify", "brave": "Brave",
              "opera": "Opera", "snippingtool": "Snipping Tool", "screenclippinghost": "Snipping Tool",
              "clipvault": "ClipVault"}
    return pretty.get(name.lower(), name)


def css_color(text: str) -> str:
    t = (text or "").strip()
    try:
        if t.lower().startswith("rgb"):
            nums = [int(float(n)) for n in t[t.index("(") + 1:t.rindex(")")].split(",")[:3]]
            return "#%02x%02x%02x" % tuple(max(0, min(255, n)) for n in nums)
    except ValueError:
        return P["MUTED"]
    return t


# ------------------------------------------------------------------ styles
def build_style() -> str:
    if fluent():
        return _fluent_style()
    return f"""
QWidget {{ color: {P['FG']}; font-family: {css_family()}; font-size: 9.5pt; }}
#frame {{ background: {P['BG']}; border: 1.5px solid {P['FG'] if not P['dark'] else P['LINE']};
          border-radius: 12px; }}
#top {{ background: transparent; border-bottom: 1.5px dashed {P['LINE']}; }}
#search {{ background: transparent; border: none; font-size: 16pt; padding: 4px 6px; color: {P['FG']};
           selection-background-color: {P['MARK']}; selection-color: #1c2163; }}
#chip {{ background: transparent; color: {P['MUTED']}; border: none; border-radius: 13px;
         padding: 5px 12px; font-size: 9pt; }}
#chip:hover {{ color: {P['FG']}; }}
#chip:checked {{ background: transparent; color: {P['ON_ACCENT']}; font-weight: 600; }}
#keepOpen {{ background: transparent; color: {P['MUTED']}; border: 1.5px solid {P['LINE']}; border-radius: 13px;
             padding: 4px 12px; font-size: 9pt; }}
#keepOpen:hover {{ color: {P['FG']}; border-color: {P['FG']}; }}
#keepOpen:checked {{ background: {P['FG']}; color: {P['BG']}; border-color: {P['FG']}; }}
#list {{ background: transparent; border: none; outline: none; padding-top: 8px; }}
#preview {{ background: {P['PANEL']}; border-left: 1.5px dashed {P['LINE']}; }}
#previewText, #found {{ background: transparent; color: {P['FG']}; border: none;
    selection-background-color: {P['ACCENT']}; selection-color: {P['ON_ACCENT']}; }}
#found {{ background: {P['BG']}; border: 1px solid {P['LINE']}; border-radius: 8px; padding: 4px; }}
#colorValues {{ font-family: "Cascadia Mono", Consolas; font-size: 10.5pt; padding-top: 10px; }}
#muted {{ color: {P['MUTED']}; font-size: 8.5pt; }}
#foot {{ background: transparent; border-top: 1.5px dashed {P['LINE']}; }}
#toast {{ font-size: 8.5pt; }}
QLabel {{ background: transparent; }}
QPushButton {{ background: {P['PANEL']}; color: {P['FG']}; border: 1.5px solid {P['FG'] if not P['dark'] else P['FAINT']};
               border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ background: {P['RAISED']}; }}
QPushButton:pressed {{ background: {P['LINE']}; padding-top: 7px; padding-bottom: 5px; }}
#primary {{ background: {P['ACCENT']}; color: {P['ON_ACCENT']}; border-color: {P['ACCENT']}; font-weight: 600; }}
#primary:hover {{ background: {themes.mix(P['ACCENT'], '#ffffff', 0.15)}; }}
#danger:hover {{ color: {P['DANGER']}; border-color: {P['DANGER']}; }}
#ghost {{ background: transparent; color: {P['MUTED']}; border: none; }}
#ghost:hover {{ color: {P['FG']}; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 0; }}
QScrollBar::handle:vertical {{ background: {P['LINE']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {P['FAINT']}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0;
    background: none; }}
QScrollBar:horizontal {{ height: 0; }}
QToolTip {{ background: {P['RAISED']}; color: {P['FG']}; border: 1px solid {P['LINE']}; padding: 4px; }}
{_common_style()}
"""


def _common_style() -> str:
    return f"""
#linkCard {{ background: {P['BG']}; border: 1px solid {P['LINE']}; border-radius: 10px; }}
#linkTitle {{ font-size: 10.5pt; font-weight: 600; }}
#previewText[editing="true"] {{ background: {P['BG']}; border: 1px solid {P['ACCENT']}; border-radius: 8px;
    padding: 6px; }}
#marks {{ color: {P['ACCENT']}; font-size: 8.5pt; font-weight: 600; }}
QLineEdit#field, QPlainTextEdit#field {{ background: {P['PANEL']}; border: 1px solid {P['LINE']};
    border-radius: 6px; padding: 6px 8px; selection-background-color: {P['ACCENT']};
    selection-color: {P['ON_ACCENT']}; }}
QLineEdit#field:focus, QPlainTextEdit#field:focus {{ border-color: {P['ACCENT']}; }}
QListWidget#side {{ background: {P['PANEL']}; border: 1px solid {P['LINE']}; border-radius: 8px; outline: none;
    padding: 4px; }}
QListWidget#side::item {{ padding: 7px 8px; border-radius: 6px; }}
QListWidget#side::item:selected {{ background: {P['RAISED']}; color: {P['FG']}; }}
#token {{ background: {P['RAISED']}; color: {P['FG']}; border: 1px solid {P['LINE']}; border-radius: 10px;
    padding: 3px 10px; font-size: 8.5pt; }}
#token:hover {{ border-color: {P['ACCENT']}; }}
#langSeg {{ background: transparent; color: {P['MUTED']}; border: 1px solid {P['LINE']}; border-radius: 0;
            padding: 4px 9px; font-size: 8.5pt; font-weight: 600; min-width: 22px; }}
#langSeg:hover {{ color: {P['FG']}; }}
#langSeg:checked {{ background: {P['ACCENT']}; color: {P['ON_ACCENT']}; border-color: {P['ACCENT']}; }}
#fileList {{ background: transparent; border: none; }}
"""


def _fluent_style() -> str:
    """Windows 11 look: quiet neutral surfaces, 1px hairlines, 4-8px corners, the system accent."""
    sub = themes.mix(P["PANEL"], P["FG"], 0.04)
    return f"""
QWidget {{ color: {P['FG']}; font-family: {css_family()}; font-size: 9.5pt; }}
#frame {{ background: {P['BG']}; border: 1px solid {P['LINE']}; border-radius: 8px; }}
#top {{ background: transparent; border-bottom: 1px solid {P['LINE']}; }}
#search {{ background: {P['PANEL']}; border: 1px solid {P['LINE']}; border-bottom: 1px solid {P['FAINT']};
           border-radius: 4px; font-size: 12pt; padding: 7px 10px; color: {P['FG']};
           selection-background-color: {P['ACCENT']}; selection-color: {P['ON_ACCENT']}; }}
#search:focus {{ background: {P['BG'] if P['dark'] else '#ffffff'}; border-bottom: 2px solid {P['ACCENT']}; }}
#chip {{ background: transparent; color: {P['MUTED']}; border: none; border-radius: 4px;
         padding: 5px 10px; font-size: 9pt; }}
#chip:hover {{ color: {P['FG']}; background: {sub}; }}
#chip:checked {{ color: {P['FG']}; font-weight: 600; }}
#keepOpen {{ background: transparent; color: {P['MUTED']}; border: 1px solid {P['LINE']}; border-radius: 4px;
             padding: 5px 10px; font-size: 9pt; }}
#keepOpen:hover {{ color: {P['FG']}; background: {sub}; }}
#keepOpen:checked {{ background: {P['ACCENT']}; color: {P['ON_ACCENT']}; border-color: {P['ACCENT']}; }}
#list {{ background: transparent; border: none; outline: none; padding-top: 6px; }}
#preview {{ background: {P['PANEL']}; border-left: 1px solid {P['LINE']}; border-top-right-radius: 0;
            border-bottom-right-radius: 8px; }}
#previewText, #found {{ background: transparent; color: {P['FG']}; border: none;
    selection-background-color: {P['ACCENT']}; selection-color: {P['ON_ACCENT']}; }}
#found {{ background: {P['BG']}; border: 1px solid {P['LINE']}; border-radius: 4px; padding: 4px; }}
#colorValues {{ font-family: "Cascadia Mono", Consolas; font-size: 10.5pt; padding-top: 10px; }}
#muted {{ color: {P['MUTED']}; font-size: 8.5pt; }}
#foot {{ background: transparent; border-top: 1px solid {P['LINE']}; }}
#toast {{ font-size: 8.5pt; }}
QLabel {{ background: transparent; }}
QPushButton {{ background: {sub}; color: {P['FG']}; border: 1px solid {P['LINE']};
               border-bottom: 1px solid {themes.mix(P['LINE'], P['FG'], 0.12)}; border-radius: 4px;
               padding: 5px 14px; }}
QPushButton:hover {{ background: {themes.mix(P['PANEL'], P['FG'], 0.07)}; }}
QPushButton:pressed {{ background: {P['PANEL']}; color: {P['MUTED']}; }}
#primary {{ background: {P['ACCENT']}; color: {P['ON_ACCENT']}; border: 1px solid {P['ACCENT']};
            border-bottom: 1px solid {themes.mix(P['ACCENT'], '#000000', 0.25)}; font-weight: 600; }}
#primary:hover {{ background: {themes.mix(P['ACCENT'], P['BG'], 0.1)}; }}
#primary:pressed {{ background: {themes.mix(P['ACCENT'], P['BG'], 0.2)}; color: {P['ON_ACCENT']}; }}
#danger:hover {{ color: {P['DANGER']}; }}
#ghost {{ background: transparent; color: {P['MUTED']}; border: none; }}
#ghost:hover {{ color: {P['FG']}; background: {sub}; }}
QScrollBar:vertical {{ background: transparent; width: 6px; margin: 4px 1px; }}
QScrollBar::handle:vertical {{ background: {P['FAINT']}; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0;
    background: none; }}
QScrollBar:horizontal {{ height: 0; }}
QToolTip {{ background: {P['PANEL']}; color: {P['FG']}; border: 1px solid {P['LINE']}; padding: 4px; }}
{_common_style()}
"""


def build_menu_style() -> str:
    return f"""
QMenu {{ background: {P['PANEL']}; color: {P['FG']}; border: 1px solid {P['LINE']}; border-radius: 8px;
         padding: 5px; font-family: {css_family()}; font-size: 9.5pt; }}
QMenu::item {{ padding: 6px 26px 6px 14px; border-radius: 5px; }}
QMenu::item:selected {{ background: {P['RAISED']}; }}
QMenu::item:disabled {{ color: {P['FAINT']}; }}
QMenu::separator {{ height: 1px; background: {P['LINE']}; margin: 5px 8px; }}
QMenu::indicator {{ width: 12px; height: 12px; margin-left: 4px; }}
"""


def build_dialog_style() -> str:
    return f"""
QDialog {{ background: {P['BG']}; }}
#dialogTitle {{ font-size: 16pt; font-weight: 600; }}
#section {{ color: {P['ACCENT']}; font-size: 9pt; font-weight: 600; padding-top: 6px; }}
#themeCard {{ background: {P['PANEL']}; border: 1px solid {P['LINE']}; border-radius: 10px; padding: 8px;
              color: {P['MUTED']}; font-size: 8.5pt; }}
#themeCard:hover {{ border-color: {P['FAINT']}; color: {P['FG']}; }}
#themeCard:checked {{ border: 2px solid {P['ACCENT']}; color: {P['FG']}; }}
QComboBox, QSpinBox, QPlainTextEdit {{ background: {P['PANEL']}; border: 1px solid {P['LINE']};
    border-radius: 6px; padding: 5px 8px; selection-background-color: {P['ACCENT']};
    selection-color: {P['ON_ACCENT']}; }}
QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border-color: {P['ACCENT']}; }}
QComboBox QAbstractItemView {{ background: {P['PANEL']}; border: 1px solid {P['LINE']};
    selection-background-color: {P['RAISED']}; }}
QCheckBox {{ spacing: 8px; }}
"""


def pixmap_from_bytes(data: bytes | None, size: int = 0) -> QPixmap | None:
    if not data:
        return None
    pm = QPixmap()
    if not pm.loadFromData(data) or pm.isNull():
        return None
    if size:
        pm = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return pm


def palette_for_web() -> dict:
    return {k: v for k, v in P.items() if isinstance(v, str)}
