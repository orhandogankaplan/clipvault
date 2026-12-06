"""Showcase mode: fill a throwaway vault with sample clips and photograph the window for the README.

Run with `--screenshots` (see screenshots.bat). It never opens the user's own vault: the data
folder is a temporary one, chosen in winapi.data_dir().
"""

from __future__ import annotations

import os
import shutil
import time

SAMPLE_TEXT = [
    # (minutes ago, text, source app, tag, pinned)
    (2, 'def search(query: str, limit: int = 200) -> list[Clip]:\n    """Newest first, pinned on top."""\n'
        '    words = [w for w in query.split() if w]\n    return store.search(" ".join(words), limit=limit)',
     "Code.exe", None, False),
    (6, "https://github.com/orhandogankaplan/clipvault", "chrome.exe", None, True),
    (14, "Meeting moved to Thursday 14:00, room B2. Bring the Q4 numbers.", "OUTLOOK.EXE", "Work", False),
    (25, "#4F46E5", "Figma.exe", None, False),
    (48, "https://www.figma.com/design/landing-page-v3", "chrome.exe", "Work", False),
    (75, "hello@example.com", "OUTLOOK.EXE", None, False),
    (130, r"C:\Users\demo\Documents\Invoice-2026-12.pdf", "explorer.exe", None, False),
    (200, "Kedi!2024xQ", "chrome.exe", None, False),
    (60 * 26, "Cumartesi kahvaltı 10:00'da, Moda sahilinde buluşuyoruz.", "WhatsApp.exe", None, False),
    (60 * 30, "git log --oneline --graph --decorate --all", "WindowsTerminal.exe", None, False),
    (60 * 50, "rgb(255, 99, 71)", "Code.exe", None, False),
    (60 * 72, "Ship it when the tests are green, not when the calendar says so.", "Notion.exe", None, True),
]

SNIPPETS = [
    (";mail", "My email", "hello@example.com"),
    (";sig", "Signature", "Best,\nOrhan Doğan Kaplan"),
    (";date", "Today's date", "{date}"),
    (";meet", "Meeting reply", "Thanks! {weekday} works for me. I'll send an invite.{cursor}"),
]

LINK_TITLES = {
    "https://github.com/orhandogankaplan/clipvault": "clipvault: a searchable clipboard history for Windows",
    "https://www.figma.com/design/landing-page-v3": "Landing page v3 – Figma",
}


def reset(folder: str) -> None:
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder, exist_ok=True)


def seed_text(store, now: float | None = None) -> None:
    now = now or time.time()
    for minutes, text, app, tag, pinned in reversed(SAMPLE_TEXT):
        res = store.add_text(text, app, now=now - minutes * 60)
        if res and tag:
            store.set_tag(res[0], tag)
        if res and pinned:
            store.set_pinned(res[0], True)
    for url, title in LINK_TITLES.items():
        store.set_link_meta(url, title, None)
    for trigger, name, body in SNIPPETS:
        try:
            store.add_snippet(trigger, name, body)
        except ValueError:
            pass


# ------------------------------------------------------------- Qt parts
def make_images():
    """Three sample pictures: an error dialog (with text to find), a photo-like scene, a chart."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPen, QPolygonF, QRadialGradient

    out = []
    # 1. an error dialog screenshot
    img = QImage(960, 540, QImage.Format_ARGB32)
    img.fill(QColor("#1f1f1f"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#2b2b2b"))
    p.setPen(QPen(QColor("#3c3c3c"), 2))
    p.drawRoundedRect(QRectF(180, 120, 600, 300), 10, 10)
    p.setBrush(QColor("#c42b1c"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(250, 210), 28, 28)
    f = QFont("Segoe UI", 22, QFont.Bold)
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(QRectF(300, 180, 460, 40), "Error 0x80070005")
    p.setFont(QFont("Segoe UI", 15))
    p.setPen(QColor("#cfcfcf"))
    p.drawText(QRectF(300, 230, 460, 120), int(Qt.TextWordWrap.value if hasattr(Qt.TextWordWrap, "value")
                                                else Qt.TextWordWrap),
               "Access is denied. The installer could not write to C:\\Program Files\\App.")
    p.setBrush(QColor("#0067c0"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(640, 360, 110, 38), 5, 5)
    p.setPen(QColor("#ffffff"))
    p.setFont(QFont("Segoe UI", 12))
    p.drawText(QRectF(640, 360, 110, 38), int(Qt.AlignCenter.value), "OK")
    p.end()
    out.append((img, "Error 0x80070005\nAccess is denied. The installer could not write to C:\\Program Files\\App.",
                "SnippingTool.exe", 9))

    # 2. a sunset "photo"
    img = QImage(1200, 800, QImage.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    sky = QLinearGradient(0, 0, 0, 800)
    sky.setColorAt(0, QColor("#1d2b64"))
    sky.setColorAt(0.55, QColor("#f8a35b"))
    sky.setColorAt(1, QColor("#f7d488"))
    p.fillRect(img.rect(), sky)
    sun = QRadialGradient(QPointF(780, 470), 140)
    sun.setColorAt(0, QColor(255, 236, 179, 255))
    sun.setColorAt(1, QColor(255, 180, 90, 0))
    p.setBrush(sun)
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(780, 470), 140, 140)
    for i, c in enumerate(("#3a2f5b", "#2b2346", "#1c1733")):
        p.setBrush(QColor(c))
        y = 560 + i * 60
        p.drawPolygon(QPolygonF([QPointF(0, 800), QPointF(0, y), QPointF(300, y - 70 + i * 20),
                                 QPointF(620, y + 10), QPointF(900, y - 50), QPointF(1200, y + 20),
                                 QPointF(1200, 800)]))
    p.end()
    out.append((img, "", "Phone", 40))

    # 3. a bar chart
    img = QImage(1000, 620, QImage.Format_ARGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QColor("#1b1b1b"))
    p.setFont(QFont("Segoe UI", 20, QFont.DemiBold))
    p.drawText(QRectF(60, 40, 800, 40), "Weekly active users")
    vals = [42, 55, 49, 63, 71, 68, 84]
    for i, v in enumerate(vals):
        p.setBrush(QColor("#0078d4"))
        p.setPen(Qt.NoPen)
        h = v * 5
        p.drawRoundedRect(QRectF(80 + i * 125, 540 - h, 80, h), 6, 6)
        p.setPen(QColor("#616161"))
        p.setFont(QFont("Segoe UI", 12))
        p.drawText(QRectF(80 + i * 125, 550, 80, 30), int(Qt.AlignCenter.value), f"W{i + 1}")
    p.end()
    out.append((img, "Weekly active users\nW1 W2 W3 W4 W5 W6 W7", "EXCEL.EXE", 60 * 5))
    return out


class Director:
    """Puts the vault into a series of states and saves a picture of each."""

    def __init__(self, app, out_dir: str):
        self.app = app
        self.out = out_dir
        os.makedirs(out_dir, exist_ok=True)
        self.steps = []

    def seed(self):
        st = self.app.store
        seed_text(st)
        now = time.time()
        for img, text, source, minutes in make_images():
            png = self.app._png(img)
            res = st.add_image(png, img.width(), img.height(), source, now=now - minutes * 60)
            if res:
                st.set_image_text(res[0], text)

    def start(self):
        from PySide6.QtCore import QTimer
        from . import themes
        a, v = self.app, self.app.vault

        def select(pred):
            for row in range(v.list.count()):
                c = v.clip_for(v.list.item(row).data(v.ROLE))
                if c is not None and pred(c):
                    v.list.setCurrentRow(row)
                    return

        def state_main():
            a.set_theme("Windows Dark", save=False)
            v.open(target_hwnd=0)
            v.search.setText("")
            v.set_filter("all")
            select(lambda c: c.kind == "code")

        def state_search():
            v.search.setText("access denied")
            select(lambda c: c.kind == "image")

        def state_gallery():
            v.search.setText("")
            v.set_filter("image")
            select(lambda c: c.kind == "image")

        def state_snippets():
            v.set_filter("snippet")

        def state_link():
            v.set_filter("all")
            select(lambda c: c.kind == "link" and "github" in (c.text or ""))

        def state_secret():
            select(lambda c: bool(c.secret))

        def state_shortcuts():
            v.set_filter("all")
            v.show_cheatsheet()

        def state_light():
            if v.overlay is not None:
                v.overlay.close_overlay()
            a.set_theme("Windows Light", save=False)
            select(lambda c: c.kind == "color")

        def state_riso():
            a.set_theme("Riso Night", save=False)
            select(lambda c: c.kind == "text" and "Meeting" in (c.text or ""))

        def state_turkish():
            a.set_theme("Windows Dark", save=False)
            a.switch_language("tr")
            nv = a.vault
            nv.open(target_hwnd=0)
            for row in range(nv.list.count()):
                c = nv.clip_for(nv.list.item(row).data(nv.ROLE))
                if c is not None and c.kind == "code":
                    nv.list.setCurrentRow(row)
                    break

        self.steps = [("01-vault-dark", state_main), ("02-search-inside-screenshots", state_search),
                      ("03-image-gallery", state_gallery), ("04-snippets", state_snippets),
                      ("05-link-preview", state_link), ("06-private-clips-hidden", state_secret),
                      ("07-keyboard-shortcuts", state_shortcuts), ("08-light-theme", state_light),
                      ("09-riso-theme", state_riso), ("10-turkish", state_turkish)]
        self._i = 0
        QTimer.singleShot(800, self._next)

    def _next(self):
        from PySide6.QtCore import QTimer
        if self._i >= len(self.steps):
            self.app.quit()
            return
        name, fn = self.steps[self._i]
        try:
            fn()
        except Exception as exc:  # keep going; one bad state shouldn't stop the rest
            from .ui import log_error
            log_error(f"showcase step {name} failed: {exc}\n")
        QTimer.singleShot(900, lambda: self._shoot(name))

    def _shoot(self, name: str):
        from PySide6.QtCore import QTimer
        self.app.vault.grab().save(os.path.join(self.out, f"{name}.png"), "PNG")
        self._i += 1
        QTimer.singleShot(150, self._next)
