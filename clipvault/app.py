"""ClipVault tray app: records the clipboard; a hotkey opens a searchable, animated vault."""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time
import traceback
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import (QAbstractNativeEventFilter, QBuffer, QByteArray, QEasingCurve, QEvent, QIODevice,
                            QMimeData, QObject, QParallelAnimationGroup, QPoint, QPointF, QPropertyAnimation, QRect, QRectF,
                            QSize, Qt, QTimer, QUrl, QVariantAnimation, Signal)
from PySide6.QtGui import QAction, QActionGroup, QColor, QCursor, QDesktopServices, QFont, QFontMetrics, \
    QGuiApplication, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog, QFileDialog, QGraphicsDropShadowEffect,
                               QListView, QSizePolicy,
                               QGraphicsOpacityEffect, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QStackedWidget,
                               QStyle, QStyledItemDelegate, QSystemTrayIcon, QVBoxLayout, QWidget)

from .i18n import _
from . import APP_NAME, __version__, ai, i18n, icons, linkmeta, ocr, themes, transforms, winapi
from .extras import Cheatsheet, LangSwitch, ScreenGrab, StickyNote, Tour
from .links import clean_url
from .secrets_detect import mask as mask_secret
from .classify import CODE, COLOR, FILES, IMAGE, LINK, PATH, TEXT, preview
from .dialogs import PhoneDialog, QrDialog, SettingsDialog, SnippetsDialog, StatsDialog
from .phone import PhoneServer
from .privacy import ago, day_group, is_sensitive
from .settings import Settings, parse_hotkey
from .snippets import TriggerBuffer, expand
from .store import Clip, Store
from .ui import (DATA, DB_PATH, FILTERS, KIND_LABELS, LOG_PATH, MONO_KINDS, MOTION, P, ROLE_ID, SETTINGS_PATH,
                 SNIPPET, app_icon, app_name, apply_palette, build_menu_style, build_style, css_color, ease_back,
                 ease_out, fluent, icon_pixmap, kind_color, kv, log_error, palette_for_web, pixmap_from_bytes,
                 split_image_text, ui_font)
from .widgets import Bubble, ChipBar, CodeHighlighter, EmptyState, Header, crossfade

HOTKEY_ID = 0xC11B
PLAIN_HOTKEY_ID = 0xC11C
GRAB_HOTKEY_ID = 0xC11D
MAX_IMAGE_PIXELS = 4096 * 4096
SINGLETON = "ClipVault-single-instance"
HEAD = 26  # height of a day heading above a row
TEXT_KINDS_EDITABLE = {TEXT, LINK, CODE, PATH, COLOR, "email"}


def snippet_clip(s) -> Clip:
    """Show a snippet in the list like a clip (negative id so it never collides)."""
    c = Clip(-s.id, SNIPPET, s.body, None, None, None, None, s.created, s.created, s.use_count, False, None)
    c.trigger, c.name, c.snippet_id = s.trigger, s.name, s.id
    return c


def domain(url: str) -> str:
    u = linkmeta.normalise(url) or url
    host = urllib.parse.urlparse(u).netloc
    return host[4:] if host.startswith("www.") else host


# ----------------------------------------------------------- global hotkey
class HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callbacks: dict):
        super().__init__()
        self.callbacks = callbacks

    def nativeEventFilter(self, event_type, message):
        try:
            if bytes(event_type) == b"windows_generic_MSG":
                hid = winapi.hotkey_id_from_message(int(message))
                if hid in self.callbacks:
                    QTimer.singleShot(0, self.callbacks[hid])
                    return True, 0
        except Exception:  # a filter must never raise
            pass
        return False, 0


# --------------------------------------------------------- background work
class Runner(QObject):
    """Run functions on worker threads; results come back on the UI thread."""
    done = Signal(str, object, str)  # key, result, error message

    def __init__(self, workers: int = 3):
        super().__init__()
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ClipVault")
        self.pending: set[str] = set()

    def submit(self, key: str, fn, *args) -> bool:
        if key in self.pending:
            return False
        self.pending.add(key)

        def job():
            try:
                self.done.emit(key, fn(*args), "")
            except Exception as exc:  # reported to the UI, also logged if unexpected
                if not isinstance(exc, (ai.AIError, OSError, ValueError)):
                    log_error(traceback.format_exc())
                self.done.emit(key, None, str(exc) or exc.__class__.__name__)
        self.pool.submit(job)
        return True


class OcrWorker(QObject):
    """One background thread that reads text out of images, one at a time."""
    done = Signal(int, str)
    failed = Signal(int, str)

    def __init__(self):
        super().__init__()
        self.jobs: queue.Queue = queue.Queue()
        self.pending: set[int] = set()
        self.folder = os.path.join(DATA, "ocr")
        threading.Thread(target=self._loop, name="ClipVault-OCR", daemon=True).start()

    def add(self, clip_id: int, png: bytes):
        if clip_id not in self.pending and ocr.available():
            self.pending.add(clip_id)
            self.jobs.put((clip_id, png))

    def _loop(self):
        os.makedirs(self.folder, exist_ok=True)
        while True:
            clip_id, png = self.jobs.get()
            path = os.path.join(self.folder, f"{clip_id}.png")
            try:
                with open(path, "wb") as f:
                    f.write(png)
                self.done.emit(clip_id, ocr.read_text(path, self.folder))
            except ocr.OcrError as exc:
                log_error(f"OCR failed for clip {clip_id}: {exc}\n")
                self.failed.emit(clip_id, str(exc))
            except Exception:
                log_error(traceback.format_exc())
                self.failed.emit(clip_id, "unexpected error")
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass


class KeyListener(QObject):
    """Watches typing (on the hook thread) for snippet triggers and Ctrl+V."""
    trigger = Signal(str)
    pasted = Signal()

    def __init__(self):
        super().__init__()
        self.buffer = TriggerBuffer()
        self.want_snippets = False
        self.want_paste = False
        self.hook = winapi.KeyboardHook(self._on_key)
        self.running = False

    def _on_key(self, event, data):  # hook thread: keep it quick, never raise
        try:
            if event == "char":
                if self.want_snippets:
                    hit = self.buffer.feed(data)
                    if hit:
                        self.trigger.emit(hit)
            elif event == "backspace":
                self.buffer.backspace()
            elif event == "reset":
                self.buffer.reset()
            elif event == "paste" and self.want_paste:
                self.pasted.emit()
        except Exception:
            pass

    def update(self, snippets: bool, paste: bool, triggers):
        self.want_snippets, self.want_paste = snippets, paste
        self.buffer.set_triggers(triggers)
        need = snippets or paste
        if need and not self.running:
            self.running = self.hook.start()
        elif not need and self.running:
            self.hook.stop()
            self.running = False
            self.hook = winapi.KeyboardHook(self._on_key)


class PhoneBridge(QObject):
    received = Signal(str)
    image = Signal(bytes)


class ClipList(QListWidget):
    """The clip list. Drag a row straight into another app."""

    def __init__(self, vault: "Vault"):
        super().__init__()
        self.vault = vault
        self.setDragEnabled(True)
        self.setDragDropMode(QListWidget.DragOnly)
        self.setDefaultDropAction(Qt.CopyAction)

    def mimeTypes(self):
        return ["text/plain", "text/uri-list", "image/png"]

    def mimeData(self, items):
        clip = self.vault.clip_for(items[0].data(ROLE_ID)) if items else None
        return self.vault.app.mime_for(clip) if clip is not None else QMimeData()

    def startDrag(self, actions):
        self.vault._busy = True  # dragging out must not close the window
        try:
            super().startDrag(Qt.CopyAction)
        finally:
            self.vault._busy = False


# --------------------------------------------------------------- list rows
class ClipDelegate(QStyledItemDelegate):
    def __init__(self, vault: "Vault"):
        super().__init__(vault)
        self.vault = vault
        self.title_font = ui_font(10)
        self.mono_font = ui_font(9.5, mono=True)
        self.meta_font = ui_font(8)
        self.head_font = ui_font(8, QFont.DemiBold)

    def sizeHint(self, option, index):
        if self.vault.gallery:
            return QSize(166, 128)
        clip = self.vault.clip_for(index.data(ROLE_ID))
        h = 66 if clip and clip.kind == IMAGE else 52
        if index.row() in self.vault.heads:
            h += HEAD
        return QSize(option.rect.width(), h)

    def paint(self, p: QPainter, option, index):
        v = self.vault
        clip = v.clip_for(index.data(ROLE_ID))
        if clip is None:
            return
        row = index.row()
        alpha, dy = v.row_appear(row)
        alpha *= v.row_fade(clip.id)
        if alpha <= 0.01:
            return
        if v.gallery:
            self._tile(p, option, clip, row, alpha, dy)
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(alpha)
        p.translate(0, dy)
        full = option.rect
        head = v.heads.get(row)
        if head:
            p.setFont(self.head_font)
            p.setPen(QColor(P["ACCENT"] if head == _("Pinned") else P["MUTED"]))
            hr = QRect(full.left() + 14, full.top() + 6, full.width() - 28, HEAD - 6)
            p.drawText(hr, kv(Qt.AlignLeft) | kv(Qt.AlignVCenter), head)
            tw = QFontMetrics(self.head_font).horizontalAdvance(head) + 10
            pen = QPen(QColor(P["LINE"]), 1.5, Qt.DotLine)
            p.setPen(pen)
            y = hr.center().y() + 1
            p.drawLine(hr.left() + tw, y, hr.right(), y)
            full = full.adjusted(0, HEAD, 0, 0)
        fade = v.row_fade(clip.id)
        if fade < 1:
            p.translate(-60 * ease_out(1 - fade), 0)  # deleted rows slide out to the left
        hover = v.hover_amount(row)
        if hover and not fluent():
            p.translate(4 * hover, 0)  # hovered rows lean in (Riso look)
        r = full.adjusted(6, 3, -10, -4)

        hl = v.highlight_rect()
        if fluent() and hl is not None and hl.intersects(full):
            # Windows-style selection: a soft fill and an accent pill that stretches as it moves
            p.save()
            p.setClipRect(full)
            hr = QRectF(hl.adjusted(6, 3, -10, -4))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(themes.mix(P["BG"], P["FG"], 0.07)))
            p.drawRoundedRect(hr, 4, 4)
            p.restore()
            ind = v.indicator_rect()
            if ind is not None and ind.intersects(QRectF(full)):
                p.save()
                p.setClipRect(full)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(P["ACCENT"]))
                p.drawRoundedRect(ind, 1.5, 1.5)
                p.restore()
        elif fluent() and hover:
            c = QColor(themes.mix(P["BG"], P["FG"], 0.05))
            c.setAlphaF(hover)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(r, 4, 4)
        elif hl is not None and hl.intersects(full):
            p.save()
            p.setClipRect(full.adjusted(0, 0, 0, 0))
            hr = QRectF(hl.adjusted(6, 3, -10, -4))
            k = v.lift_amount()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(P["ACCENT"]))  # misregistered print shadow
            p.drawRoundedRect(hr.translated(4 * k, 4 * k), 6, 6)
            p.setBrush(QColor(P["PANEL"]))
            p.setPen(QPen(QColor(P["FG"] if not P["dark"] else P["FAINT"]), 1.5))
            p.drawRoundedRect(hr.adjusted(0.75, 0.75, -0.75, -0.75), 6, 6)
            p.restore()
        elif hover:
            c = QColor(P["RAISED"])
            c.setAlphaF(0.7 * hover)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(r, 6, 6)

        # index-card tab in the colour of the clip's kind (Riso look only)
        if not fluent():
            self._tab(p, r, clip, hover)
        x = r.left() + 18
        self._content(p, r, x, clip, row, v, option)
        p.restore()

    def _tile(self, p, option, clip, row, alpha, dy):
        v = self.vault
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(alpha)
        p.translate(0, dy)
        r = QRectF(option.rect.adjusted(5, 5, -5, -5))
        selected = v.list.currentRow() == row
        hover = v.hover_amount(row)
        lift = 3 * hover
        r.translate(0, -lift)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, int(40 + 50 * hover)))
        p.drawRoundedRect(r.translated(0, 3 + lift), 8, 8)
        p.setBrush(QColor(P["PANEL"]))
        p.drawRoundedRect(r, 8, 8)
        thumb = v.thumbnail(clip, int(r.width()), int(r.height()))
        if thumb is not None:
            p.save()
            from PySide6.QtGui import QPainterPath
            path = QPainterPath()
            path.addRoundedRect(r, 8, 8)
            p.setClipPath(path)
            pm = thumb
            x = r.left() + (r.width() - pm.width()) / 2
            y = r.top() + (r.height() - pm.height()) / 2
            p.drawPixmap(QPointF(x, y), pm)
            band = QRectF(r.left(), r.bottom() - 26, r.width(), 26)
            p.fillRect(band, QColor(0, 0, 0, 140))
            p.setPen(QColor("#ffffff"))
            p.setFont(self.meta_font)
            found = split_image_text(clip)
            label = preview(found, 60) if found else f"{clip.width} × {clip.height}"
            p.drawText(band.adjusted(8, 0, -8, 0), kv(Qt.AlignLeft) | kv(Qt.AlignVCenter),
                       QFontMetrics(self.meta_font).elidedText(label, Qt.ElideRight, int(band.width() - 16)))
            p.restore()
        if selected:
            p.setPen(QPen(QColor(P["ACCENT"]), 2.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 8, 8)
        mark = v.mark_number(clip.id)
        if mark:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(P["ACCENT"]))
            p.drawEllipse(QPointF(r.right() - 14, r.top() + 14), 10, 10)
            p.setPen(QColor(P["ON_ACCENT"]))
            p.setFont(self.head_font)
            p.drawText(QRectF(r.right() - 24, r.top() + 4, 20, 20), kv(Qt.AlignCenter), str(mark))
        p.restore()

    def _tab(self, p, r, clip, hover):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(kind_color(clip.kind)))
        tab_h = r.height() * (0.42 + 0.18 * hover)
        p.drawRoundedRect(QRectF(r.left() + 5, r.top() + (r.height() - tab_h) / 2, 3, tab_h), 1.5, 1.5)

    def _content(self, p, r, x, clip, row, v, option):
        if fluent() and clip.kind not in (IMAGE, COLOR) and icons.family():
            icons.draw(p, QRectF(x - 4, r.top() + 6, 22, 22), icons.KIND_GLYPHS.get(clip.kind, icons.TEXT),
                       kind_color(clip.kind), 10.5)
            if clip.secret:
                icons.draw(p, QRectF(x - 4, r.top() + 24, 22, 20), icons.LOCK, P["MUTED"], 8)
            x += 24
        mark = v.mark_number(clip.id)
        if mark:
            s = v.mark_pop(clip.id)
            d = 20 * s
            cy = r.top() + r.height() / 2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(P["ACCENT"]))
            p.drawEllipse(QPointF(x + 10, cy), d / 2, d / 2)
            p.setPen(QColor(P["ON_ACCENT"]))
            p.setFont(self.head_font)
            p.drawText(QRectF(x, cy - 10, 20, 20), kv(Qt.AlignCenter), str(mark))
            x += 28
        if clip.kind == IMAGE:
            thumb = v.thumbnail(clip, 64, 48)
            if thumb is not None:
                p.drawPixmap(x, r.top() + (r.height() - thumb.height()) // 2, thumb)
                x += 74
        elif clip.kind == COLOR:
            p.setBrush(QColor(css_color(clip.text)))
            p.setPen(QPen(QColor(P["LINE"]), 1))
            p.drawRoundedRect(QRect(x, r.top() + 13, 22, 22), 6, 6)
            x += 32
        elif clip.kind == LINK:
            icon = v.link_icon(clip)
            if icon is not None:
                p.drawPixmap(x, r.top() + 15, icon)
                x += 26

        right = r.right() - 10
        p.setFont(self.meta_font)
        if row < 9:
            p.setPen(QColor(P["FAINT"]))
            p.drawText(QRect(right - 40, r.top() + 8, 40, 16), Qt.AlignRight, f"Ctrl {row + 1}")
        if clip.pinned:
            scale = v.pin_pop(clip.id)
            d = 6 * scale
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(P["ACCENT"]))
            p.drawEllipse(QPointF(right - 1, r.bottom() - 12), d / 2, d / 2)

        width = right - 48 - x
        font = self.mono_font if clip.kind in MONO_KINDS else self.title_font
        fm = QFontMetrics(font)
        meta = []
        if clip.kind == IMAGE:
            found = split_image_text(clip)
            title = preview(found, 300) if found else f"{clip.width} × {clip.height} image"
            if clip.id in v.app.ocr.pending:
                meta.append("reading text" + "." * (1 + int(time.monotonic() * 3) % 3))
            elif found:
                meta.append(f"{clip.width} × {clip.height}")
        elif clip.kind == SNIPPET:
            title = clip.name or preview(clip.text or "", 300)
            meta.append(clip.trigger)
        elif clip.kind == LINK:
            page = v.link_title(clip)
            title = page or preview(clip.text or "", 400)
            if page:
                meta.append(domain(clip.text or ""))
        elif v.is_masked(clip):
            title = mask_secret(clip.text or "")
            meta.append(_(clip.secret))
        elif clip.kind == FILES:
            names = [os.path.basename(f.rstrip("\\/")) or f for f in (clip.text or "").splitlines()]
            title = names[0] if names else ""
            if len(names) > 1:
                title += "  " + _("+{n} more", n=len(names) - 1)
        else:
            title = preview(clip.text or "", 400)
        title = fm.elidedText(title, Qt.ElideRight, width)
        top = QRect(x, r.top() + 7, width, 20)
        self._highlight(p, fm, title, top)
        p.setFont(font)
        p.setPen(QColor(P["FG"]))
        p.drawText(top, kv(Qt.AlignLeft) | kv(Qt.AlignVCenter), title)

        p.setFont(self.meta_font)
        mfm = QFontMetrics(self.meta_font)
        label = _(KIND_LABELS.get(clip.kind, clip.kind))
        kw = mfm.horizontalAdvance(label) + 12
        bottom = QRect(x, r.bottom() - 22, width, 16)
        p.setPen(QColor(kind_color(clip.kind)))
        p.drawText(bottom, kv(Qt.AlignLeft) | kv(Qt.AlignVCenter), label)
        if clip.tag:
            tw = mfm.horizontalAdvance(clip.tag) + 14
            p.setPen(QPen(QColor(P["FAINT"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(x + kw, bottom.top() + 1, tw, 14), 7, 7)
            p.setPen(QColor(P["FG"]))
            p.drawText(QRect(x + kw, bottom.top(), tw, 16), kv(Qt.AlignCenter), clip.tag)
            kw += tw + 8
        if clip.source_app:
            meta.append(app_name(clip.source_app))
        if clip.kind != SNIPPET:
            meta.append(ago(clip.last_used, time.time()))
        p.setPen(QColor(P["MUTED"]))
        p.drawText(bottom.adjusted(kw, 0, 0, 0), kv(Qt.AlignLeft) | kv(Qt.AlignVCenter),
                   mfm.elidedText("    ".join(meta), Qt.ElideRight, max(10, width - kw)))

    def _highlight(self, p, fm, title, rect):
        low = title.lower()
        c = QColor(P["MARK"])
        c.setAlpha(150 if not P["dark"] else 110)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for word in self.vault.query_words:
            start = low.find(word)
            while start >= 0 and word:
                x0 = rect.left() + fm.horizontalAdvance(title[:start])
                w = fm.horizontalAdvance(title[start:start + len(word)])
                p.drawRoundedRect(QRectF(x0 - 2, rect.top() + 4, w + 4, rect.height() - 6), 2, 2)
                start = low.find(word, start + len(word))


# ------------------------------------------------------------ preview pane
class PreviewPane(QWidget):
    def __init__(self, vault: "Vault"):
        super().__init__()
        self.vault = vault
        self.setObjectName("preview")
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)

        head = QHBoxLayout()
        self.kind = QLabel()
        self.where = QLabel()
        self.where.setObjectName("muted")
        head.addWidget(self.kind)
        head.addWidget(self.where, 1)
        lay.addLayout(head)

        # link card
        self.card = QWidget()
        self.card.setObjectName("linkCard")
        self.card.setAttribute(Qt.WA_StyledBackground, True)
        cl = QHBoxLayout(self.card)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(12)
        self.card_icon = QLabel()
        self.card_icon.setFixedSize(32, 32)
        self.card_icon.setAlignment(Qt.AlignCenter)
        ct = QVBoxLayout()
        ct.setSpacing(2)
        self.card_title = QLabel()
        self.card_title.setObjectName("linkTitle")
        self.card_title.setWordWrap(True)
        self.card_host = QLabel()
        self.card_host.setObjectName("muted")
        ct.addWidget(self.card_title)
        ct.addWidget(self.card_host)
        self.card_open = QPushButton(_("Open"))
        self.card_open.setFocusPolicy(Qt.NoFocus)
        self.card_open.setCursor(Qt.PointingHandCursor)
        self.card_open.clicked.connect(lambda: vault.open_link())
        cl.addWidget(self.card_icon)
        cl.addLayout(ct, 1)
        cl.addWidget(self.card_open)
        lay.addWidget(self.card)

        # No QGraphicsEffect here: on a scroll area it paints the content at the wrong place.
        self.stack = QStackedWidget()

        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setFrameShape(QPlainTextEdit.NoFrame)
        self.text.setObjectName("previewText")
        self.highlighter = CodeHighlighter(self.text.document())

        self.image_page = QWidget()
        il = QVBoxLayout(self.image_page)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(8)
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setMinimumSize(1, 1)
        self.image.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)  # a big picture must not grow the window
        self.found_label = QLabel(_("Text found in this image"))
        self.found_label.setObjectName("muted")
        self.found = QPlainTextEdit()
        self.found.setReadOnly(True)
        self.found.setObjectName("found")
        self.found.setMaximumHeight(110)
        il.addWidget(self.image, 1)
        il.addWidget(self.found_label)
        il.addWidget(self.found)

        self.color = QWidget()
        col = QVBoxLayout(self.color)
        col.setContentsMargins(0, 0, 0, 0)
        self.swatch = QLabel()
        self.swatch.setMinimumHeight(150)
        self.color_values = QLabel()
        self.color_values.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.color_values.setObjectName("colorValues")
        col.addWidget(self.swatch, 1)
        col.addWidget(self.color_values)
        for w in (self.text, self.image_page, self.color):
            self.stack.addWidget(w)
        lay.addWidget(self.stack, 1)

        self.stats = QLabel()
        self.stats.setObjectName("muted")
        lay.addWidget(self.stats)

        self.normal_bar = QWidget()
        buttons = QHBoxLayout(self.normal_bar)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        self.paste_btn = QPushButton(_("Paste"))
        self.paste_btn.setObjectName("primary")
        self.pin_btn = QPushButton(_("Pin"))
        self.edit_btn = QPushButton(_("Edit"))
        self.more_btn = QPushButton(_("Actions"))
        self.del_btn = QPushButton(_("Delete"))
        self.del_btn.setObjectName("danger")
        self.reveal_btn = QPushButton(_("Show"))
        self.reveal_btn.clicked.connect(vault.toggle_reveal)
        for b in (self.paste_btn, self.reveal_btn, self.pin_btn, self.edit_btn, self.more_btn, self.del_btn):
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            buttons.addWidget(b)
        buttons.addStretch(1)
        lay.addWidget(self.normal_bar)
        self.paste_btn.clicked.connect(lambda: vault.paste_selected())
        self.pin_btn.clicked.connect(vault.toggle_pin)
        self.edit_btn.clicked.connect(vault.start_edit)
        self.more_btn.clicked.connect(lambda: vault.show_actions(self.more_btn))
        self.del_btn.clicked.connect(vault.delete_selected)

        self.edit_bar = QWidget()
        eb = QHBoxLayout(self.edit_bar)
        eb.setContentsMargins(0, 0, 0, 0)
        eb.setSpacing(8)
        save = QPushButton(_("Save  (Ctrl+S)"))
        save.setObjectName("primary")
        cancel = QPushButton(_("Cancel  (Esc)"))
        for b in (save, cancel):
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            eb.addWidget(b)
        eb.addStretch(1)
        save.clicked.connect(vault.save_edit)
        cancel.clicked.connect(vault.cancel_edit)
        self.edit_bar.hide()
        lay.addWidget(self.edit_bar)
        self._shown_id = None
        self.editing = False

    def _fit_image(self, found: str = ""):
        pm = QPixmap()
        pm.loadFromData(getattr(self, "_image_bytes", b""))
        if pm.isNull():
            self.image.clear()
            return
        box = self.stack.size()
        box = QSize(max(60, box.width() - 8), max(60, box.height() - (150 if found else 12)))
        dpr = self.devicePixelRatioF()
        target = QSize(int(box.width() * dpr), int(box.height() * dpr))
        if pm.width() > target.width() or pm.height() > target.height():
            pm = pm.scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        self.image.setPixmap(pm)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.stack.currentWidget() is self.image_page:
            self._fit_image(self.found.toPlainText())

    def set_editing(self, on: bool):
        self.editing = on
        self.text.setReadOnly(not on)
        self.text.setProperty("editing", "true" if on else "false")
        self.text.style().unpolish(self.text)
        self.text.style().polish(self.text)
        self.normal_bar.setVisible(not on)
        self.edit_bar.setVisible(on)
        if on:
            self.text.setFocus()
            c = self.text.textCursor()
            c.movePosition(c.MoveOperation.End)
            self.text.setTextCursor(c)

    def show_clip(self, clip, animate: bool = True):
        if self.editing:
            self.set_editing(False)
        self.setVisible(clip is not None and not self.vault.compact)
        if clip is None:
            self._shown_id = None
            return
        self._shown_id = clip.id
        color = kind_color(clip.kind)
        self.kind.setText(_(KIND_LABELS.get(clip.kind, clip.kind)) + (f"  ·  {clip.tag}" if clip.tag else ""))
        self.kind.setStyleSheet(f"color: {color}; border: 1px solid {color}; border-radius: 9px;"
                                f" padding: 1px 9px; font-size: 8pt;")
        snippet = clip.kind == SNIPPET
        if snippet:
            self.where.setText(_("Type {trigger} in any app", trigger=clip.trigger))
        else:
            when = time.strftime("%d %b %Y, %H:%M", time.localtime(clip.created))
            src = f"from {app_name(clip.source_app)}   " if clip.source_app else ""
            self.where.setText(f"{src}{when}")
        self.pin_btn.setText(_("Unpin") if clip.pinned else _("Pin"))
        self.reveal_btn.setVisible(bool(clip.secret) and self.vault.app.settings.mask_secrets)
        self.reveal_btn.setText(_("Hide") if clip.id in self.vault.revealed else _("Show"))
        self.pin_btn.setVisible(not snippet)
        self.edit_btn.setVisible(snippet or clip.kind in TEXT_KINDS_EDITABLE)

        self.card.setVisible(clip.kind == LINK)
        if clip.kind == LINK:
            page = self.vault.link_title(clip)
            self.card_title.setText(page or domain(clip.text or "") or "Link")
            self.card_host.setText(domain(clip.text or ""))
            icon = self.vault.link_icon(clip, 28)
            if icon is not None:
                self.card_icon.setPixmap(icon)
            else:
                self.card_icon.setPixmap(icon_pixmap(24))

        if clip.kind == IMAGE:
            found = split_image_text(clip)
            self.found.setPlainText(found)
            self.found.setVisible(bool(found))
            reading = clip.id in self.vault.app.ocr.pending
            self.found_label.setText(_("Reading text in this image…") if reading else _("Text found in this image"))
            self.found_label.setVisible(bool(found) or reading)
            self._image_bytes = clip.image or b""
            self._fit_image(found)
            self.stack.setCurrentWidget(self.image_page)
            kb = len(clip.image or b"") / 1024
            self.stats.setText(f"{clip.width} × {clip.height} px    {kb:,.0f} KB    " + _("used {n}×", n=clip.use_count))
        elif clip.kind == COLOR:
            c = QColor(css_color(clip.text))
            self.swatch.setStyleSheet(f"background: {c.name()}; border-radius: 12px;"
                                      f" border: 1px solid {P['LINE']};")
            h, s, l, _a = c.getHsl()
            self.color_values.setText(f"HEX   {c.name().upper()}\nRGB   {c.red()}, {c.green()}, {c.blue()}\n"
                                      f"HSL   {max(h, 0)}°, {round(s / 2.55)}%, {round(l / 2.55)}%")
            self.stack.setCurrentWidget(self.color)
            self.stats.setText(_("used {n}×", n=clip.use_count))
        elif clip.kind == FILES:
            self.highlighter.enabled = False
            paths = (clip.text or "").splitlines()
            rows = []
            for f in paths:
                try:
                    size = os.path.getsize(f)
                    size_text = f"{size / 1048576:,.1f} MB" if size >= 1048576 else f"{size / 1024:,.0f} KB"
                except OSError:
                    size_text = _("folder") if os.path.isdir(f) else _("missing")
                rows.append(f"{os.path.basename(f.rstrip(chr(92) + '/')) or f}    {size_text}\n    {os.path.dirname(f)}")
            self.text.setFont(ui_font(10))
            self.text.setPlainText("\n\n".join(rows))
            self.stack.setCurrentWidget(self.text)
            self.stats.setText(_("{n} files or folders", n=len(paths)))
        elif self.vault.is_masked(clip):
            self.highlighter.enabled = False
            self.text.setFont(ui_font(14, mono=True))
            self.text.setPlainText(mask_secret(clip.text or ""))
            self.stack.setCurrentWidget(self.text)
            minutes = self.vault.app.settings.secret_minutes
            note = _("Hidden because it looks like a {what}. Ctrl R shows it.", what=_(clip.secret).lower())
            if minutes and not clip.pinned:
                note += " " + _("Deleted {n} min after last use.", n=minutes)
            self.stats.setText(note)
        else:
            text = clip.text or ""
            mono = clip.kind in MONO_KINDS or (clip.kind == TEXT and "\n    " in text)
            self.text.setFont(ui_font(10, mono=mono))
            self.highlighter.enabled = clip.kind == CODE
            self.text.setPlainText(text[:200_000])
            self.stack.setCurrentWidget(self.text)
            lines = text.count("\n") + 1
            words = len(text.split())
            self.stats.setText("    ".join((_("{n} characters", n=f"{len(text):,}"), _("{n} words", n=f"{words:,}"),
                                             _("{n} lines", n=f"{lines:,}") if lines != 1 else _("1 line"),
                                             _("used {n}×", n=clip.use_count))))


# --------------------------------------------------------------- the vault
class Vault(QWidget):
    SHADOW = 18
    ROLE = ROLE_ID
    W, H = 920, 580

    def __init__(self, app: "ClipVault"):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.app = app
        self.store = app.store
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle(APP_NAME)
        self._clips: dict = {}
        self._thumbs: dict = {}
        self._icons: dict = {}
        self._titles: dict = {}
        self.query_words: list[str] = []
        self.filter = "all"
        self.heads: dict[int, str] = {}
        self.marks: list[int] = []
        self.revealed: set[int] = set()
        self.gallery = False
        self.overlay = None
        self.target_hwnd = 0
        self._busy = False
        self._drag_from = None
        self._user_pos = None
        self.margin = self.SHADOW
        # animation state
        self.t_appear = 0.0
        self.fading: dict[int, float] = {}
        self.pops: dict[int, float] = {}
        self.mark_pops: dict[int, float] = {}
        self.hover_row = -1
        self.hover_prev = -1
        self.hover_t0 = 0.0
        self._had_results = True
        self.hl_from: QRect | None = None
        self.hl_t0 = 0.0
        self.hl_last: QRect | None = None
        self.ticker = QTimer(self)
        self.ticker.setInterval(15)
        self.ticker.timeout.connect(self._tick)

        self.frame = QWidget(self)
        self.frame.setObjectName("frame")
        self.frame.setAttribute(Qt.WA_StyledBackground, True)
        self.shadow = QGraphicsDropShadowEffect(self.frame)
        self.shadow.setBlurRadius(38)
        self.shadow.setOffset(0, 9)
        self.frame.setGraphicsEffect(self.shadow)
        self.outer = QVBoxLayout(self)
        self.outer.addWidget(self.frame)

        root = QVBoxLayout(self.frame)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top = Header()
        top.setObjectName("top")
        top.setAttribute(Qt.WA_StyledBackground, True)
        tl = QVBoxLayout(top)
        tl.setContentsMargins(16, 14, 16, 10)
        tl.setSpacing(10)
        srow = QHBoxLayout()
        self.logo = QLabel()
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(_("Search everything you've copied, even text in screenshots"))
        self.search.textChanged.connect(lambda _: self.refresh())
        self.pin_window = QPushButton(_("Keep open"))
        self.pin_window.setObjectName("keepOpen")
        self.pin_window.setCheckable(True)
        self.pin_window.setChecked(app.settings.keep_open)
        if app.settings.keep_open:
            self.pin_window.setText(_("Kept open"))
        self.pin_window.setFocusPolicy(Qt.NoFocus)
        self.pin_window.setCursor(Qt.PointingHandCursor)
        self.pin_window.setToolTip(_("Stay open when you click elsewhere (Ctrl+T). Drag empty space to move."))
        self.pin_window.toggled.connect(self.set_keep_open)
        self.menu_btn = QPushButton(_("Menu"))
        self.menu_btn.setObjectName("ghost")
        self.menu_btn.setFocusPolicy(Qt.NoFocus)
        self.menu_btn.setCursor(Qt.PointingHandCursor)
        self.menu_btn.clicked.connect(self.show_main_menu)
        self.lang = LangSwitch()
        self.lang.changed.connect(app.switch_language)
        self.help_btn = QPushButton()
        self.help_btn.setObjectName("ghost")
        self.help_btn.setFocusPolicy(Qt.NoFocus)
        self.help_btn.setCursor(Qt.PointingHandCursor)
        self.help_btn.setToolTip(_("Keyboard shortcuts") + "  (F1)")
        self.help_btn.clicked.connect(self.show_cheatsheet)
        self.search_icon = self.search.addAction(QIcon(), QLineEdit.LeadingPosition)
        srow.addWidget(self.logo)
        srow.addWidget(self.search, 1)
        srow.addWidget(self.pin_window)
        srow.addWidget(self.lang)
        srow.addWidget(self.help_btn)
        srow.addWidget(self.menu_btn)
        tl.addLayout(srow)

        self.chip_row = ChipBar()
        self.chip_layout = QHBoxLayout(self.chip_row)
        self.chip_layout.setContentsMargins(0, 0, 0, 0)
        self.chip_layout.setSpacing(6)
        self.chip_group = QButtonGroup(self)
        self.chips: dict[str, QPushButton] = {}
        for label, key in FILTERS:
            self._add_chip(label, key)
        self.chip_layout.addStretch(1)
        self.chips["all"].setChecked(True)
        self.chip_row.set_active(self.chips["all"], animate=False)
        tl.addWidget(self.chip_row)
        root.addWidget(top)

        body = QHBoxLayout()
        body.setContentsMargins(8, 0, 0, 0)
        body.setSpacing(0)
        self.list = ClipList(self)
        self.list.setObjectName("list")
        self.list.setItemDelegate(ClipDelegate(self))
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setMouseTracking(True)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(lambda pos: self.show_actions(at=self.list.mapToGlobal(pos)))
        self.list.currentRowChanged.connect(self._on_row)
        self.list.itemDoubleClicked.connect(lambda _: self.paste_selected())
        self.list.verticalScrollBar().valueChanged.connect(lambda _: setattr(self, "hl_from", None))
        body.addWidget(self.list)

        self.empty = EmptyState()
        body.addWidget(self.empty, 1)
        self.preview = PreviewPane(self)
        body.addWidget(self.preview, 1)
        root.addLayout(body, 1)

        foot = QWidget()
        foot.setObjectName("foot")
        foot.setAttribute(Qt.WA_StyledBackground, True)
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(16, 8, 16, 9)
        self.hints = QLabel()
        self.toast = QLabel()
        self.toast.setObjectName("toast")
        self.toast_fx = QGraphicsOpacityEffect(self.toast)
        self.toast.setGraphicsEffect(self.toast_fx)
        self.toast_anim = QPropertyAnimation(self.toast_fx, b"opacity", self)
        self.total = QLabel()
        self.total.setObjectName("muted")
        fl.addWidget(self.hints)
        fl.addStretch(1)
        fl.addWidget(self.toast)
        fl.addSpacing(12)
        fl.addWidget(self.total)
        root.addWidget(foot)
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self._toast_out)

        self.anim = None
        self.apply_layout()
        self.restyle()
        self.lang.sync()
        # listen to keys and clicks only once every widget exists
        self.search.installEventFilter(self)
        self.list.viewport().installEventFilter(self)
        self.preview.text.installEventFilter(self)

    def _add_chip(self, label: str, key: str):
        b = QPushButton(label)
        b.setObjectName("chip")
        b.setCheckable(True)
        b.setFocusPolicy(Qt.NoFocus)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False, k=key: self.set_filter(k))
        self.chip_group.addButton(b)
        self.chips[key] = b
        self.chip_layout.insertWidget(len(self.chips) - 1, b)
        return b

    def _sync_tag_chips(self, tags: list[tuple[str, int]]):
        want = {f"tag:{t}": (t, n) for t, n in tags}
        for key in [k for k in self.chips if k.startswith("tag:") and k not in want]:
            b = self.chips.pop(key)
            self.chip_group.removeButton(b)
            b.deleteLater()
            if self.filter == key:
                self.filter = "all"
                self.chips["all"].setChecked(True)
        for key, (t, n) in want.items():
            b = self.chips.get(key) or self._add_chip(t, key)
            b.setText(f"#{t}  {n}")

    # ------------------------------------------------------------- theming
    @property
    def compact(self) -> bool:
        return self.app.settings.compact

    @property
    def glass(self) -> bool:
        return self.app.settings.backdrop != "None" and winapi.IS_WINDOWS

    def apply_backdrop(self):
        bg = QColor(P["BG"])
        winapi.set_backdrop(int(self.winId()), self.app.settings.backdrop if self.glass else "None", P["dark"],
                            (bg.red(), bg.green(), bg.blue(), 170))

    def apply_layout(self):
        self.margin = 0 if self.glass else self.SHADOW
        m = self.margin
        self.outer.setContentsMargins(m, max(0, m - 6), m, m + 6 if m else 0)
        self.shadow.setEnabled(not self.glass)
        self.chip_row.setVisible(not self.compact)
        if self.compact:
            self.list.setMinimumWidth(0)
            self.list.setMaximumWidth(16777215)
        else:
            self.list.setFixedWidth(370)
        self.preview.setVisible(not self.compact and self.selected() is not None)
        self.update_hints()

    def target_size(self) -> QSize:
        w = 560 if self.compact else self.W
        h = 520 if self.compact else self.H
        m = self.margin
        return QSize(w + 2 * m, h + 2 * m)

    def restyle(self):
        css = build_style()
        if self.glass:
            bg = QColor(P["BG"])
            pn = QColor(P["PANEL"])
            css += (f"#frame {{ background: rgba({bg.red()},{bg.green()},{bg.blue()},0.42); border-radius: 8px; }}"
                    f"#preview {{ background: rgba({pn.red()},{pn.green()},{pn.blue()},0.55); }}")
        self.setStyleSheet(css)
        self.apply_icons()
        self.shadow.setColor(QColor(0, 0, 0, 150 if P["dark"] else 60))
        self.logo.setPixmap(icon_pixmap(26))
        self.update_hints()
        self._thumbs.clear()
        self._icons.clear()
        if self.isVisible():
            self.apply_backdrop()
        if self.isVisible():
            self.refresh(keep_row=self.list.currentRow(), animate=False)

    def apply_icons(self):
        """Fluent icons on buttons. Without the icon font, buttons keep their text only."""
        has = bool(icons.family())
        fg, muted = P["FG"], P["MUTED"]
        self.search_icon.setIcon(icons.icon(icons.SEARCH, muted, 16))
        self.help_btn.setIcon(icons.icon(icons.KEYBOARD, muted, 16))
        self.help_btn.setText("" if has else "?")
        self.menu_btn.setIcon(icons.icon(icons.MORE, muted, 16))
        pv = self.preview
        for b, g, c in ((pv.paste_btn, icons.PASTE, P["ON_ACCENT"]), (pv.pin_btn, icons.PIN, fg),
                        (pv.edit_btn, icons.EDIT, fg), (pv.more_btn, icons.MORE, fg), (pv.del_btn, icons.DELETE, fg),
                        (pv.reveal_btn, icons.VIEW, fg), (pv.card_open, icons.OPEN, fg)):
            b.setIcon(icons.icon(g, c, 14))

    def update_hints(self):
        if self.marks:
            hints = [("Ctrl Space", _("mark")), ("Ctrl Enter", _("paste together")), ("Ctrl Q", _("paste one by one")),
                     ("Esc", "clear marks")]
        elif self.compact:
            hints = [("Enter", _("paste")), ("Ctrl K", _("actions")), ("Ctrl M", _("full view"))]
        else:
            hints = [("Enter", _("paste")), ("Ctrl K", _("actions")), ("Ctrl Space", _("mark")), ("Ctrl E", _("edit")),
                     ("Tab", _("filter")), ("Ctrl M", _("compact"))]
        self.hints.setText(_("&nbsp;&nbsp;&nbsp;").join(
            f"<span style='color:{P['FG']}; background:{P['RAISED']};'>&nbsp;{k}&nbsp;</span>"
            f"&nbsp;<span style='color:{P['MUTED']}'>{v}</span>" for k, v in hints))

    # ---------------------------------------------------------- animation
    def _kick(self):
        if MOTION["on"] and not self.ticker.isActive():
            self.ticker.start()

    def _tick(self):
        now = time.monotonic()
        busy = (now - self.t_appear < 0.75 or now - self.hl_t0 < 0.35 or now - self.hover_t0 < 0.2
                or self.fading or any(now - t < 0.5 for t in self.pops.values())
                or any(now - t < 0.5 for t in self.mark_pops.values()) or self.app.ocr.pending)
        self.list.viewport().update()
        if not busy:
            self.ticker.stop()

    def row_appear(self, row: int) -> tuple[float, float]:
        if not MOTION["on"]:
            return 1.0, 0.0
        t = (time.monotonic() - self.t_appear) * 1000 - min(row, 14) * 26
        e = ease_out(t / 220)
        return e, (1 - e) * 12

    def row_fade(self, clip_id: int) -> float:
        t0 = self.fading.get(clip_id)
        if t0 is None:
            return 1.0
        return max(0.0, 1 - (time.monotonic() - t0) / 0.16)

    def pin_pop(self, clip_id: int) -> float:
        t0 = self.pops.get(clip_id)
        if t0 is None or not MOTION["on"]:
            return 1.0
        return ease_back((time.monotonic() - t0) / 0.35)

    def mark_pop(self, clip_id: int) -> float:
        t0 = self.mark_pops.get(clip_id)
        if t0 is None or not MOTION["on"]:
            return 1.0
        return ease_back((time.monotonic() - t0) / 0.3)

    def hover_amount(self, row: int) -> float:
        if not MOTION["on"]:
            return 1.0 if row == self.hover_row else 0.0
        t = (time.monotonic() - self.hover_t0) / 0.16
        if row == self.hover_row:
            return ease_out(t)
        if row == self.hover_prev:
            return 1 - ease_out(t)
        return 0.0

    def lift_amount(self) -> float:
        if not MOTION["on"]:
            return 1.0
        return ease_back((time.monotonic() - self.hl_t0) / 0.32) if self.hl_t0 else 1.0

    def _set_hover(self, row: int):
        if row != self.hover_row:
            self.hover_prev, self.hover_row = self.hover_row, row
            self.hover_t0 = time.monotonic()
            self._kick()
            self.list.viewport().update()

    def _count_up(self):
        total = self.store.count()
        if not MOTION["on"] or total < 2:
            return
        anim = QVariantAnimation(self)
        anim.setDuration(650)
        anim.setStartValue(0)
        anim.setEndValue(total)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.valueChanged.connect(lambda v: self.total.setText(_("{n} clips", n=f"{int(v):,}")))
        anim.start()
        self._count_anim = anim

    def _shake_search(self):
        if not MOTION["on"]:
            return
        base = self.search.pos()
        anim = QPropertyAnimation(self.search, b"pos", self)
        anim.setDuration(320)
        for i, dx in enumerate((0, -7, 6, -4, 3, -1, 0)):
            anim.setKeyValueAt(i / 6, base + QPoint(dx, 0))
        anim.start()
        self._shake = anim

    def is_masked(self, clip) -> bool:
        return bool(clip.secret) and self.app.settings.mask_secrets and clip.id not in self.revealed

    def toggle_reveal(self):
        clip = self.selected()
        if clip is None or not clip.secret:
            return
        self.revealed.symmetric_difference_update({clip.id})
        self.list.viewport().update()
        self.preview.show_clip(clip, animate=False)

    def mark_number(self, clip_id: int) -> int:
        return self.marks.index(clip_id) + 1 if clip_id in self.marks else 0

    def highlight_rect(self) -> QRect | None:
        item = self.list.currentItem()
        if item is None:
            return None
        target = self.list.visualItemRect(item)
        if not target.isValid():
            return None
        if self.list.row(item) in self.heads:
            target.setTop(target.top() + HEAD)
        rect = target
        if self.hl_from is not None and MOTION["on"]:
            e = ease_out((time.monotonic() - self.hl_t0) / 0.17)
            if e < 1:
                y = self.hl_from.y() + (target.y() - self.hl_from.y()) * e
                h = self.hl_from.height() + (target.height() - self.hl_from.height()) * e
                rect = QRect(target.x(), round(y), target.width(), round(h))
        self.hl_last = QRect(rect)
        return rect

    def indicator_rect(self) -> QRectF | None:
        """Windows-style selection pill: its leading edge moves first, so it stretches between rows."""
        item = self.list.currentItem()
        if item is None:
            return None
        target = self.list.visualItemRect(item)
        if not target.isValid():
            return None
        if self.list.row(item) in self.heads:
            target.setTop(target.top() + HEAD)

        def bar(rect):
            cy = rect.center().y() - 0.5
            return cy - 8, cy + 8
        t_top, t_bot = bar(target)
        x = target.left() + 6
        if self.hl_from is None or not MOTION["on"]:
            return QRectF(x, t_top, 3, 16)
        f_top, f_bot = bar(self.hl_from)
        t = time.monotonic() - self.hl_t0
        lead, trail = ease_out(t / 0.2), ease_out((t - 0.08) / 0.22)
        if t_top >= f_top:
            top, bot = f_top + (t_top - f_top) * trail, f_bot + (t_bot - f_bot) * lead
        else:
            top, bot = f_top + (t_top - f_top) * lead, f_bot + (t_bot - f_bot) * trail
        return QRectF(x, top, 3, max(6.0, bot - top))

    def _on_row(self, _row):
        if self.hl_last is not None and self.hl_last.isValid():
            self.hl_from = QRect(self.hl_last)
        self.hl_t0 = time.monotonic()
        self._kick()
        self.preview.show_clip(self.selected())
        clip = self.selected()
        if clip is not None and clip.kind == LINK:
            self.app.want_link_meta(clip)

    # ---------------------------------------------------------------- data
    def clip_for(self, clip_id):
        return self._clips.get(clip_id)

    def thumbnail(self, clip, w, h):
        key = (clip.id, w, h)
        pm = self._thumbs.get(key)
        if pm is None and clip.image:
            img = QImage.fromData(clip.image)
            if img.isNull():
                return None
            pm = QPixmap.fromImage(img.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self._thumbs[key] = pm
        return pm

    def _meta(self, clip):
        url = linkmeta.normalise(clip.text or "")
        if not url:
            return None
        if url not in self._titles:
            self._titles[url] = self.store.link_meta(url)
        return self._titles[url]

    def link_title(self, clip):
        meta = self._meta(clip)
        return meta[0] if meta else None

    def link_icon(self, clip, size: int = 16):
        meta = self._meta(clip)
        if not meta or not meta[1]:
            return None
        key = (clip.id, size)
        if key not in self._icons:
            self._icons[key] = pixmap_from_bytes(meta[1], size)
        return self._icons[key]

    def forget_link(self, url: str):
        self._titles.pop(url, None)
        self._icons.clear()

    def set_filter(self, key: str):
        changed = key != self.filter
        self.filter = key
        if key in self.chips:
            self.chips[key].setChecked(True)
        self.refresh(animate=changed)
        if key in self.chips:
            self.chip_row.set_active(self.chips[key])

    def set_gallery(self, on: bool):
        if on == self.gallery:
            return
        self.gallery = on
        lst = self.list
        if on:
            lst.setViewMode(QListView.IconMode)
            lst.setFlow(QListView.LeftToRight)
            lst.setWrapping(True)
            lst.setResizeMode(QListView.Adjust)
            lst.setGridSize(QSize(172, 134))
            lst.setMovement(QListView.Static)
            lst.setSpacing(0)
        else:
            lst.setViewMode(QListView.ListMode)
            lst.setFlow(QListView.TopToBottom)
            lst.setWrapping(False)
            lst.setGridSize(QSize())
        lst.setDragEnabled(True)
        lst.setDragDropMode(QListWidget.DragOnly)

    def columns(self) -> int:
        return max(1, self.list.viewport().width() // 172) if self.gallery else 1

    def visible_filters(self) -> list[str]:
        return [k for k, b in self.chips.items() if not b.isHidden()]

    def cycle_filter(self, step: int):
        keys = self.visible_filters()
        if not keys:
            return
        i = keys.index(self.filter) if self.filter in keys else 0
        self.set_filter(keys[(i + step) % len(keys)])

    def refresh(self, keep_row: int | None = None, animate: bool = False, select_id: int | None = None):
        text = self.search.text().strip()
        self.query_words = [w.lower() for w in text.split() if w and not w.startswith(";")]
        snippets = self.store.snippets()
        if self.filter == SNIPPET or text.startswith(";"):
            q = text.lstrip(";") if text.startswith(";") else text
            items = [s for s in self.store.snippets(q)] if q else snippets
            if text.startswith(";"):
                items = [s for s in items if s.trigger.lower().startswith(text.lower())] or items
            clips = [snippet_clip(s) for s in items]
        else:
            kinds = None
            tag = None
            if self.filter.startswith("tag:"):
                tag = self.filter[4:]
            elif self.filter not in ("all", "pinned"):
                kinds = [self.filter]
            clips = self.store.search(text, kinds=kinds, limit=400, pinned_only=self.filter == "pinned", tag=tag)
        self._clips = {c.id: c for c in clips}
        self.marks = [m for m in self.marks if m in self._clips or self.store.get(m) is not None]
        self.set_gallery(self.filter == IMAGE and not self.compact)

        self.heads = {}
        if clips and clips[0].kind != SNIPPET and not self.gallery:
            now = time.time()
            prev = None
            for i, c in enumerate(clips):
                label = _("Pinned") if c.pinned else day_group(c.last_used, now)
                if label != prev:
                    self.heads[i] = label
                    prev = label

        if animate:
            self.t_appear = time.monotonic()
            self._kick()
        self.hl_from = None
        self.hl_last = None
        self.list.blockSignals(True)
        self.list.clear()
        for c in clips:
            item = QListWidgetItem()
            item.setData(ROLE_ID, c.id)
            self.list.addItem(item)
        self.list.blockSignals(False)

        counts = self.store.counts()
        counts[SNIPPET] = len(snippets)
        self._sync_tag_chips(self.store.tags())
        for label, key in FILTERS:
            n = counts.get(key, 0)
            chip = self.chips[key]
            chip.setText(f"{_(label)}  {n}" if n else _(label))
            chip.setVisible(key in ("all", "pinned") or n > 0 or key == self.filter)
        total = counts.get("all", 0)
        self.total.setText(_("{n} clips", n=f"{total:,}"))
        self.update_hints()

        has = bool(clips)
        if not has and text and self._had_results:
            self._shake_search()
        self._had_results = has or not text
        self.list.setVisible(has)
        self.empty.setVisible(not has)
        if not has:
            hk = self.app.settings.hotkey
            if self.filter == SNIPPET and not text:
                self.empty.set_message(_("No snippets yet"), _("Save text you type often, then type its shortcut "
                                       "anywhere. Open Menu, then Snippets."))
            elif total == 0:
                self.empty.set_message(_("Your vault is empty"),
                                       _("Copy anything, anywhere. It lands here.\nPress {hk} to bring it back.", hk=hk))
            elif self.filter == "pinned" and not text:
                self.empty.set_message(_("Nothing pinned yet"),
                                       _("Select a clip and press Ctrl P to keep it here for good."))
            else:
                self.empty.set_message(_("No matches"), _("Nothing you've copied contains “{text}”.", text=text))
            self.preview.show_clip(None)
            return
        row = 0 if keep_row is None else max(0, min(keep_row, self.list.count() - 1))
        if select_id is not None:
            for i, c in enumerate(clips):
                if c.id == select_id:
                    row = i
        self.list.blockSignals(True)
        self.list.setCurrentRow(row)
        self.list.blockSignals(False)
        self.preview.show_clip(self.selected(), animate=animate or keep_row is None)
        sel = self.selected()
        if sel is not None and sel.kind == LINK:
            self.app.want_link_meta(sel)

    def selected(self):
        item = self.list.currentItem()
        return self._clips.get(item.data(ROLE_ID)) if item else None

    def say(self, text: str, error: bool = False, sticky: bool = False):
        self.toast.setStyleSheet(f"color: {P['DANGER'] if error else P['ACCENT']};")
        self.toast.setText(text)
        self.toast_anim.stop()
        self.toast_anim.setDuration(160)
        self.toast_anim.setStartValue(0.0 if MOTION["on"] else 1.0)
        self.toast_anim.setEndValue(1.0)
        self.toast_anim.start()
        if sticky:
            self.toast_timer.stop()
        else:
            self.toast_timer.start(3200 if error else 2600)

    def _toast_out(self):
        self.toast_anim.stop()
        self.toast_anim.setDuration(300)
        self.toast_anim.setStartValue(self.toast_fx.opacity())
        self.toast_anim.setEndValue(0.0)
        self.toast_anim.start()

    # ------------------------------------------------------------ showing
    def open(self, target_hwnd: int | None = None):
        self.target_hwnd = winapi.foreground_window() if target_hwnd is None else target_hwnd
        if self.anim is not None:
            self.anim.stop()
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.filter = "all"
        self.chips["all"].setChecked(True)
        self.marks = []
        self.revealed.clear()
        self.apply_layout()
        self.refresh(animate=True)
        self.chip_row.set_active(self.chips["all"], animate=False)
        self._count_up()
        pos = QCursor.pos()
        caret = winapi.caret_position() if self.app.settings.open_near_caret and target_hwnd is None else None
        if caret is not None:
            for sc in QGuiApplication.screens():
                g, dpr = sc.geometry(), sc.devicePixelRatio()
                lx, ly = g.x() + (caret[0] - g.x() * dpr) / dpr, g.y() + (caret[1] - g.y() * dpr) / dpr
                if g.contains(QPoint(int(lx), int(ly))):
                    pos = QPoint(int(lx), int(ly))
                    break
            else:
                caret = None
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        size = self.target_size()
        w = min(size.width(), area.width() - 20)
        h = min(size.height(), area.height() - 20)
        self.resize(w, h)
        x = area.left() + (area.width() - w) // 2
        y = area.top() + max(10, (area.height() - h) // 3)
        if caret is not None:  # just below the text cursor, like Win+V
            x = min(max(pos.x() - 60, area.left() + 6), area.right() - w - 6)
            y = pos.y() + 8
            if y + h > area.bottom() - 6:
                y = max(area.top() + 6, pos.y() - h - 30)
        if self._user_pos is not None and any(
                sc.availableGeometry().contains(self._user_pos + QPoint(w // 2, 40))
                for sc in QGuiApplication.screens()):
            x, y = self._user_pos.x(), self._user_pos.y()
        self.setWindowOpacity(0.0 if MOTION["on"] else 1.0)
        self.move(QPoint(x, y + 16) if MOTION["on"] else QPoint(x, y))
        self.show()
        self.apply_backdrop()
        self.raise_()
        self.activateWindow()
        winapi.focus_window(int(self.winId()))
        self.search.setFocus()
        self.lang.sync()
        if not self.app.settings.tour_done:
            QTimer.singleShot(400, self.show_tour)
        if not MOTION["on"]:
            return
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(160)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        slide = QPropertyAnimation(self, b"pos", self)
        slide.setDuration(240)
        slide.setStartValue(QPoint(x, y + 16))
        slide.setEndValue(QPoint(x, y))
        slide.setEasingCurve(QEasingCurve.OutBack)
        self.anim = QParallelAnimationGroup(self)
        self.anim.addAnimation(fade)
        self.anim.addAnimation(slide)
        self.anim.start()

    def close_animated(self):
        if not MOTION["on"] or not self.isVisible():
            self.hide()
            return
        if self.anim is not None:
            self.anim.stop()
        fade = QPropertyAnimation(self, b"windowOpacity", self)
        fade.setDuration(120)
        fade.setStartValue(self.windowOpacity())
        fade.setEndValue(0.0)
        fade.finished.connect(self.hide)
        self.anim = fade
        fade.start()

    def changeEvent(self, event):
        if event.type() == QEvent.ActivationChange and self.isVisible() and not self.isActiveWindow():
            QTimer.singleShot(60, self._hide_if_inactive)
        super().changeEvent(event)

    def _hide_if_inactive(self):
        if self.keep_open or self._busy or self.preview.editing:
            return
        if self.isVisible() and not self.isActiveWindow() and QApplication.activePopupWidget() is None \
                and QApplication.activeModalWidget() is None:
            self.close_animated()

    @property
    def keep_open(self) -> bool:
        return self.pin_window.isChecked()

    def set_keep_open(self, on: bool):
        self.pin_window.setText(_("Kept open") if on else _("Keep open"))
        self.app.settings.keep_open = on
        self.app.settings.save(SETTINGS_PATH)
        self.say(_("Stays open until you press Esc.") if on else _("Closes when you click elsewhere."))

    def toggle_compact(self):
        self.app.settings.compact = not self.app.settings.compact
        self.app.settings.save(SETTINGS_PATH)
        geo = self.geometry()
        self.apply_layout()
        size = self.target_size()
        if MOTION["on"]:
            anim = QPropertyAnimation(self, b"size", self)
            anim.setDuration(200)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.setStartValue(geo.size())
            anim.setEndValue(size)
            anim.start()
            self._resize_anim = anim
        else:
            self.resize(size)
        self.refresh(keep_row=self.list.currentRow())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_from is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_from)
            event.accept()

    def mouseReleaseEvent(self, event):
        if self._drag_from is not None:
            self._drag_from = None
            self._user_pos = self.pos()
        super().mouseReleaseEvent(event)

    # ------------------------------------------------------------ actions
    def paste_selected(self, paste: bool = True, text: str | None = None, cursor_back: int = 0):
        clip = self.selected()
        if clip is None:
            return
        if clip.kind == SNIPPET and text is None:
            text, cursor_back = expand(clip.text or "", clipboard=self.app.clipboard.text())
            self.store.snippet_used(clip.snippet_id)
        stay = self.keep_open
        if not stay:
            if self.anim is not None:
                self.anim.stop()
            self.hide()
        if text is not None:
            self.app.put_text(text, remember=clip.kind != SNIPPET)
        else:
            self.app.put_on_clipboard(clip)
        if paste and self.target_hwnd:
            winapi.focus_window(self.target_hwnd)
            QTimer.singleShot(90, winapi.send_ctrl_v)
            QTimer.singleShot(120, lambda: self.app.bubble(_("Pasted")))
            if cursor_back:
                QTimer.singleShot(220, lambda: winapi.tap(winapi.VK_LEFT, cursor_back))
        if stay:
            self.refresh()
            self.say(_("Pasted.") if paste and self.target_hwnd else _("Copied."))

    def paste_row(self, row: int):
        if row < self.list.count():
            self.list.setCurrentRow(row)
            self.paste_selected()

    def move_selection(self, delta: int):
        n = self.list.count()
        if n:
            self.list.setCurrentRow(max(0, min(n - 1, self.list.currentRow() + delta)))

    def toggle_mark(self, clip=None):
        clip = clip or self.selected()
        if clip is None or clip.kind == SNIPPET:
            return
        if clip.id in self.marks:
            self.marks.remove(clip.id)
        else:
            self.marks.append(clip.id)
            self.mark_pops[clip.id] = time.monotonic()
            self._kick()
        self.list.viewport().update()
        self.update_hints()
        if self.marks:
            self.say(f"{len(self.marks)} marked.")

    def marked_clips(self) -> list:
        out = []
        for cid in self.marks:
            c = self._clips.get(cid) or self.store.get(cid)
            if c is not None:
                out.append(c)
        return out

    def paste_merged(self):
        clips = self.marked_clips() or ([self.selected()] if self.selected() else [])
        texts = [c.text for c in clips if c.kind != IMAGE and c.text]
        if not texts:
            self.say(_("Mark text clips with Ctrl Space first."), error=True)
            return
        skipped = len(clips) - len(texts)
        self.marks = []
        self.paste_selected(text="\n".join(texts))
        if skipped:
            self.app.tray_message(_("Pasted {n} clips together. Skipped {skipped} image(s).", n=len(texts), skipped=skipped))

    def start_queue(self):
        clips = self.marked_clips()
        if len(clips) < 2:
            self.say(_("Mark two or more clips with Ctrl Space, in the order you want."), error=True)
            return
        if not winapi.IS_WINDOWS:
            self.say(_("Paste one by one works on Windows only."), error=True)
            return
        self.marks = []
        self.hide()
        self.app.start_queue([c.id for c in clips], self.target_hwnd)

    def toggle_pin(self):
        clip = self.selected()
        if clip and clip.kind != SNIPPET:
            row = self.list.currentRow()
            pinned = self.store.toggle_pin(clip.id)
            if pinned:
                self.pops[clip.id] = time.monotonic()
                self._kick()
            self.refresh(select_id=clip.id, keep_row=row)
            self.say(_("Pinned. It will never be deleted.") if pinned else _("Unpinned."))

    def delete_selected(self):
        clip = self.selected()
        if clip is None or clip.id in self.fading:
            return
        row = self.list.currentRow()

        def finish():
            self.fading.pop(clip.id, None)
            if clip.kind == SNIPPET:
                self.store.delete_snippet(clip.snippet_id)
                self.app.snippets_changed()
            else:
                self.store.delete(clip.id)
            if clip.id in self.marks:
                self.marks.remove(clip.id)
            for key in [k for k in self._thumbs if k[0] == clip.id]:
                self._thumbs.pop(key)
            self.refresh(keep_row=row)
            self.say(_("Deleted."))
        if MOTION["on"]:
            self.fading[clip.id] = time.monotonic()
            self._kick()
            QTimer.singleShot(170, finish)
        else:
            finish()

    def start_edit(self):
        clip = self.selected()
        if clip is None:
            return
        if clip.kind == SNIPPET:
            self.app.open_snippets(clip.snippet_id)
            return
        if clip.kind not in TEXT_KINDS_EDITABLE or self.compact:
            if self.compact:
                self.say(_("Switch to the full view (Ctrl M) to edit."), error=True)
            return
        self.preview.set_editing(True)
        self.say(_("Editing. Ctrl S saves, Esc cancels."), sticky=True)

    def save_edit(self):
        clip = self.selected()
        if clip is None:
            return
        new_text = self.preview.text.toPlainText()
        new_id = self.store.update_text(clip.id, new_text)
        self.preview.set_editing(False)
        if new_id is None:
            self.say(_("Nothing to save: the text is empty."), error=True)
            return
        if clip.id in self.marks and new_id != clip.id:
            self.marks[self.marks.index(clip.id)] = new_id
        self.refresh(select_id=new_id)
        self.search.setFocus()
        self.say(_("Saved."))

    def cancel_edit(self):
        self.preview.set_editing(False)
        self.preview.show_clip(self.selected(), animate=False)
        self.search.setFocus()
        self.say(_("Edit cancelled."))

    def open_link(self):
        clip = self.selected()
        if clip and clip.kind == LINK:
            url = linkmeta.normalise(clip.text or "") or (clip.text or "").strip()
            QDesktopServices.openUrl(QUrl(url))
            if not self.keep_open:
                self.close_animated()

    def _modal(self, fn):
        self._busy = True
        try:
            return fn()
        finally:
            self._busy = False
            if self.isVisible():
                self.activateWindow()
                self.search.setFocus()

    def show_actions(self, anchor: QWidget | None = None, at: QPoint | None = None, only_ai: bool = False):
        clip = self.selected()
        if clip is None:
            return
        menu = QMenu(self)
        menu.setStyleSheet(build_menu_style())
        if only_ai:
            self._fill_ai_menu(menu, clip)
        else:
            menu.addAction(_("Paste"), lambda: self.paste_selected())
            menu.addAction(_("Copy without pasting"), lambda: self.paste_selected(paste=False))
            if clip.kind != SNIPPET:
                menu.addAction(_("Unpin") if clip.pinned else _("Pin"), self.toggle_pin)
                menu.addAction(_("Unmark") if clip.id in self.marks else _("Mark for pasting together"), self.toggle_mark)
            if self.marks:
                menu.addAction(_("Paste {n} marked together", n=len(self.marks)), self.paste_merged)
                menu.addAction(_("Paste {n} marked one by one", n=len(self.marks)), self.start_queue)
            if clip.kind == SNIPPET or clip.kind in TEXT_KINDS_EDITABLE:
                menu.addAction(_("Edit"), self.start_edit)
            menu.addSeparator()
            if clip.kind == LINK:
                menu.addAction(_("Open in browser"), self.open_link)
            if clip.kind == PATH:
                path = clip.text.strip().strip('"')
                menu.addAction(_("Show in Explorer"), lambda: QDesktopServices.openUrl(
                    QUrl.fromLocalFile(path if os.path.isdir(path) else os.path.dirname(path))))
            if clip.kind == IMAGE:
                found = split_image_text(clip)
                if found:
                    menu.addAction(_("Paste the text in this image"), lambda: self.paste_selected(text=found))
                elif clip.id not in self.app.ocr.pending and ocr.available():
                    menu.addAction(_("Read text in this image"), lambda: self.app.read_image(clip.id))
            elif clip.kind != SNIPPET:
                sub = menu.addMenu(_("Paste as"))
                for label, _fn in transforms.available(clip.kind):
                    sub.addAction(_(label), lambda l=label: self.paste_transformed(l))
            if clip.kind != SNIPPET:
                menu.addAction(icons.icon(icons.NOTE, P["FG"], 14), _("Pin to screen as a sticky note"),
                               self.pin_to_screen)
            if clip.kind == FILES:
                first = (clip.text or "").splitlines()[0] if clip.text else ""
                menu.addAction(_("Show in Explorer"), lambda: QDesktopServices.openUrl(
                    QUrl.fromLocalFile(os.path.dirname(first))))
            if clip.kind not in (IMAGE, FILES):
                self._fill_ai_menu(menu.addMenu(_("Ask Claude")), clip)
                menu.addAction(_("Show as QR code"), lambda: self.app.show_qr(clip.text or ""))
            if clip.kind != SNIPPET:
                coll = menu.addMenu(_("Collection"))
                for tag, _ in self.store.tags():
                    a = coll.addAction(tag, lambda t=tag: self.set_tag(t))
                    a.setCheckable(True)
                    a.setChecked(tag == clip.tag)
                if self.store.tags():
                    coll.addSeparator()
                coll.addAction(_("New collection…"), self.new_tag)
                if clip.tag:
                    coll.addAction(_("Remove from collection"), lambda: self.set_tag(None))
                if clip.kind != IMAGE and not clip.text.startswith(";"):
                    menu.addAction(_("Save as snippet…"), lambda: self.app.snippet_from(clip))
            menu.addSeparator()
            menu.addAction(_("Delete"), self.delete_selected)
        if at is None:
            if anchor is not None:
                at = anchor.mapToGlobal(QPoint(0, anchor.height() + 4))
            else:
                rect = self.list.visualItemRect(self.list.currentItem())
                at = self.list.viewport().mapToGlobal(rect.bottomLeft() + QPoint(20, 0))
        self._modal(lambda: menu.exec(at))

    def _fill_ai_menu(self, menu: QMenu, clip):
        if not self.app.settings.ai_key:
            menu.addAction(_("Set up AI actions…"), self.app.open_settings)
            return
        for label in ai.ACTIONS:
            menu.addAction(_(label), lambda l=label: self.app.run_ai(clip, l))

    def pin_to_screen(self):
        clip = self.selected()
        if clip is not None and clip.kind != SNIPPET:
            self.app.open_sticky(clip.id)
            if not self.keep_open:
                self.close_animated()

    def show_cheatsheet(self):
        if self.overlay is not None:
            return
        self.overlay = Cheatsheet(self.frame)
        self.overlay.done.connect(self._overlay_closed)
        self.overlay.open()

    def show_tour(self):
        if self.overlay is not None:
            return
        self.overlay = Tour(self.frame, self.app.settings.hotkey, self.app.settings.grab_hotkey)
        self.overlay.done.connect(self._tour_done)
        self.overlay.language.connect(self.app.switch_language)
        self.overlay.open()

    def _tour_done(self):
        self._overlay_closed()
        self.app.settings.tour_done = True
        self.app.settings.save(SETTINGS_PATH)

    def _overlay_closed(self):
        self.overlay = None
        if self.isVisible():
            self.search.setFocus()

    def show_main_menu(self):
        menu = QMenu(self)
        menu.setStyleSheet(build_menu_style())
        self.app.fill_tools_menu(menu)
        self._modal(lambda: menu.exec(self.menu_btn.mapToGlobal(QPoint(0, self.menu_btn.height() + 4))))

    def set_tag(self, tag):
        clip = self.selected()
        if clip is None:
            return
        self.store.set_tag(clip.id, tag)
        self.refresh(select_id=clip.id, keep_row=self.list.currentRow())
        self.say(_("Added to {tag}.", tag=tag) if tag else _("Removed from the collection."))

    def new_tag(self):
        name, ok = self._modal(lambda: QInputDialog.getText(self, _("New collection"), _("Name, for example Work:")))
        if ok and name.strip():
            self.set_tag(name.strip()[:30])

    def paste_transformed(self, label: str):
        clip = self.selected()
        if clip is None:
            return
        try:
            out = transforms.apply(label, clip.text or "")
        except ValueError as exc:
            self.say(_("Can't do that: {error}", error=exc), error=True)
            return
        self.paste_selected(text=out)

    def eventFilter(self, obj, event):
        if not hasattr(self, "preview"):  # still being built
            return False
        et = event.type()
        if obj is self.list.viewport() and et == QEvent.MouseMove:
            idx = self.list.indexAt(event.position().toPoint())
            self._set_hover(idx.row() if idx.isValid() else -1)
        if obj is self.list.viewport() and et == QEvent.Leave:
            self._set_hover(-1)
        if obj is self.list.viewport() and et == QEvent.MouseButtonPress:
            if event.modifiers() & Qt.ControlModifier and event.button() == Qt.LeftButton:
                item = self.list.itemAt(event.position().toPoint())
                if item is not None:
                    self.toggle_mark(self._clips.get(item.data(ROLE_ID)))
                    return True
        if obj is self.preview.text and et == QEvent.KeyPress and self.preview.editing:
            key, mods = event.key(), event.modifiers()
            if key == kv(Qt.Key_Escape):
                self.cancel_edit()
                return True
            if mods & Qt.ControlModifier and key in (kv(Qt.Key_S), kv(Qt.Key_Return), kv(Qt.Key_Enter)):
                self.save_edit()
                return True
            return False
        if obj is self.search and et == QEvent.KeyPress:
            key, mods = event.key(), event.modifiers()
            ctrl = bool(mods & Qt.ControlModifier)
            shift = bool(mods & Qt.ShiftModifier)
            if key == kv(Qt.Key_Escape):
                if self.search.text():
                    self.search.clear()
                elif self.marks:
                    self.marks = []
                    self.list.viewport().update()
                    self.update_hints()
                else:
                    self.close_animated()
                return True
            if key in (kv(Qt.Key_Down), kv(Qt.Key_Up)):
                step = self.columns()
                self.move_selection(step if key == kv(Qt.Key_Down) else -step)
                return True
            if self.gallery and not self.search.text() and key in (kv(Qt.Key_Left), kv(Qt.Key_Right)):
                self.move_selection(1 if key == kv(Qt.Key_Right) else -1)
                return True
            if key == kv(Qt.Key_F1) or (event.text() == "?" and not self.search.text()):
                self.show_cheatsheet()
                return True
            if key in (kv(Qt.Key_PageDown), kv(Qt.Key_PageUp)):
                self.move_selection(8 if key == kv(Qt.Key_PageDown) else -8)
                return True
            if key in (kv(Qt.Key_Tab), kv(Qt.Key_Backtab)):
                self.cycle_filter(-1 if shift or key == kv(Qt.Key_Backtab) else 1)
                return True
            if key in (kv(Qt.Key_Return), kv(Qt.Key_Enter)):
                if ctrl:
                    self.paste_merged()
                else:
                    self.paste_selected(paste=not shift)
                return True
            if ctrl and key == kv(Qt.Key_Space):
                self.toggle_mark()
                return True
            if ctrl and kv(Qt.Key_1) <= key <= kv(Qt.Key_9):
                self.paste_row(key - kv(Qt.Key_1))
                return True
            shortcuts = {kv(Qt.Key_P): self.toggle_pin, kv(Qt.Key_T): self.pin_window.toggle,
                         kv(Qt.Key_K): self.show_actions, kv(Qt.Key_J): lambda: self.show_actions(only_ai=True),
                         kv(Qt.Key_E): self.start_edit, kv(Qt.Key_Q): self.start_queue,
                         kv(Qt.Key_M): self.toggle_compact, kv(Qt.Key_Comma): self.app.open_settings,
                         kv(Qt.Key_R): self.toggle_reveal, kv(Qt.Key_N): self.pin_to_screen,
                         kv(Qt.Key_G): self.app.grab_text, kv(Qt.Key_Slash): self.show_cheatsheet}
            if ctrl and key in shortcuts:
                shortcuts[key]()
                return True
            if shift and key == kv(Qt.Key_Delete):
                self.delete_selected()
                return True
        return super().eventFilter(obj, event)


# ------------------------------------------------------------------ the app
class ClipVault:
    def __init__(self, app: QApplication):
        self.app = app
        self.showcase = "--screenshots" in sys.argv
        if self.showcase:
            from . import showcase
            showcase.reset(DATA)
        self.settings = Settings.load(SETTINGS_PATH)
        if self.showcase:
            self.settings.language, self.settings.animations = "English", False
            self.settings.tour_done, self.settings.first_run = True, False
            self.settings.keep_open, self.settings.backdrop = True, "None"
            self.settings.expand_snippets, self.settings.plain_hotkey, self.settings.grab_hotkey = False, "Off", "Off"
        i18n.set_language(i18n.resolve(self.settings.language))
        MOTION["on"] = self.settings.animations
        self._system_dark = winapi.system_dark()
        self._accent = winapi.system_accent()
        apply_palette(themes.resolve(self.settings.theme, self._system_dark, self._accent))
        self.icon = app_icon()
        app.setWindowIcon(self.icon)
        self.store = Store(DB_PATH)
        self.store.prune(self.settings.keep_days, self.settings.max_items)
        self.paused = False
        self._ignore_until = 0.0
        self.queue: list[int] = []
        self.queue_total = 0
        self.phone: PhoneServer | None = None
        self.phone_cache: list = []

        self.ocr = OcrWorker()
        self.ocr.done.connect(self.on_ocr_done)
        self.ocr.failed.connect(self.on_ocr_failed)
        self._ocr_warned = False
        self.runner = Runner()
        self.runner.done.connect(self.on_job_done)
        self.keys = KeyListener()
        self.keys.trigger.connect(self.expand_snippet)
        self.keys.pasted.connect(lambda: QTimer.singleShot(260, self.advance_queue))
        self.bridge = PhoneBridge()
        self.bridge.received.connect(self.on_phone_text)
        self.bridge.image.connect(self.on_phone_image)

        self.clipboard = QGuiApplication.clipboard()
        self.clipboard.dataChanged.connect(self.on_clipboard)

        self.vault = Vault(self)
        self.vault.setWindowIcon(self.icon)
        self._bubble = Bubble()
        self.grabber = ScreenGrab()
        self.grabber.grabbed.connect(self.on_grabbed)
        self.stickies: dict[int, StickyNote] = {}
        self.sticky_timer = QTimer()
        self.sticky_timer.setSingleShot(True)
        self.sticky_timer.timeout.connect(self._save_stickies)
        self.vault.winId()  # the native window receives WM_HOTKEY
        self.hotkey_filter = HotkeyFilter({HOTKEY_ID: self.toggle, PLAIN_HOTKEY_ID: self.paste_plain,
                                           GRAB_HOTKEY_ID: self.grab_text})
        app.installNativeEventFilter(self.hotkey_filter)

        self.tray = QSystemTrayIcon(self.icon, app)
        self.tray.activated.connect(self.on_tray)
        self.tray.setContextMenu(self.build_menu())
        self.update_tooltip()
        self.tray.show()
        self.hotkey_ok = self.register_hotkey() if not self.showcase else False
        if self.showcase:
            self.paused = True  # don't record the real clipboard into the sample vault
        self.update_keys()

        self.prune_timer = QTimer()
        self.prune_timer.timeout.connect(lambda: self.store.prune(self.settings.keep_days, self.settings.max_items))
        self.prune_timer.start(60 * 60 * 1000)
        self.theme_timer = QTimer()  # follow Windows light/dark when the theme is Auto
        self.theme_timer.timeout.connect(self._check_system_theme)
        self.theme_timer.start(5000)
        self.phone_timer = QTimer()
        self.phone_timer.timeout.connect(self._update_phone_cache)
        self.secret_timer = QTimer()
        self.secret_timer.timeout.connect(self._expire_secrets)
        self.secret_timer.start(30_000)

        if self.settings.read_image_text:
            QTimer.singleShot(3000, self._ocr_backlog)
        if not self.showcase:
            QTimer.singleShot(800, self._restore_stickies)

        if self.showcase:
            from .showcase import Director
            self.director = Director(self, os.path.join(winapi.PROJECT_DIR, "docs", "screenshots"))
            self.director.seed()
            self.director.start()
        if self.settings.first_run:
            self.settings.first_run = False
            self.settings.save(SETTINGS_PATH)
            if winapi.IS_WINDOWS and not winapi.autostart_enabled():
                winapi.set_autostart(True)
                self.autostart_act.setChecked(True)
            if not self.store.snippets():
                try:
                    self.store.add_snippet(";date", _("Today's date"), "{date}")
                    self.store.add_snippet(";shrug", "Shrug", "¯\\_(ツ)_/¯")
                except ValueError:
                    pass
                self.update_keys()

    def bubble(self, text: str):
        self._bubble.pop(text, QCursor.pos())

    def _expire_secrets(self):
        n = self.store.delete_expired_secrets(self.settings.secret_minutes)
        if n and self.vault.isVisible() and not self.vault.preview.editing:
            self.vault.refresh(keep_row=self.vault.list.currentRow())

    def ask_restart(self):
        box = QMessageBox(QMessageBox.Question, APP_NAME, _("Restart ClipVault now to switch the language?"),
                          QMessageBox.Yes | QMessageBox.No)
        box.setWindowFlag(Qt.WindowStaysOnTopHint)
        if box.exec() == QMessageBox.Yes:
            self.restart()

    def restart(self):
        from PySide6.QtCore import QProcess
        exe, args = winapi.launch_target()
        arglist = [a.strip('"') for a in args.split('" "')] if args else []
        self.quit()
        QProcess.startDetached(exe.strip('"'), arglist + ["--restarted"])

    # ------------------------------------------------------------ language
    def switch_language(self, code: str):
        self.settings.language = "Türkçe" if code == "tr" else "English"
        self.settings.save(SETTINGS_PATH)
        i18n.set_language(code)
        self.rebuild_ui(show=self.vault.isVisible())

    def rebuild_ui(self, show: bool):
        """Build the window and tray menu again, so every text switches language at once."""
        old = self.vault
        target = old.target_hwnd
        for hid in (HOTKEY_ID, PLAIN_HOTKEY_ID, GRAB_HOTKEY_ID):
            winapi.unregister_hotkey(int(old.winId()), hid)
        geo = old.geometry()
        self.vault = Vault(self)
        self.vault.setWindowIcon(self.icon)
        self.vault._user_pos = old._user_pos
        self.vault.winId()
        old.hide()
        old.deleteLater()
        self.tray.setContextMenu(self.build_menu())
        self.update_tooltip()
        self.register_hotkey()
        if show:
            self.vault.open(target_hwnd=target)
            self.vault.move(geo.topLeft())
            self.vault.say(_("Language: English") if not i18n.is_tr() else _("Language: Türkçe"))

    # --------------------------------------------------------- screen text
    def grab_text(self):
        """Freeze the screen, let the user drag a box, and copy the text inside it."""
        self.vault.hide()
        QTimer.singleShot(180, self.grabber.begin)

    def on_grabbed(self, img: QImage):
        png = self._png(img)
        self.bubble(_("Reading text…"))
        self.runner.submit(f"grab:{time.monotonic()}", self._ocr_png, png)
        self._grab_png = png
        self._grab_size = (img.width(), img.height())

    @staticmethod
    def _ocr_png(png: bytes) -> str:
        folder = os.path.join(DATA, "ocr")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"grab-{int(time.time() * 1000)}.png")
        with open(path, "wb") as f:
            f.write(png)
        try:
            return ocr.read_text(path, folder)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    def _grab_finished(self, text, error: str):
        if error:
            self.tray_message(_("Couldn't read the text: {error}", error=error[:180]), warn=True, ms=6000)
            return
        if text:
            self._ignore_until = time.monotonic() + 0.6
            self.clipboard.setText(text)
            self.store.add_text(text, "Screen")
            self.bubble(_("Text copied"))
        else:  # no words found: keep the picture instead
            w, h = self._grab_size
            res = self.store.add_image(self._grab_png, w, h, "Screen")
            self._ignore_until = time.monotonic() + 0.6
            self.clipboard.setImage(QImage.fromData(self._grab_png))
            if res:
                self.store.set_image_text(res[0], "")
            self.bubble(_("No text found, copied the picture"))
        self.flash_tray()

    # -------------------------------------------------------------- sticky
    def open_sticky(self, clip_id: int, geometry: QRect | None = None):
        if clip_id in self.stickies:
            self.stickies[clip_id].raise_()
            return
        clip = self.store.get(clip_id)
        if clip is None:
            return
        note = StickyNote(clip, geometry)
        note.closed.connect(self._sticky_closed)
        note.moved.connect(lambda _id: self.sticky_timer.start(600))
        note.copy_requested.connect(self._sticky_copy)
        self.stickies[clip_id] = note
        note.show()
        self.sticky_timer.start(300)

    def _sticky_closed(self, clip_id: int):
        self.stickies.pop(clip_id, None)
        if not getattr(self, "_quitting", False):
            self.sticky_timer.start(100)

    def _sticky_copy(self, clip_id: int):
        clip = self.store.get(clip_id)
        if clip is not None:
            self.put_on_clipboard(clip)
            self.bubble(_("Copied"))

    def _save_stickies(self):
        self.settings.stickies = [{"id": cid, "x": n.x(), "y": n.y(), "w": n.width(), "h": n.height()}
                                  for cid, n in self.stickies.items()]
        self.settings.save(SETTINGS_PATH)

    def _restore_stickies(self):
        for d in list(self.settings.stickies):
            try:
                self.open_sticky(int(d["id"]), QRect(int(d["x"]), int(d["y"]), int(d["w"]), int(d["h"])))
            except (KeyError, TypeError, ValueError):
                pass

    def paste_plain(self):
        """Paste what's on the clipboard as plain text (no fonts, colours or links)."""
        text = self.clipboard.text()
        if not text:
            self.bubble(_("Nothing to paste"))
            return
        winapi.release_modifiers()
        self._ignore_until = time.monotonic() + 0.6
        self.clipboard.setText(text)
        QTimer.singleShot(60, winapi.send_ctrl_v)
        QTimer.singleShot(90, lambda: self.bubble(_("Pasted as plain text")))

    def tray_message(self, text: str, warn: bool = False, ms: int = 3500):
        self.tray.showMessage(APP_NAME, text, QSystemTrayIcon.Warning if warn else QSystemTrayIcon.Information, ms)

    # -------------------------------------------------------------- themes
    def set_theme(self, name: str, save: bool = True):
        self.settings.theme = name
        if save:
            self.settings.save(SETTINGS_PATH)
        apply_palette(themes.resolve(name, self._system_dark, self._accent))
        self.icon = app_icon()
        self.app.setWindowIcon(self.icon)
        self.tray.setIcon(self.icon)
        self.vault.setWindowIcon(self.icon)
        self._menu.setStyleSheet(build_menu_style())
        crossfade(self.vault, self.vault.restyle)
        for a in self.theme_actions.actions():
            a.setChecked(a.data() == name)

    def _check_system_theme(self):
        dark, accent = winapi.system_dark(), winapi.system_accent()
        if (dark, accent) != (self._system_dark, self._accent):
            self._system_dark, self._accent = dark, accent
            if self.settings.theme == themes.AUTO or self.settings.theme.startswith("Windows"):
                self.set_theme(self.settings.theme, save=False)

    def flash_tray(self):
        if not MOTION["on"]:
            return
        bright = themes.mix(P["ACCENT"], "#ffffff", 0.55)
        self.tray.setIcon(app_icon(accent=bright))
        QTimer.singleShot(420, lambda: self.tray.setIcon(self.icon))

    # -------------------------------------------------------------- hotkey
    def register_hotkey(self) -> bool:
        hwnd = int(self.vault.winId())
        for hid in (HOTKEY_ID, PLAIN_HOTKEY_ID, GRAB_HOTKEY_ID):
            winapi.unregister_hotkey(hwnd, hid)
        for hid, key in ((PLAIN_HOTKEY_ID, self.settings.plain_hotkey), (GRAB_HOTKEY_ID, self.settings.grab_hotkey)):
            if key == "Off":
                continue
            m, vk = parse_hotkey(key)
            if not winapi.register_hotkey(hwnd, hid, m, vk) and winapi.IS_WINDOWS:
                self.tray_message(_("{key} is used by another app. Pick another shortcut in Settings.", key=key),
                                  warn=True, ms=6000)
        mods, vk = parse_hotkey(self.settings.hotkey)
        ok = winapi.register_hotkey(hwnd, HOTKEY_ID, mods, vk)
        if not ok and winapi.IS_WINDOWS:
            self.tray_message(f"{self.settings.hotkey} is used by another app. Pick another shortcut in Settings.",
                              warn=True, ms=6000)
        return ok

    def update_keys(self):
        triggers = [s.trigger for s in self.store.snippets()]
        self.keys.update(self.settings.expand_snippets and winapi.IS_WINDOWS, bool(self.queue), triggers)

    def snippets_changed(self):
        self.update_keys()
        if self.vault.isVisible():
            self.vault.refresh(keep_row=self.vault.list.currentRow())

    def update_tooltip(self):
        if self.queue:
            state = f"paste queue: {len(self.queue)} left"
        else:
            state = "paused" if self.paused else self.settings.hotkey
        self.tray.setToolTip(f"{APP_NAME}  ({state})")
        self.open_act.setText(_("Open ClipVault") + f"\t{self.settings.hotkey}")
        self.stop_queue_act.setVisible(bool(self.queue))

    # --------------------------------------------------------------- menus
    def fill_tools_menu(self, menu: QMenu):
        c = P["FG"]
        menu.addAction(icons.icon(icons.CROP, c), _("Grab text from the screen") + f"\t{self.settings.grab_hotkey}",
                       self.grab_text)
        menu.addAction(icons.icon(icons.TAG, c), _("Snippets…"), self.open_snippets)
        menu.addAction(icons.icon(icons.PHONE, c), _("Phone link…"), self.open_phone)
        menu.addAction(icons.icon(icons.CHART, c), _("Statistics…"), self.open_stats)
        menu.addSeparator()
        menu.addAction(icons.icon(icons.BACKUP, c), _("Back up…"), self.backup)
        menu.addAction(icons.icon(icons.RESTORE, c), _("Restore from backup…"), self.restore)
        menu.addSeparator()
        menu.addAction(icons.icon(icons.KEYBOARD, c), _("Keyboard shortcuts"), self._show_cheatsheet)
        menu.addAction(icons.icon(icons.HELP, c), _("Show the tour"), self._show_tour)
        menu.addAction(icons.icon(icons.SETTINGS, c), _("Settings…"), self.open_settings)

    def _show_cheatsheet(self):
        if not self.vault.isVisible():
            self.show_vault(0)
        QTimer.singleShot(250, self.vault.show_cheatsheet)

    def _show_tour(self):
        if not self.vault.isVisible():
            self.show_vault(0)
        QTimer.singleShot(250, self.vault.show_tour)

    def build_menu(self) -> QMenu:
        menu = QMenu()
        menu.setStyleSheet(build_menu_style())
        self.open_act = menu.addAction(_("Open ClipVault"), lambda: self.show_vault(0))
        self.stop_queue_act = menu.addAction(_("Stop paste queue"), self.stop_queue)
        menu.addSeparator()
        self.fill_tools_menu(menu)
        menu.addSeparator()
        theme_menu = menu.addMenu(_("Theme"))
        self.theme_actions = QActionGroup(menu)
        self.theme_actions.setExclusive(True)
        for name in themes.NAMES:
            a = QAction(_("Match Windows") if name == themes.AUTO else name, theme_menu)
            a.setCheckable(True)
            a.setData(name)
            a.setChecked(name == self.settings.theme)
            a.triggered.connect(lambda _=False, n=name: self.set_theme(n))
            self.theme_actions.addAction(a)
            theme_menu.addAction(a)
            if name == themes.AUTO:
                theme_menu.addSeparator()
        self.pause_act = QAction(_("Pause recording"), menu)
        self.pause_act.setCheckable(True)
        self.pause_act.toggled.connect(self.set_paused)
        menu.addAction(self.pause_act)
        self.autostart_act = QAction(_("Start with Windows"), menu)
        self.autostart_act.setCheckable(True)
        self.autostart_act.setChecked(winapi.autostart_enabled())
        self.autostart_act.setEnabled(winapi.IS_WINDOWS)
        self.autostart_act.toggled.connect(winapi.set_autostart)
        menu.addAction(self.autostart_act)
        menu.addAction(_("Clear history…"), self.clear_history)
        menu.addSeparator()
        about = menu.addAction(f"ClipVault {__version__}")
        about.setEnabled(False)
        menu.addAction(_("Quit"), self.quit)
        self._menu = menu
        return menu

    # ------------------------------------------------------------ handlers
    def on_tray(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.toggle(from_tray=True)

    def toggle(self, from_tray: bool = False):
        if self.vault.isVisible() and self.vault.windowOpacity() > 0.5 and (
                self.vault.isActiveWindow() or from_tray):
            self.vault.close_animated()
        else:
            self.show_vault(0 if from_tray else None)

    def show_vault(self, target_hwnd=None):
        self.vault.open(target_hwnd)

    def set_paused(self, paused: bool):
        self.paused = paused
        self.update_tooltip()

    def _dialog(self, dlg) -> int:
        self.vault.hide()
        dlg.raise_()
        dlg.activateWindow()
        return dlg.exec()

    def open_settings(self):
        old_hotkey = (self.settings.hotkey, self.settings.plain_hotkey, self.settings.grab_hotkey)
        old_backdrop = self.settings.backdrop
        old_lang = self.settings.language
        dlg = SettingsDialog(self)
        if self._dialog(dlg) == QDialog.Accepted:
            dlg.apply()
            MOTION["on"] = self.settings.animations
            self.settings.save(SETTINGS_PATH)
            if old_backdrop != self.settings.backdrop:
                self.vault.apply_backdrop()
            self.vault.apply_layout()
            self.set_theme(self.settings.theme)
            self.store.prune(self.settings.keep_days, self.settings.max_items)
            self.autostart_act.blockSignals(True)
            self.autostart_act.setChecked(winapi.autostart_enabled())
            self.autostart_act.blockSignals(False)
            if (self.settings.hotkey, self.settings.plain_hotkey, self.settings.grab_hotkey) != old_hotkey:
                self.hotkey_ok = self.register_hotkey()
            if self.settings.language != old_lang:
                i18n.set_language(i18n.resolve(self.settings.language))
                self.rebuild_ui(show=False)
            self.update_tooltip()
            self.update_keys()
            if self.settings.read_image_text:
                self._ocr_backlog()

    def open_snippets(self, select_id: int | None = None):
        self._dialog(SnippetsDialog(self, select_id))
        self.update_keys()

    def snippet_from(self, clip):
        trigger, ok = QInputDialog.getText(None, _("Save as snippet"), _("Shortcut to type, for example ;addr:"),
                                           QLineEdit.Normal, ";")
        if not ok:
            return
        try:
            sid = self.store.add_snippet(trigger, preview(clip.text or "", 40), clip.text or "")
        except ValueError as exc:
            self.tray_message(_("Couldn't save the snippet: {error}.", error=exc), warn=True)
            return
        self.update_keys()
        self.tray_message(_("Saved. Type {trigger} in any app to insert it.", trigger=trigger.strip()))
        del sid

    def open_stats(self):
        self._dialog(StatsDialog(self))

    def open_phone(self):
        self._dialog(PhoneDialog(self))

    def show_qr(self, text: str):
        self._dialog(QrDialog(self, text))

    def clear_history(self):
        box = QMessageBox(QMessageBox.Warning, APP_NAME,
                          _("Delete every clip except pinned ones?\nThis can't be undone."),
                          QMessageBox.Yes | QMessageBox.Cancel)
        box.setWindowFlag(Qt.WindowStaysOnTopHint)
        if box.exec() == QMessageBox.Yes:
            n = self.store.clear(keep_pinned=True)
            self.vault._thumbs.clear()
            self.tray_message(_("Deleted {n} clips.", n=n))

    def backup(self):
        self.vault.hide()
        default = os.path.join(os.path.expanduser("~"), "Documents",
                               time.strftime("ClipVault backup %Y-%m-%d.json"))
        path, _f = QFileDialog.getSaveFileName(None, _("Back up ClipVault"), default, _("ClipVault backup") + " (*.json)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.store.export_data(), f, ensure_ascii=False)
        except OSError as exc:
            self.tray_message(_("Backup failed: {error}", error=exc), warn=True)
            return
        self.tray_message(_("Backed up {n} clips to {file}.", n=f"{self.store.count():,}", file=os.path.basename(path)))

    def restore(self):
        self.vault.hide()
        path, _f = QFileDialog.getOpenFileName(None, _("Restore ClipVault backup"), os.path.expanduser("~"),
                                               _("ClipVault backup") + " (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                clips, snips = self.store.import_data(json.load(f))
        except (OSError, ValueError) as exc:
            self.tray_message(_("Couldn't restore: {error}", error=exc), warn=True)
            return
        self.update_keys()
        self.tray_message(_("Restored {n} clips and {s} snippets. Duplicates were skipped.", n=f"{clips:,}", s=snips))

    def quit(self):
        self._quitting = True
        self._save_stickies()
        for note in list(self.stickies.values()):
            note.close()
        for hid in (HOTKEY_ID, PLAIN_HOTKEY_ID, GRAB_HOTKEY_ID):
            winapi.unregister_hotkey(int(self.vault.winId()), hid)
        self.keys.update(False, False, [])
        self.stop_phone()
        self.tray.hide()
        self.store.close()
        self.app.quit()

    # -------------------------------------------------------- paste queue
    def start_queue(self, ids: list[int], target_hwnd: int):
        self.queue = list(ids)
        self.queue_total = len(ids)
        self.update_keys()
        if not self.keys.running:
            self.queue = []
            self.tray_message(_("Paste one by one couldn't start on this PC."), warn=True)
            return
        self.advance_queue(first=True)
        if target_hwnd:
            winapi.focus_window(target_hwnd)
        self.tray_message(_("Paste queue ready: {n} clips. Each Ctrl+V pastes the next one.", n=self.queue_total))

    def advance_queue(self, first: bool = False):
        if not self.queue:
            return
        cid = self.queue.pop(0)
        clip = self.store.get(cid)
        if clip is not None:
            self.put_on_clipboard(clip)
        if not first:
            self.bubble(_("{n} left", n=len(self.queue)) if self.queue else _("Last one"))
        if not self.queue:
            if not first:
                QTimer.singleShot(400, lambda: self.tray_message(_("Paste queue finished.")))
            self.update_keys()
        self.update_tooltip()

    def stop_queue(self):
        self.queue = []
        self.update_keys()
        self.update_tooltip()

    # ------------------------------------------------------------ snippets
    def expand_snippet(self, trigger: str):
        snip = next((s for s in self.store.snippets() if s.trigger == trigger), None)
        if snip is None or self.paused:
            return
        old_text = self.clipboard.text()
        old_image = self.clipboard.image() if self.clipboard.mimeData() and \
            self.clipboard.mimeData().hasImage() else None
        text, back = expand(snip.body, clipboard=old_text)
        self.store.snippet_used(snip.id)

        def go():
            winapi.release_modifiers()
            winapi.tap(winapi.VK_BACK, len(trigger))
            self._ignore_until = time.monotonic() + 1.5
            self.clipboard.setText(text)
            QTimer.singleShot(40, winapi.send_ctrl_v)
            self.bubble(snip.name or snip.trigger)
            if back:
                QTimer.singleShot(140, lambda: winapi.tap(winapi.VK_LEFT, back))

            def restore():
                self._ignore_until = time.monotonic() + 0.6
                if old_image is not None and not old_image.isNull():
                    self.clipboard.setImage(old_image)
                elif old_text:
                    self.clipboard.setText(old_text)
            QTimer.singleShot(700, restore)
        QTimer.singleShot(25, go)

    # ------------------------------------------------------------------ AI
    def run_ai(self, clip, action: str):
        if not self.settings.ai_key:
            self.open_settings()
            return
        key = f"ai:{clip.id}:{action}"
        if self.runner.submit(key, ai.run, self.settings.ai_key, action, clip.text or "", self.settings.ai_model):
            self.vault.say(_("Asking Claude: {action}…", action=_(action).lower()), sticky=True)

    # -------------------------------------------------------------- links
    def want_link_meta(self, clip):
        if not self.settings.fetch_link_titles:
            return
        url = linkmeta.normalise(clip.text or "")
        if url and self.store.link_meta(url) is None:
            self.runner.submit(f"link:{url}", linkmeta.fetch, url)

    def on_job_done(self, key: str, result, error: str):
        self.runner.pending.discard(key)
        kind, _sep, rest = key.partition(":")
        if kind == "link":
            title, icon = result if result else (None, None)
            self.store.set_link_meta(rest, title, icon)  # remember failures too, so we don't retry forever
            self.vault.forget_link(rest)
            if self.vault.isVisible():
                sel = self.vault.selected()
                self.vault.list.viewport().update()
                if sel is not None and sel.kind == LINK:
                    self.vault.preview.show_clip(sel, animate=False)
        elif kind == "grab":
            self._grab_finished(result, error)
        elif kind == "ai":
            if error:
                self.vault.say(error, error=True)
                if not self.vault.isVisible():
                    self.tray_message(error, warn=True)
                return
            res = self.store.add_text(result, "Claude")
            if res and self.vault.isVisible():
                self.vault.refresh(select_id=res[0])
                self.vault.say(_("Done. Enter pastes it."))
            elif res:
                self.tray_message(_("Claude's answer is ready at the top of ClipVault."))

    # ------------------------------------------------------------- phone
    def phone_running(self) -> bool:
        return self.phone is not None and self.phone.running

    def start_phone(self) -> str | None:
        self._update_phone_cache()
        texts = {"lang": "tr" if i18n.is_tr() else "en",
                 "placeholder": _("Type or paste here to send it to your PC"), "send": _("Send to PC"),
                 "paste": _("Paste from phone"), "photo": _("Send a photo or screenshot"),
                 "js": {"copied": _("Copied"), "longpress": _("Long-press the box and choose Paste"),
                        "sent": _("Sent to your PC"), "failed": _("Failed"), "copy": _("Copy"),
                        "photo_ok": _("Photo is on your PC's clipboard")}}
        self.phone = PhoneServer(lambda: list(self.phone_cache), self.bridge.received.emit, palette_for_web(),
                                 on_image=self.bridge.image.emit, texts=texts)
        try:
            self.phone.start()
        except OSError:
            try:
                self.phone.port = 0
                self.phone.start()
            except OSError as exc:
                self.phone = None
                return _("Couldn't start the phone link: {error}", error=exc)
        self.phone_timer.start(3000)
        return None

    def stop_phone(self):
        if self.phone is not None:
            self.phone.stop()
            self.phone = None
        self.phone_timer.stop()

    def _update_phone_cache(self):
        now = time.time()
        out = []
        for c in self.store.search(limit=30):
            if c.kind == IMAGE or c.secret:
                continue
            meta = _(KIND_LABELS.get(c.kind, c.kind)) + "  ·  " + ago(c.last_used, now)
            out.append({"text": (c.text or "")[:5000], "meta": meta})
        self.phone_cache = out[:20]

    def on_phone_image(self, data: bytes):
        img = QImage.fromData(data)
        if img.isNull():
            self.tray_message(_("The phone sent a picture ClipVault can't open."), warn=True)
            return
        if img.width() * img.height() > MAX_IMAGE_PIXELS:
            img = img.scaled(4096, 4096, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        png = self._png(img)
        res = self.store.add_image(png, img.width(), img.height(), "Phone")
        if res and res[1] and self.settings.read_image_text:
            self.ocr.add(res[0], png)
        self._ignore_until = time.monotonic() + 0.6
        self.clipboard.setImage(img)
        self.flash_tray()
        self.tray_message(_("Photo received from your phone. It's on the clipboard."), ms=2500)
        if self.vault.isVisible():
            self.vault.refresh()

    def on_phone_text(self, text: str):
        self.store.add_text(text, "Phone")
        self._ignore_until = time.monotonic() + 0.6
        self.clipboard.setText(text)
        self.flash_tray()
        self._update_phone_cache()
        self.tray_message(_("Received from your phone. It's on the clipboard."), ms=2500)
        if self.vault.isVisible():
            self.vault.refresh()

    # ----------------------------------------------------------- recording
    def on_clipboard(self):
        if self.paused or time.monotonic() < self._ignore_until:
            return
        try:
            mime = self.clipboard.mimeData()
            if mime is None:
                return
            if is_sensitive(list(mime.formats()), lambda f: bytes(mime.data(f).data())):
                return
            source = winapi.clipboard_owner_app() or winapi.process_name(winapi.foreground_window())
            if self.settings.is_ignored(source):
                return
            if mime.hasUrls():
                files = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
                if files and len(files) == len(mime.urls()):
                    if self.store.add_files(files, source):
                        self._recorded()
                    return
            if mime.hasImage():
                if self.settings.record_images:
                    img = self.clipboard.image()
                    if not img.isNull() and img.width() * img.height() <= MAX_IMAGE_PIXELS:
                        png = self._png(img)
                        res = self.store.add_image(png, img.width(), img.height(), source)
                        if res and res[1] and self.settings.read_image_text:
                            self.ocr.add(res[0], png)
                        self._recorded()
                        return
                if not mime.hasText():
                    return
            if mime.hasText():
                text = mime.text()
                if self.settings.clean_links and "\n" not in text.strip():
                    cleaned = clean_url(text.strip())
                    if cleaned != text.strip():
                        text = cleaned
                        self._ignore_until = time.monotonic() + 0.6
                        self.clipboard.setText(cleaned)
                        QTimer.singleShot(50, lambda: self.bubble(_("Tracking removed from link")))
                res = self.store.add_text(text, source)
                if res:
                    clip = self.store.get(res[0])
                    if clip is not None and clip.kind == LINK:
                        self.want_link_meta(clip)
                    self._recorded()
        except Exception:
            log_error(traceback.format_exc())

    def _recorded(self):
        self.flash_tray()
        if self.phone_running():
            self._update_phone_cache()
        if self.vault.isVisible() and not self.vault.preview.editing:
            self.vault.refresh(keep_row=self.vault.list.currentRow())

    def read_image(self, clip_id: int):
        clip = self.store.get(clip_id)
        if clip and clip.image:
            self.ocr.add(clip_id, clip.image)
            self.vault.refresh(keep_row=self.vault.list.currentRow())
            self.vault._kick()

    def _ocr_backlog(self):
        for cid in self.store.images_needing_ocr(30):
            clip = self.store.get(cid)
            if clip and clip.image:
                self.ocr.add(cid, clip.image)

    def on_ocr_done(self, clip_id: int, text: str):
        self.ocr.pending.discard(clip_id)
        self.store.set_image_text(clip_id, text)
        if self.vault.isVisible() and not self.vault.preview.editing:
            sel = self.vault.selected()
            self.vault.refresh(keep_row=self.vault.list.currentRow())
            if sel and sel.id == clip_id and text:
                self.vault.say(_("Found text in the image. Search finds it now."))

    def on_ocr_failed(self, clip_id: int, error: str):
        self.ocr.pending.discard(clip_id)
        self.store.set_image_text(clip_id, "")  # don't retry on every start; "Read text" retries by hand
        if not self._ocr_warned:
            self._ocr_warned = True
            self.tray_message(_("Couldn't read text in an image: {error}", error=error[:180]), warn=True, ms=8000)
        if self.vault.isVisible() and not self.vault.preview.editing:
            self.vault.refresh(keep_row=self.vault.list.currentRow())

    @staticmethod
    def _png(img: QImage) -> bytes:
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        buf.close()
        return bytes(data.data())

    def mime_for(self, clip) -> QMimeData:
        """What a clip looks like on the clipboard or when dragged into another app."""
        mime = QMimeData()
        if clip.kind == IMAGE and clip.image:
            mime.setImageData(QImage.fromData(clip.image))
        elif clip.kind == FILES:
            paths = [f for f in (clip.text or "").splitlines() if f]
            mime.setUrls([QUrl.fromLocalFile(f) for f in paths])
            mime.setText("\n".join(paths))
        elif clip.kind == SNIPPET:
            mime.setText(expand(clip.text or "")[0])
        else:
            mime.setText(clip.text or "")
        return mime

    def put_on_clipboard(self, clip):
        self._ignore_until = time.monotonic() + 0.6
        self.clipboard.setMimeData(self.mime_for(clip))
        if clip.id > 0:
            self.store.touch(clip.id)

    def put_text(self, text: str, remember: bool = True):
        self._ignore_until = time.monotonic() + 0.6
        self.clipboard.setText(text)
        if remember:
            self.store.add_text(text, "ClipVault")


# ------------------------------------------------------------ entry points
def already_running() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SINGLETON)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return True
    return False


def write_icon(ico: str) -> str:
    """Save the app icon as an .ico file (used for shortcuts and the .exe build)."""
    app = QApplication.instance() or QApplication(sys.argv)  # noqa: F841 (needed to paint the icon)
    os.makedirs(os.path.dirname(os.path.abspath(ico)), exist_ok=True)
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    icon_pixmap(256).save(buf, "PNG")
    buf.close()
    with open(ico, "wb") as f:
        f.write(winapi.png_to_ico(bytes(data.data())))
    return ico


def install() -> int:
    """Start-menu and desktop shortcuts + autostart. Run once by install.bat."""
    ico = write_icon(os.path.join(DATA, "ClipVault.ico"))
    target, args = winapi.launch_target()
    made = []
    for folder in (winapi.known_folder("programs"), winapi.known_folder("desktop")):
        lnk = os.path.join(folder, "ClipVault.lnk")
        if winapi.create_shortcut(lnk, target, args, ico, winapi.PROJECT_DIR, "Searchable clipboard history"):
            made.append(lnk)
    winapi.set_autostart(True)
    for m in made:
        print("  shortcut:", m)
    print("  starts with Windows: yes")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    if "--install" in argv:
        return install()
    if "--write-icon" in argv:
        write_icon(argv[argv.index("--write-icon") + 1])
        return 0

    def excepthook(kind, value, tb):
        log_error("".join(traceback.format_exception(kind, value, tb)))
    sys.excepthook = excepthook

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setFont(ui_font(9.5))

    if "--restarted" in argv:
        time.sleep(1.5)  # let the old instance close first
    showcase = "--screenshots" in argv
    if not showcase and already_running():
        return 0
    server = QLocalServer()
    if not showcase:
        QLocalServer.removeServer(SINGLETON)
        server.listen(SINGLETON)

    if not QSystemTrayIcon.isSystemTrayAvailable():
        winapi.message_box(APP_NAME, _("No system tray was found, so ClipVault can't run."))
        return 1

    vault = ClipVault(app)

    def on_second_instance():
        conn = server.nextPendingConnection()
        if conn:
            conn.readyRead.connect(lambda: (conn.readAll(), vault.show_vault(0)))
    server.newConnection.connect(on_second_instance)

    if "--background" not in argv and not showcase:
        QTimer.singleShot(250, lambda: vault.show_vault(0))
    return app.exec()


def run() -> int:
    """main() with a crash report instead of a silent exit."""
    try:
        return main()
    except Exception:
        err = traceback.format_exc()
        log_error(err)
        winapi.message_box(f"{APP_NAME} crashed",
                           f"{err.strip().splitlines()[-1]}\n\nFull details were saved to:\n{LOG_PATH}")
        return 1
