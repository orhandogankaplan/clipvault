"""Sticky notes, the screen text grabber, the shortcut sheet, the welcome tour and the TR | EN switch."""

from __future__ import annotations

import time

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer, \
    QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
                               QPlainTextEdit, QPushButton, QSizeGrip, QSizePolicy, QVBoxLayout, QWidget)

from . import icons
from .i18n import _, is_tr
from .ui import KIND_LABELS, MOTION, P, ease_out, kind_color, kv, pixmap_from_bytes, ui_font


# ------------------------------------------------------------------ TR | EN
class LangSwitch(QWidget):
    """Always-visible language switch. changed('tr' | 'en')."""
    changed = Signal(str)

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.buttons = {}
        for code, label in (("tr", "TR"), ("en", "EN")):
            b = QPushButton(label)
            b.setObjectName("langSeg")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip("Türkçe" if code == "tr" else "English")
            b.clicked.connect(lambda _c=False, c=code: self._pick(c))
            lay.addWidget(b)
            self.buttons[code] = b
        self.sync()

    def sync(self):
        cur = "tr" if is_tr() else "en"
        for code, b in self.buttons.items():
            b.setChecked(code == cur)

    def _pick(self, code: str):
        self.sync()
        if code != ("tr" if is_tr() else "en"):
            self.changed.emit(code)


# ----------------------------------------------------------------- sticky
class StickyNote(QWidget):
    """A clip pinned to the screen: always on top, draggable, resizable."""
    closed = Signal(int)
    moved = Signal(int)
    copy_requested = Signal(int)

    def __init__(self, clip, geometry: QRect | None = None):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.clip_id = clip.id
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("ClipVault")
        self._drag = None
        frame = QWidget(self)
        frame.setObjectName("sticky")
        frame.setAttribute(Qt.WA_StyledBackground, True)
        shadow = QGraphicsDropShadowEffect(frame)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 110))
        frame.setGraphicsEffect(shadow)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 14)
        outer.addWidget(frame)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(10, 6, 6, 4)
        lay.setSpacing(4)
        head = QHBoxLayout()
        title = QLabel(_(KIND_LABELS.get(clip.kind, clip.kind)))
        title.setStyleSheet(f"color: {kind_color(clip.kind)}; font-size: 8.5pt; font-weight: 600;")
        head.addWidget(title, 1)
        for glyph, tip, slot in ((icons.COPY, _("Copy"), lambda: self.copy_requested.emit(self.clip_id)),
                                 (icons.CLOSE, _("Close"), self.close)):
            b = QPushButton()
            b.setObjectName("ghost")
            b.setIcon(icons.icon(glyph, P["MUTED"], 14))
            if not icons.family():
                b.setText("⧉" if glyph == icons.COPY else "×")
            b.setToolTip(tip)
            b.setFixedSize(26, 22)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(slot)
            head.addWidget(b)
        lay.addLayout(head)
        if clip.kind == "image" and clip.image:
            self.body = QLabel()
            self.body.setAlignment(Qt.AlignCenter)
            self.body.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
            self._pm = pixmap_from_bytes(clip.image)
        else:
            self.body = QPlainTextEdit(clip.text or "")
            self.body.setReadOnly(True)
            self.body.setFrameShape(QPlainTextEdit.NoFrame)
            self._pm = None
        lay.addWidget(self.body, 1)
        grip = QSizeGrip(frame)
        lay.addWidget(grip, 0, Qt.AlignRight | Qt.AlignBottom)
        self.setStyleSheet(f"""
            #sticky {{ background: {P['PANEL']}; border: 1px solid {P['LINE']}; border-radius: 8px; }}
            QLabel, QPlainTextEdit {{ background: transparent; color: {P['FG']}; border: none; font-size: 10pt; }}
            #ghost {{ background: transparent; border: none; color: {P['MUTED']}; border-radius: 4px; }}
            #ghost:hover {{ background: {P['RAISED']}; }}
        """)
        if geometry is not None and geometry.isValid():
            self.setGeometry(geometry)
        else:
            self.resize(300, 220)
            c = QGuiApplication.primaryScreen().availableGeometry()
            self.move(c.right() - 340, c.top() + 60)
        if MOTION["on"]:
            self.setWindowOpacity(0.0)
            QTimer.singleShot(0, self._fade_in)

    def _fade_in(self):
        a = QPropertyAnimation(self, b"windowOpacity", self)
        a.setDuration(220)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.start()
        self._a = a

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._pm is not None:
            self.body.setPixmap(self._pm.scaled(self.body.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.moved.emit(self.clip_id)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.moved.emit(self.clip_id)

    def closeEvent(self, e):
        self.closed.emit(self.clip_id)
        super().closeEvent(e)


# ------------------------------------------------------------ screen grab
class GrabOverlay(QWidget):
    """One screen frozen and dimmed; drag a box over the text you want."""
    picked = Signal(QImage)
    cancelled = Signal()

    def __init__(self, screen, shot: QPixmap):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.shot = shot
        self.setGeometry(screen.geometry())
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.start: QPoint | None = None
        self.end: QPoint | None = None
        self.t0 = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(16)

    def keyPressEvent(self, e):
        if e.key() == kv(Qt.Key_Escape):
            self.cancelled.emit()

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.cancelled.emit()
            return
        self.start = self.end = e.position().toPoint()

    def mouseMoveEvent(self, e):
        if self.start is not None:
            self.end = e.position().toPoint()

    def mouseReleaseEvent(self, e):
        if self.start is None:
            return
        r = QRect(self.start, e.position().toPoint()).normalized()
        self.start = self.end = None
        if r.width() < 6 or r.height() < 6:
            return
        dpr = self.shot.devicePixelRatio()
        crop = self.shot.copy(QRect(int(r.x() * dpr), int(r.y() * dpr), int(r.width() * dpr), int(r.height() * dpr)))
        self.picked.emit(crop.toImage())

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawPixmap(self.rect(), self.shot)
        fade = ease_out((time.monotonic() - self.t0) / 0.2) if MOTION["on"] else 1.0
        p.fillRect(self.rect(), QColor(0, 0, 0, int(115 * fade)))
        if self.start is not None and self.end is not None:
            r = QRect(self.start, self.end).normalized()
            dpr = self.shot.devicePixelRatio()
            p.drawPixmap(r, self.shot, QRectF(r.x() * dpr, r.y() * dpr, r.width() * dpr, r.height() * dpr))
            p.setPen(QPen(QColor(P["ACCENT"]), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(r).adjusted(-1, -1, 1, 1))
            label = f"{r.width()} × {r.height()}"
            p.setFont(ui_font(8.5))
            tw = p.fontMetrics().horizontalAdvance(label) + 14
            tag = QRectF(r.left(), max(0, r.top() - 24), tw, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(P["ACCENT"]))
            p.drawRoundedRect(tag, 4, 4)
            p.setPen(QColor(P["ON_ACCENT"]))
            p.drawText(tag, kv(Qt.AlignCenter), label)
        hint = _("Drag over the text you want to copy. Esc cancels.")
        p.setFont(ui_font(10.5))
        tw = p.fontMetrics().horizontalAdvance(hint) + 40
        box = QRectF((self.width() - tw) / 2, 28 - 12 * (1 - fade), tw, 38)
        p.setOpacity(fade)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(P["PANEL"]))
        p.drawRoundedRect(box, 19, 19)
        p.setPen(QColor(P["FG"]))
        p.drawText(box, kv(Qt.AlignCenter), hint)
        p.end()


class ScreenGrab(QObject):
    """Freeze every screen and let the user drag a box; emits the picture under it."""
    grabbed = Signal(QImage)

    def __init__(self):
        super().__init__()
        self.overlays: list[GrabOverlay] = []

    def begin(self):
        if self.overlays:
            return
        for screen in QGuiApplication.screens():
            shot = screen.grabWindow(0)
            ov = GrabOverlay(screen, shot)
            ov.picked.connect(self._done)
            ov.cancelled.connect(self.end)
            self.overlays.append(ov)
            ov.show()
        if self.overlays:
            self.overlays[0].activateWindow()
            self.overlays[0].setFocus()

    def _done(self, img: QImage):
        self.end()
        self.grabbed.emit(img)

    def end(self):
        for ov in self.overlays:
            ov.timer.stop()
            ov.close()
            ov.deleteLater()
        self.overlays = []


# ------------------------------------------------------------ overlays
class Overlay(QWidget):
    """A scrim over the vault with a centred card. Click outside or press Esc to close."""
    done = Signal()

    def __init__(self, parent: QWidget, width: int = 560):
        super().__init__(parent)
        self.setGeometry(parent.rect())
        self.card = QWidget(self)
        self.card.setObjectName("overlayCard")
        self.card.setAttribute(Qt.WA_StyledBackground, True)
        self.card.setFixedWidth(min(width, parent.width() - 40))
        self.setStyleSheet(f"""
            #overlayCard {{ background: transparent; border: none; }}
            #key {{ background: {P['RAISED']}; color: {P['FG']}; border: 1px solid {P['LINE']}; border-radius: 4px;
                    padding: 2px 7px; font-size: 8.5pt; }}
        """)

    def open(self):
        self.setGeometry(self.parent().rect())
        self.card.adjustSize()
        self._place()
        self.show()
        self.raise_()
        self.setFocus()
        self.t0 = time.monotonic()
        if MOTION["on"]:  # fade the scrim and card in by painting, not with a graphics effect
            self._fade = QTimer(self)
            self._fade.timeout.connect(self._fade_step)
            self._fade.start(16)

    def _fade_step(self):
        if time.monotonic() - self.t0 > 0.25:
            self._fade.stop()
        self.update()

    def _place(self):
        self.card.move((self.width() - self.card.width()) // 2, max(20, (self.height() - self.card.height()) // 2))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def paintEvent(self, e):
        k = ease_out((time.monotonic() - getattr(self, "t0", 0)) / 0.22) if MOTION["on"] else 1.0
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0, int((150 if P["dark"] else 90) * k)))
        r = QRectF(self.card.geometry()).adjusted(0, 8 * (1 - k), 0, 8 * (1 - k))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, int(60 * k)))
        p.drawRoundedRect(r.translated(0, 6), 10, 10)
        p.setBrush(QColor(P["PANEL"]))
        p.setPen(QPen(QColor(P["LINE"]), 1))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        p.end()

    def mousePressEvent(self, e):
        if not self.card.geometry().contains(e.position().toPoint()):
            self.close_overlay()

    def keyPressEvent(self, e):
        if e.key() in (kv(Qt.Key_Escape), kv(Qt.Key_F1)) or e.text() == "?":
            self.close_overlay()

    def close_overlay(self):
        self.hide()
        self.done.emit()
        self.deleteLater()


class Cheatsheet(Overlay):
    def __init__(self, parent: QWidget):
        super().__init__(parent, 620)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        t = QLabel(_("Keyboard shortcuts"))
        t.setStyleSheet("font-size: 14pt; font-weight: 600;")
        lay.addWidget(t)
        rows = [
            ("Enter", _("Paste into the previous window")), ("Shift Enter", _("Copy only")),
            ("Ctrl 1 … 9", _("Paste that row")), ("Ctrl Space", _("Mark a clip")),
            ("Ctrl Enter", _("Paste marked clips together")), ("Ctrl Q", _("Paste marked clips one by one")),
            ("Ctrl K", _("All actions")), ("Ctrl J", _("Ask Claude")), ("Ctrl E", _("Edit")),
            ("Ctrl P", _("Pin or unpin")), ("Ctrl N", _("Pin to screen as a sticky note")),
            ("Ctrl R", _("Show or hide a private clip")), ("Ctrl T", _("Keep the window open")),
            ("Ctrl M", _("Compact view")), ("Ctrl G", _("Grab text from the screen")),
            ("Tab", _("Next filter")), ("Shift Del", _("Delete")), ("Ctrl ,", _("Settings")),
            ("F1  ?", _("This list")), ("Esc", _("Close")),
        ]
        grid = QHBoxLayout()
        grid.setSpacing(24)
        half = (len(rows) + 1) // 2
        for col in (rows[:half], rows[half:]):
            v = QVBoxLayout()
            v.setSpacing(7)
            for key, desc in col:
                r = QHBoxLayout()
                k = QLabel(key)
                k.setObjectName("key")
                k.setFixedWidth(92)
                k.setAlignment(Qt.AlignCenter)
                d = QLabel(desc)
                d.setWordWrap(True)
                r.addWidget(k)
                r.addWidget(d, 1)
                v.addLayout(r)
            v.addStretch(1)
            grid.addLayout(v, 1)
        lay.addLayout(grid)


class Tour(Overlay):
    """Four short pages that slide in. The first one lets you pick TR or EN."""
    language = Signal(str)

    def __init__(self, parent: QWidget, hotkey: str, grab_key: str):
        super().__init__(parent, 520)
        self.pages = [
            (icons.HISTORY, _("Welcome to ClipVault"),
             _("Everything you copy is saved here, even after a restart. Press {hk} anywhere to bring it back.",
               hk=hotkey)),
            (icons.SEARCH, _("Find anything"),
             _("Type a few letters. ClipVault searches text, links, code and even the words inside screenshots.")),
            (icons.TAG, _("Paste smarter"),
             _("Mark clips with Ctrl Space to paste them together or one by one. Save text you type often as "
               "snippets like ;mail.")),
            (icons.CROP, _("Grab text from the screen"),
             _("Press {key} and drag over any text on screen, in a video, a picture or a PDF. It lands on your "
               "clipboard.", key=grab_key)),
        ]
        self.i = 0
        self.slide = 1.0
        self.direction = 1
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(28, 22, 28, 20)
        lay.setSpacing(14)
        top = QHBoxLayout()
        top.addStretch(1)
        self.lang = LangSwitch()
        self.lang.changed.connect(self.language.emit)
        top.addWidget(self.lang)
        lay.addLayout(top)
        self.view = _TourPage(self)
        self.view.setMinimumHeight(220)
        lay.addWidget(self.view)
        row = QHBoxLayout()
        self.back = QPushButton(_("Back"))
        self.back.clicked.connect(lambda: self.go(-1))
        self.skip = QPushButton(_("Skip"))
        self.skip.setObjectName("ghost")
        self.skip.clicked.connect(self.close_overlay)
        self.next = QPushButton(_("Next"))
        self.next.setObjectName("primary")
        self.next.clicked.connect(lambda: self.go(1))
        row.addWidget(self.skip)
        row.addStretch(1)
        row.addWidget(self.back)
        row.addWidget(self.next)
        lay.addLayout(row)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(320)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._step)
        self._sync()

    def _step(self, v):
        self.slide = float(v)
        self.view.update()

    def _sync(self):
        self.back.setVisible(self.i > 0)
        self.next.setText(_("Start") if self.i == len(self.pages) - 1 else _("Next"))

    def go(self, d: int):
        if self.i + d >= len(self.pages):
            self.close_overlay()
            return
        if self.i + d < 0:
            return
        self.i += d
        self.direction = d
        self._sync()
        if MOTION["on"]:
            self.anim.stop()
            self.anim.setStartValue(0.0)
            self.anim.setEndValue(1.0)
            self.anim.start()
        else:
            self.slide = 1.0
            self.view.update()

    def keyPressEvent(self, e):
        if e.key() in (kv(Qt.Key_Right), kv(Qt.Key_Return), kv(Qt.Key_Enter)):
            self.go(1)
        elif e.key() == kv(Qt.Key_Left):
            self.go(-1)
        elif e.key() == kv(Qt.Key_Escape):
            self.close_overlay()


class _TourPage(QWidget):
    def __init__(self, tour: Tour):
        super().__init__()
        self.tour = tour

    def paintEvent(self, e):
        t = self.tour
        glyph, title, body = t.pages[t.i]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        k = t.slide
        dx = (1 - k) * 60 * t.direction
        p.setOpacity(k)
        p.translate(dx, 0)
        w = self.width()
        # glyph in a soft accent circle
        cx, cy = w / 2, 52
        c = QColor(P["ACCENT"])
        c.setAlpha(40)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(cx, cy), 38, 38)
        if not icons.draw(p, QRectF(cx - 30, cy - 30, 60, 60), glyph, P["ACCENT"], 24):
            p.setBrush(QColor(P["ACCENT"]))
            p.drawEllipse(QPointF(cx, cy), 10, 10)
        p.setPen(QColor(P["FG"]))
        p.setFont(ui_font(15, QFont.DemiBold))
        p.drawText(QRectF(0, 102, w, 30), kv(Qt.AlignCenter), title)
        p.setPen(QColor(P["MUTED"]))
        p.setFont(ui_font(10))
        p.drawText(QRectF(20, 140, w - 40, 70), kv(Qt.AlignHCenter) | kv(Qt.AlignTop) | kv(Qt.TextWordWrap), body)
        p.translate(-dx, 0)
        p.setOpacity(1)
        n = len(t.pages)
        for i in range(n):
            x = w / 2 + (i - (n - 1) / 2) * 16
            p.setBrush(QColor(P["ACCENT"] if i == t.i else P["LINE"]))
            p.drawRoundedRect(QRectF(x - (8 if i == t.i else 3), 212, 16 if i == t.i else 6, 6), 3, 3)
        p.end()
