"""Windows' own icon font: Segoe Fluent Icons (Windows 11), or Segoe MDL2 Assets (Windows 10)."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap

# Code points shared by both fonts.
SEARCH, PASTE, COPY, PIN, UNPIN, EDIT, DELETE, MORE, SETTINGS = "", "", "", "", "", \
    "", "", "", ""
LINK, MAIL, CODE, FOLDER, PHOTO, COLOR, TEXT, TAG, PHONE = "", "", "", "", "", \
    "", "", "", ""
CHART, LOCK, VIEW, HIDE, QR, GLOBE, KEYBOARD, CROP, NOTE = "", "", "", "", "", \
    "", "", "", ""
CHECK, CLOSE, SAVE, HISTORY, STAR, BULB, DOCUMENT, GRID, LIST = "", "", "", "", "", \
    "", "", "", ""
OPEN, BACKUP, RESTORE, PAUSE, POWER, HELP, SNIPPET, MARK = "", "", "", "", "", \
    "", "", ""

KIND_GLYPHS = {"text": TEXT, "link": LINK, "email": MAIL, "color": COLOR, "code": CODE, "path": FOLDER,
               "image": PHOTO, "snippet": TAG, "files": DOCUMENT}

_FAMILY: list = []


def family() -> str | None:
    """The installed icon font, or None (then no icons are drawn)."""
    if not _FAMILY:
        fams = set(QFontDatabase.families())
        _FAMILY.append(next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in fams), None))
    return _FAMILY[0]


def font(size: float) -> QFont:
    f = QFont(family() or "")
    f.setPointSizeF(size)
    return f


def pixmap(glyph: str, color: str, px: int = 16, dpr: float = 2.0) -> QPixmap:
    pm = QPixmap(int(px * dpr), int(px * dpr))
    pm.fill(Qt.transparent)
    if family():
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        f = QFont(family())
        f.setPixelSize(int(px * dpr * 0.8))
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(QRectF(0, 0, px * dpr, px * dpr), int(getattr(Qt.AlignCenter, "value", Qt.AlignCenter)), glyph)
        p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def icon(glyph: str, color: str, px: int = 16) -> QIcon:
    if not family():
        return QIcon()
    return QIcon(pixmap(glyph, color, px))


def draw(p: QPainter, rect: QRectF, glyph: str, color: str, size: float = 11) -> bool:
    """Paint a glyph centred in rect. Returns False when no icon font is installed."""
    if not family():
        return False
    p.save()
    p.setFont(font(size))
    p.setPen(QColor(color))
    p.drawText(rect, int(getattr(Qt.AlignCenter, "value", Qt.AlignCenter)), glyph)
    p.restore()
    return True
