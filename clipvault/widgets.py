"""Custom-painted widgets: empty state, code colouring, statistics charts."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import (QBrush, QColor, QFont, QPainter, QPen, QRadialGradient, QSyntaxHighlighter,
                           QTextCharFormat)
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QSizePolicy, QStyle, QStyleOption, QWidget

from .i18n import _
from . import codehl, themes
from .ui import KIND_LABELS, MOTION, P, app_name, ease_back, ease_out, fluent, icon_pixmap, kind_color, kv, ui_font


# ------------------------------------------------------------ empty state
class EmptyState(QWidget):
    """Floating icon with a soft pulsing glow, plus a message."""

    def __init__(self):
        super().__init__()
        self.title = ""
        self.body = ""
        self.t0 = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self._icon = None

    def set_message(self, title: str, body: str):
        self.title, self.body = title, body
        self._icon = icon_pixmap(64)
        self.update()

    def showEvent(self, e):
        self.t0 = time.monotonic()
        if MOTION["on"]:
            self.timer.start(33)
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = time.monotonic() - self.t0
        cx = self.width() / 2
        cy = self.height() / 2 - 40
        on = MOTION["on"]
        bob = math.sin(t * 2.2) * 6 if on else 0
        intro = ease_back(t / 0.5) if on else 1
        pulse = 0.5 + 0.5 * math.sin(t * 1.6) if on else 0.6
        glow = QRadialGradient(QPointF(cx, cy + bob), 70)
        c = QColor(P["ACCENT"])
        c.setAlpha(int(40 + 45 * pulse))
        glow.setColorAt(0, c)
        c.setAlpha(0)
        glow.setColorAt(1, c)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(QPointF(cx, cy + bob), 70, 70)
        if self._icon is None:
            self._icon = icon_pixmap(64)
        size = 64 * intro
        p.drawPixmap(QRectF(cx - size / 2, cy + bob - size / 2, size, size), self._icon, QRectF(0, 0, 64, 64))
        p.setOpacity(min(1.0, t / 0.4) if on else 1.0)
        p.setPen(QColor(P["FG"]))
        p.setFont(ui_font(14, QFont.DemiBold))
        p.drawText(QRect(0, int(cy + 52), self.width(), 30), kv(Qt.AlignHCenter) | kv(Qt.AlignVCenter), self.title)
        p.setPen(QColor(P["MUTED"]))
        p.setFont(ui_font(10))
        flags = kv(Qt.AlignHCenter) | kv(Qt.AlignTop) | kv(Qt.TextWordWrap)
        p.drawText(QRect(30, int(cy + 86), self.width() - 60, 80), flags, self.body)
        p.end()


# ----------------------------------------------------------- code colours
class CodeHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.enabled = False

    def set_enabled(self, on: bool):
        if on != self.enabled:
            self.enabled = on
        self.rehighlight()

    def _fmt(self, kind: str) -> QTextCharFormat:
        f = QTextCharFormat()
        k = P["kinds"]
        color = {"keyword": k["link"], "string": k["code"], "number": k["color"], "function": k["email"],
                 "comment": P["MUTED"]}[kind]
        f.setForeground(QColor(color))
        if kind == "comment":
            f.setFontItalic(True)
        if kind == "keyword":
            f.setFontWeight(QFont.DemiBold)
        return f

    def highlightBlock(self, text: str):
        if not self.enabled:
            return
        for start, length, kind in codehl.tokenize(text):
            self.setFormat(start, length, self._fmt(kind))


# ---------------------------------------------------------------- stats
class StatsView(QWidget):
    """Numbers, a 14-day bar chart, top apps and the mix of kinds. Bars grow in on open."""

    def __init__(self, stats: dict):
        super().__init__()
        self.s = stats
        self.t0 = time.monotonic()
        self.setMinimumSize(640, 520)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        if MOTION["on"]:
            self.timer.start(16)

    def _tick(self):
        if time.monotonic() - self.t0 > 1.2:
            self.timer.stop()
        self.update()

    def _k(self, delay: float = 0.0) -> float:
        if not MOTION["on"]:
            return 1.0
        return ease_out((time.monotonic() - self.t0 - delay) / 0.7)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.s
        w = self.width()
        today = s["per_day"][-1][1] if s["per_day"] else 0
        # headline numbers
        cards = [(f"{s['total']:,}", _("clips in your vault")), (f"{s['uses']:,}", _("times copied or pasted")),
                 (f"{today:,}", _("copied today"))]
        cw = (w - 40) / 3
        for i, (num, label) in enumerate(cards):
            x = i * (cw + 20)
            k = self._k(i * 0.08)
            p.setOpacity(k)
            p.setPen(QColor(P["FG"]))
            p.setFont(ui_font(24, QFont.Bold))
            p.drawText(QRectF(x, 6 + (1 - k) * 8, cw, 40), kv(Qt.AlignLeft) | kv(Qt.AlignVCenter), num)
            p.setPen(QColor(P["MUTED"]))
            p.setFont(ui_font(9))
            p.drawText(QRectF(x, 46, cw, 20), kv(Qt.AlignLeft) | kv(Qt.AlignVCenter), label)
        p.setOpacity(1)

        # per-day bars
        top, h = 96, 150
        self._title(p, 0, top - 22, _("Last 14 days"))
        days = s["per_day"]
        mx = max([n for _, n in days] + [1])
        bw = (w - 13 * 8) / max(1, len(days))
        for i, (start, n) in enumerate(days):
            k = self._k(0.15 + i * 0.025)
            bh = (h - 22) * n / mx * k
            x = i * (bw + 8)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(P["RAISED"]))
            p.drawRoundedRect(QRectF(x, top, bw, h - 22), 5, 5)
            p.setBrush(QColor(P["ACCENT"] if i == len(days) - 1 else themes.mix(P["ACCENT"], P["BG"], 0.35)))
            if bh > 0:
                p.drawRoundedRect(QRectF(x, top + h - 22 - bh, bw, bh), 5, 5)
            p.setPen(QColor(P["MUTED"]))
            p.setFont(ui_font(7.5))
            label = time.strftime("%a", time.localtime(start))[:2]
            p.drawText(QRectF(x, top + h - 18, bw, 16), kv(Qt.AlignHCenter) | kv(Qt.AlignVCenter), label)
            if n and k > 0.9:
                p.setPen(QColor(P["FG"]))
                p.drawText(QRectF(x, top + h - 40 - bh, bw, 16), kv(Qt.AlignHCenter) | kv(Qt.AlignVCenter), str(n))

        # top apps
        y0 = top + h + 40
        half = (w - 30) / 2
        self._title(p, 0, y0 - 22, _("Where you copy from"))
        apps = s["apps"] or []
        amx = max([n for _, n in apps] + [1])
        for i, (app, n) in enumerate(apps):
            y = y0 + i * 30
            k = self._k(0.3 + i * 0.05)
            p.setPen(QColor(P["FG"]))
            p.setFont(ui_font(9))
            p.drawText(QRectF(0, y, 110, 22), kv(Qt.AlignLeft) | kv(Qt.AlignVCenter), app_name(app))
            bar = (half - 160) * n / amx * k
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(P["RAISED"]))
            p.drawRoundedRect(QRectF(112, y + 6, half - 160, 10), 5, 5)
            p.setBrush(QColor(P["ACCENT"]))
            p.drawRoundedRect(QRectF(112, y + 6, max(bar, 4), 10), 5, 5)
            p.setPen(QColor(P["MUTED"]))
            p.drawText(QRectF(half - 40, y, 40, 22), kv(Qt.AlignRight) | kv(Qt.AlignVCenter), str(n))
        if not apps:
            p.setPen(QColor(P["MUTED"]))
            p.drawText(QRectF(0, y0, half, 22), kv(Qt.AlignLeft), _("Nothing yet"))

        # kinds: one stacked bar + legend
        x0 = half + 30
        self._title(p, x0, y0 - 22, _("What you copy"))
        kinds = s["kinds"] or []
        total = sum(n for _, n in kinds) or 1
        x = x0
        k = self._k(0.35)
        width = (w - x0) * k
        for kind, n in kinds:
            seg = width * n / total
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(kind_color(kind)))
            p.drawRect(QRectF(x, y0 + 4, max(seg - 2, 1), 14))
            x += seg
        for i, (kind, n) in enumerate(kinds[:6]):
            y = y0 + 32 + i * 24
            p.setBrush(QColor(kind_color(kind)))
            p.drawRoundedRect(QRectF(x0, y + 5, 10, 10), 3, 3)
            p.setPen(QColor(P["FG"]))
            p.drawText(QRectF(x0 + 18, y, 140, 20), kv(Qt.AlignLeft) | kv(Qt.AlignVCenter),
                       _(KIND_LABELS.get(kind, kind)))
            p.setPen(QColor(P["MUTED"]))
            p.drawText(QRectF(x0 + 120, y, w - x0 - 120, 20), kv(Qt.AlignRight) | kv(Qt.AlignVCenter),
                       f"{n:,}   {round(100 * n / total)}%")
        p.end()

    def _title(self, p, x, y, text):
        p.setPen(QColor(P["ACCENT"]))
        p.setFont(ui_font(9, QFont.DemiBold))
        p.drawText(QRectF(x, y, 300, 18), kv(Qt.AlignLeft) | kv(Qt.AlignVCenter), text)


# ------------------------------------------------------------ chip bar
class ChipBar(QWidget):
    """Filter chips with an ink pill that slides to the active one."""

    def __init__(self):
        super().__init__()
        self.pill = QRectF()
        self.target = None
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(280)
        self.anim.setEasingCurve(QEasingCurve.OutBack)
        self.anim.valueChanged.connect(self._step)

    def _step(self, rect):
        self.pill = QRectF(rect)
        self.update()

    def set_active(self, button, animate: bool = True):
        self.target = button
        QTimer.singleShot(0, lambda: self._go(animate))

    def _go(self, animate: bool):
        b = self.target
        if b is None or b.isHidden():
            return
        goal = QRectF(b.geometry())
        if not animate or not MOTION["on"] or self.pill.isNull():
            self.anim.stop()
            self.pill = goal
            self.update()
            return
        self.anim.stop()
        self.anim.setStartValue(self.pill)
        self.anim.setEndValue(goal)
        self.anim.start()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._go(False)

    def paintEvent(self, e):
        if self.pill.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if fluent():  # Windows-style selector: a short accent bar that slides under the active filter
            w = max(16.0, self.pill.width() * 0.45)
            bar = QRectF(self.pill.center().x() - w / 2, self.pill.bottom() - 3, w, 3)
            p.setBrush(QColor(P["ACCENT"]))
            p.drawRoundedRect(bar, 1.5, 1.5)
            p.end()
            return
        r = self.pill.adjusted(0, 1, 0, -1)
        p.setBrush(QColor(P["FG"] if not P["dark"] else P["RAISED"]))
        p.drawRoundedRect(r.translated(2.5, 2.5), r.height() / 2, r.height() / 2)
        p.setBrush(QColor(P["ACCENT"]))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.end()


# ------------------------------------------------------- halftone header
class Header(QWidget):
    """The search strip, with a drifting risograph halftone in the corner."""

    def __init__(self):
        super().__init__()
        self.t0 = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)

    def showEvent(self, e):
        if MOTION["on"] and not fluent():
            self.timer.start(40)
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def paintEvent(self, e):
        opt = QStyleOption()
        opt.initFrom(self)
        p = QPainter(self)
        self.style().drawPrimitive(QStyle.PE_Widget, opt, p, self)
        if fluent():
            p.end()
            return
        p.setRenderHint(QPainter.Antialiasing)
        t = time.monotonic() - self.t0 if MOTION["on"] else 0
        w, h = self.width(), self.height()
        c = QColor(P["ACCENT"])
        p.setPen(Qt.NoPen)
        step = 11
        drift = (t * 6) % step
        cx, cy = w + 30, -40  # dots grow towards the top-right corner
        for gy in range(-step, h + step, step):
            for gx in range(int(w * 0.55), w + step, step):
                x = gx - drift
                y = gy + drift * 0.5 + ((gx // step) % 2) * step / 2
                d = math.hypot(cx - x, cy - y)
                r = max(0.0, 4.2 - d / 70) * (0.85 + 0.15 * math.sin(t * 1.3 + gx * 0.05))
                if r > 0.35:
                    c.setAlpha(70 if P["dark"] else 85)
                    p.setBrush(c)
                    p.drawEllipse(QPointF(x, y), r, r)
        p.end()


# ---------------------------------------------------------- floating bubble
class Bubble(QWidget):
    """A small 'Pasted' stamp that pops near the mouse, floats up and fades."""

    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.text = ""
        self.t0 = 0.0
        self.origin = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.resize(220, 90)

    def pop(self, text: str, at):
        if not MOTION["on"]:
            return
        self.text = text
        self.t0 = time.monotonic()
        self.origin = at
        self.move(at.x() - self.width() // 2, at.y() - 70)
        self.show()
        self.timer.start(15)

    def _tick(self):
        t = time.monotonic() - self.t0
        if t > 1.1:
            self.timer.stop()
            self.hide()
            return
        self.move(self.origin.x() - self.width() // 2, int(self.origin.y() - 70 - 26 * ease_out(t / 1.1)))
        self.update()

    def paintEvent(self, e):
        t = time.monotonic() - self.t0
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        scale = ease_back(t / 0.28)
        fade = 1.0 if t < 0.7 else max(0.0, 1 - (t - 0.7) / 0.4)
        p.setOpacity(fade)
        p.setFont(ui_font(10.5, QFont.DemiBold))
        tw = p.fontMetrics().horizontalAdvance(self.text) + 34
        cx, cy = self.width() / 2, self.height() / 2
        p.translate(cx, cy)
        p.rotate(-4 * (1 - min(1.0, t / 0.3)))
        p.scale(scale, scale)
        r = QRectF(-tw / 2, -17, tw, 34)
        if fluent():  # a quiet Windows-style flyout with an accent check
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 50))
            p.drawRoundedRect(r.translated(0, 3), 8, 8)
            p.setBrush(QColor(P["PANEL"]))
            p.setPen(QPen(QColor(P["LINE"]), 1))
            p.drawRoundedRect(r.adjusted(-6, 0, 6, 0), 8, 8)
            p.setPen(QPen(QColor(P["ACCENT"]), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            x0 = r.left() + 6
            p.drawPolyline([QPointF(x0, 0), QPointF(x0 + 4, 4), QPointF(x0 + 11, -4)])
            p.setPen(QColor(P["FG"]))
            p.drawText(r.adjusted(16, 0, 6, 0), kv(Qt.AlignCenter), self.text)
            p.end()
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(P["FG"] if not P["dark"] else "#0b0d22"))
        p.drawRoundedRect(r.translated(3, 3), 17, 17)
        p.setBrush(QColor(P["ACCENT"]))
        p.drawRoundedRect(r, 17, 17)
        p.setPen(QColor(P["ON_ACCENT"]))
        p.drawText(r, kv(Qt.AlignCenter), self.text)
        p.end()


# ------------------------------------------------------------- theme fade
def crossfade(widget: QWidget, change):
    """Run change() (e.g. a theme switch) while a snapshot of the old look fades away."""
    if not MOTION["on"] or not widget.isVisible():
        change()
        return
    shot = widget.grab()
    cover = QLabel(widget)
    cover.setPixmap(shot)
    cover.setGeometry(widget.rect())
    cover.setAttribute(Qt.WA_TransparentForMouseEvents)
    fx = QGraphicsOpacityEffect(cover)
    cover.setGraphicsEffect(fx)
    cover.show()
    cover.raise_()
    change()
    cover.raise_()
    anim = QPropertyAnimation(fx, b"opacity", cover)
    anim.setDuration(380)
    anim.setStartValue(1.0)
    anim.setEndValue(0.0)
    anim.setEasingCurve(QEasingCurve.InOutQuad)
    anim.finished.connect(cover.deleteLater)
    anim.start()
