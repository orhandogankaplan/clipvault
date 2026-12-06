"""Settings, snippets, statistics, phone link and QR windows."""

from __future__ import annotations

import io
import time

import threading

from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFormLayout, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QPushButton, QScrollArea, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from .i18n import _
from . import ai, ocr, themes, winapi
from .phone import lan_ips as phone_lan_ips
from .i18n import LANGUAGES
from .settings import BACKDROPS, GRAB_HOTKEYS, HOTKEYS, PLAIN_HOTKEYS
from .snippets import PLACEHOLDERS
from . import APP_NAME as APP_NAME_DEFAULT
from .ui import DATA, build_dialog_style, build_style, theme_swatch, ui_font
from .widgets import StatsView


class Dialog(QDialog):
    def __init__(self, app, title: str):
        super().__init__(None, Qt.WindowStaysOnTopHint)
        self.app = app
        self.setWindowTitle(f"{APP_NAME_DEFAULT}: {_(title)}")
        self.setWindowIcon(app.icon)
        self.restyle()

    def restyle(self):
        self.setStyleSheet(build_style() + build_dialog_style())

    @staticmethod
    def heading(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("dialogTitle")
        return lbl

    @staticmethod
    def section(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("section")
        return lbl

    @staticmethod
    def muted(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("muted")
        lbl.setWordWrap(True)
        return lbl


# ---------------------------------------------------------------- settings
class SettingsDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Settings")
        s = app.settings
        self.original_theme = s.theme
        self.resize(640, 720)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(26, 22, 26, 10)
        lay.setSpacing(12)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        lay.addWidget(self.heading(_("Settings")))

        # appearance
        lay.addWidget(self.section(_("Appearance")))
        grid = QGridLayout()
        grid.setSpacing(10)
        self.theme_group = QButtonGroup(self)
        self.theme_buttons: dict[str, QToolButton] = {}
        for i, name in enumerate(themes.NAMES):
            b = QToolButton()
            b.setObjectName("themeCard")
            b.setCheckable(True)
            b.setText(_("Match Windows") if name == themes.AUTO else name)
            b.setIcon(QIcon(theme_swatch(name)))
            b.setIconSize(QSize(120, 70))
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, n=name: self.preview_theme(n))
            self.theme_group.addButton(b)
            self.theme_buttons[name] = b
            grid.addWidget(b, i // 4, i % 4)
        self.theme_buttons.get(s.theme, self.theme_buttons[themes.AUTO]).setChecked(True)
        lay.addLayout(grid)
        self.animations = QCheckBox(_("Animations"))
        self.animations.setChecked(s.animations)
        brow = QHBoxLayout()
        brow.addWidget(QLabel(_("Background")))
        self.backdrop = QComboBox()
        names = {"None": _("Solid"), "Mica": _("Mica (Windows 11)"), "Acrylic": _("Frosted glass")}
        for key in BACKDROPS:
            self.backdrop.addItem(names[key], key)
        self.backdrop.setCurrentIndex(max(0, self.backdrop.findData(s.backdrop)))
        self.backdrop.setEnabled(winapi.IS_WINDOWS)
        brow.addWidget(self.backdrop)
        brow.addStretch(1)
        lay.addLayout(brow)
        self.compact = QCheckBox(_("Compact window: list only, no preview (Ctrl+M)"))
        self.compact.setChecked(s.compact)
        for cb in (self.animations, self.compact):
            lay.addWidget(cb)

        # behaviour
        lay.addWidget(self.section(_("Behaviour")))
        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        self.hotkey = QComboBox()
        self.hotkey.addItems(HOTKEYS)
        if s.hotkey not in HOTKEYS:
            self.hotkey.addItem(s.hotkey)
        self.hotkey.setCurrentText(s.hotkey)
        form.addRow(_("Open ClipVault with"), self.hotkey)
        self.plain = QComboBox()
        for key in PLAIN_HOTKEYS:
            self.plain.addItem(_("Off") if key == "Off" else key, key)
        idx = self.plain.findData(s.plain_hotkey)
        self.plain.setCurrentIndex(max(0, idx))
        form.addRow(_("Paste as plain text with"), self.plain)
        self.grab = QComboBox()
        for key in GRAB_HOTKEYS:
            self.grab.addItem(_("Off") if key == "Off" else key, key)
        self.grab.setCurrentIndex(max(0, self.grab.findData(s.grab_hotkey)))
        form.addRow(_("Grab text from the screen with"), self.grab)
        self.language = QComboBox()
        for name in LANGUAGES:
            self.language.addItem(_("Match Windows") if name == "Auto" else name, name)
        self.language.setCurrentIndex(max(0, self.language.findData(s.language)))
        form.addRow(_("Language"), self.language)
        self.days = QSpinBox()
        self.days.setRange(1, 3650)
        self.days.setSuffix(" " + _("days"))
        self.days.setValue(s.keep_days)
        form.addRow(_("Keep unused clips for"), self.days)
        self.items = QSpinBox()
        self.items.setRange(50, 100_000)
        self.items.setSingleStep(500)
        self.items.setSuffix(" " + _("clips"))
        self.items.setValue(s.max_items)
        form.addRow(_("Keep at most"), self.items)
        lay.addLayout(form)
        self.images = QCheckBox(_("Save copied images"))
        self.images.setChecked(s.record_images)
        self.read_text = QCheckBox(_("Read the text inside copied images, so search finds screenshots"))
        self.read_text.setChecked(s.read_image_text)
        self.read_text.setEnabled(ocr.available())
        self.links = QCheckBox(_("Show page titles and icons for copied links (fetches the page)"))
        self.links.setChecked(s.fetch_link_titles)
        self.expand = QCheckBox(_("Expand snippets as I type in any app, for example ;mail"))
        self.expand.setChecked(s.expand_snippets)
        self.expand.setEnabled(winapi.IS_WINDOWS)
        self.near_caret = QCheckBox(_("Open next to the text cursor when possible"))
        self.near_caret.setChecked(s.open_near_caret)
        lay.addWidget(self.near_caret)
        self.keep = QCheckBox(_("Keep the window open when I click elsewhere"))
        self.keep.setChecked(s.keep_open)
        self.autostart = QCheckBox(_("Start ClipVault when Windows starts"))
        self.autostart.setChecked(winapi.autostart_enabled())
        self.autostart.setEnabled(winapi.IS_WINDOWS)
        self.clean = QCheckBox(_("Remove tracking (utm_, fbclid …) from links I copy"))
        self.clean.setChecked(s.clean_links)
        for cb in (self.images, self.read_text, self.links, self.clean, self.expand, self.keep, self.autostart):
            lay.addWidget(cb)

        # AI
        lay.addWidget(self.section(_("AI actions")))
        lay.addWidget(self.muted(_("Translate, fix, shorten or explain any clip with Claude. Paste your API key from "
                                 "console.anthropic.com. It is stored only on this PC, and clips are sent to the "
                                 "API only when you choose an AI action.")))
        ai_form = QFormLayout()
        ai_form.setHorizontalSpacing(18)
        self.ai_key = QLineEdit(s.ai_key)
        self.ai_key.setObjectName("field")
        self.ai_key.setEchoMode(QLineEdit.Password)
        self.ai_key.setPlaceholderText(_("sk-ant-…"))
        ai_form.addRow(_("API key"), self.ai_key)
        self.ai_model = QLineEdit(s.ai_model or ai.DEFAULT_MODEL)
        self.ai_model.setObjectName("field")
        ai_form.addRow(_("Model"), self.ai_model)
        lay.addLayout(ai_form)

        # privacy
        lay.addWidget(self.section(_("Privacy")))
        self.mask = QCheckBox(_("Hide passwords, card numbers, IBANs and API keys in the list"))
        self.mask.setChecked(s.mask_secrets)
        lay.addWidget(self.mask)
        srow = QHBoxLayout()
        srow.addWidget(QLabel(_("Delete them automatically after")))
        self.secret_minutes = QSpinBox()
        self.secret_minutes.setRange(0, 10_080)
        self.secret_minutes.setSpecialValueText(_("never"))
        self.secret_minutes.setSuffix(" " + _("min"))
        self.secret_minutes.setValue(s.secret_minutes)
        srow.addWidget(self.secret_minutes)
        srow.addStretch(1)
        lay.addLayout(srow)
        lay.addWidget(QLabel(_("Never record from these apps, one per line")))
        self.ignored = QPlainTextEdit("\n".join(s.ignored_apps))
        self.ignored.setObjectName("field")
        self.ignored.setFixedHeight(80)
        self.ignored.setFont(ui_font(9.5, mono=True))
        lay.addWidget(self.ignored)
        lay.addWidget(self.muted(_("Passwords copied from password managers are always skipped. "
                                 "Pinned clips are kept forever.")))
        lay.addStretch(1)

        row = QHBoxLayout()
        row.setContentsMargins(26, 10, 26, 18)
        folder = QPushButton(_("Open data folder"))
        folder.setObjectName("ghost")
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(DATA)))
        cancel = QPushButton(_("Cancel"))
        cancel.clicked.connect(self.reject)
        save = QPushButton(_("Save"))
        save.setObjectName("primary")
        save.setDefault(True)
        save.clicked.connect(self.accept)
        row.addWidget(folder)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(save)
        outer.addLayout(row)

    def preview_theme(self, name: str):
        self.app.set_theme(name, save=False)
        self.restyle()

    def reject(self):
        self.app.set_theme(self.original_theme, save=False)
        super().reject()

    def apply(self):
        s = self.app.settings
        for name, b in self.theme_buttons.items():
            if b.isChecked():
                s.theme = name
        s.animations = self.animations.isChecked()
        s.backdrop = self.backdrop.currentData()
        s.grab_hotkey = self.grab.currentData()
        s.open_near_caret = self.near_caret.isChecked()
        s.compact = self.compact.isChecked()
        s.hotkey = self.hotkey.currentText()
        s.plain_hotkey = self.plain.currentData()
        s.language = self.language.currentData()
        s.clean_links = self.clean.isChecked()
        s.mask_secrets = self.mask.isChecked()
        s.secret_minutes = self.secret_minutes.value()
        s.keep_days = self.days.value()
        s.max_items = self.items.value()
        s.record_images = self.images.isChecked()
        s.read_image_text = self.read_text.isChecked()
        s.fetch_link_titles = self.links.isChecked()
        s.expand_snippets = self.expand.isChecked()
        s.ai_key = self.ai_key.text().strip()
        s.ai_model = self.ai_model.text().strip() or ai.DEFAULT_MODEL
        s.ignored_apps = [l.strip() for l in self.ignored.toPlainText().splitlines() if l.strip()]
        self.app.vault.pin_window.setChecked(self.keep.isChecked())
        if winapi.IS_WINDOWS and self.autostart.isChecked() != winapi.autostart_enabled():
            winapi.set_autostart(self.autostart.isChecked())


# ---------------------------------------------------------------- snippets
class SnippetsDialog(Dialog):
    def __init__(self, app, select_id: int | None = None):
        super().__init__(app, "Snippets")
        self.store = app.store
        self.resize(760, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(12)
        lay.addWidget(self.heading(_("Snippets")))
        lay.addWidget(self.muted(_("Save text you type often and give it a shortcut. Type the shortcut in any app "
                                 "and it turns into the full text, or find it in ClipVault under Snippets.")))

        body = QHBoxLayout()
        body.setSpacing(16)
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setObjectName("side")
        self.list.setFixedWidth(230)
        self.list.currentRowChanged.connect(self.load_current)
        left.addWidget(self.list, 1)
        new = QPushButton(_("New snippet"))
        new.clicked.connect(self.new)
        left.addWidget(new)
        body.addLayout(left)

        right = QVBoxLayout()
        right.setSpacing(8)
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        self.trigger = QLineEdit()
        self.trigger.setObjectName("field")
        self.trigger.setPlaceholderText(_(";mail"))
        self.name = QLineEdit()
        self.name.setObjectName("field")
        self.name.setPlaceholderText(_("My email address"))
        form.addRow(_("Shortcut"), self.trigger)
        form.addRow(_("Name"), self.name)
        right.addLayout(form)
        self.body = QPlainTextEdit()
        self.body.setObjectName("field")
        self.body.setPlaceholderText(_("The text to insert"))
        right.addWidget(self.body, 1)
        tokens = QHBoxLayout()
        tokens.setSpacing(6)
        tokens.addWidget(self.muted(_("Insert:")))
        for token, desc in PLACEHOLDERS.items():
            b = QPushButton(token)
            b.setObjectName("token")
            b.setToolTip(_("Replaced with {what}", what=_(desc)))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=token: (self.body.insertPlainText(t), self.body.setFocus()))
            tokens.addWidget(b)
        tokens.addStretch(1)
        right.addLayout(tokens)
        self.error = QLabel()
        self.error.setObjectName("muted")
        right.addWidget(self.error)
        buttons = QHBoxLayout()
        self.delete_btn = QPushButton(_("Delete"))
        self.delete_btn.setObjectName("danger")
        self.delete_btn.clicked.connect(self.delete)
        save = QPushButton(_("Save snippet"))
        save.setObjectName("primary")
        save.clicked.connect(self.save)
        done = QPushButton(_("Done"))
        done.clicked.connect(self.accept)
        buttons.addWidget(self.delete_btn)
        buttons.addStretch(1)
        buttons.addWidget(done)
        buttons.addWidget(save)
        right.addLayout(buttons)
        body.addLayout(right, 1)
        lay.addLayout(body, 1)

        self.current_id: int | None = None
        self.reload(select_id)
        if not self.list.count():
            self.new()
            self.trigger.setText(_(";hi"))
            self.name.setText(_("Example"))
            self.body.setPlainText(_("Hi! Today is {weekday}, {date}."))

    def reload(self, select_id: int | None = None):
        self.items = self.store.snippets()
        self.list.blockSignals(True)
        self.list.clear()
        row = 0
        for i, s in enumerate(self.items):
            it = QListWidgetItem(f"{s.trigger}    {s.name}" if s.name else s.trigger)
            self.list.addItem(it)
            if s.id == select_id:
                row = i
        self.list.blockSignals(False)
        if self.items:
            self.list.setCurrentRow(row)
            self.load_current(row)

    def load_current(self, row: int):
        if 0 <= row < len(self.items):
            s = self.items[row]
            self.current_id = s.id
            self.trigger.setText(s.trigger)
            self.name.setText(s.name)
            self.body.setPlainText(s.body)
            self.delete_btn.setEnabled(True)
            self.error.setText(_("Used {n}×", n=s.use_count))

    def new(self):
        self.current_id = None
        self.list.clearSelection()
        self.trigger.setText(_(";"))
        self.name.clear()
        self.body.clear()
        self.delete_btn.setEnabled(False)
        self.error.setText("")
        self.trigger.setFocus()
        self.trigger.setCursorPosition(1)

    def save(self):
        try:
            if self.current_id is None:
                self.current_id = self.store.add_snippet(self.trigger.text(), self.name.text(),
                                                         self.body.toPlainText())
            else:
                self.store.update_snippet(self.current_id, self.trigger.text(), self.name.text(),
                                          self.body.toPlainText())
        except ValueError as exc:
            self.error.setText(_("Can't save: {error}.", error=exc))
            return
        self.reload(self.current_id)
        self.error.setText(_("Saved."))
        self.app.snippets_changed()

    def delete(self):
        if self.current_id is not None:
            self.store.delete_snippet(self.current_id)
            self.current_id = None
            self.reload()
            if not self.items:
                self.new()
            self.app.snippets_changed()


# ------------------------------------------------------------------ stats
class StatsDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Statistics")
        self.resize(720, 640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 18)
        lay.setSpacing(16)
        lay.addWidget(self.heading(_("Your clipboard")))
        stats = app.store.stats(14)
        lay.addWidget(StatsView(stats), 1)
        if stats["top"]:
            lay.addWidget(self.section(_("Most used")))
            for clip in stats["top"]:
                text = (clip.text or "").replace("\n", " ")
                row = QLabel(f"<span style='color:gray'>{clip.use_count}×</span>&nbsp;&nbsp;"
                             f"{text[:90].replace('<', '&lt;')}")
                lay.addWidget(row)
        close = QPushButton(_("Close"))
        close.clicked.connect(self.accept)
        r = QHBoxLayout()
        r.addStretch(1)
        r.addWidget(close)
        lay.addLayout(r)


# ------------------------------------------------------------- QR helpers
def qr_pixmap(text: str, size: int = 280) -> QPixmap | None:
    """A crisp QR code: whole-pixel modules, a full 4-module white margin, sharp on HiDPI screens."""
    try:
        import segno
    except ImportError:
        return None
    try:
        qr = segno.make(text, error="m")
        modules = qr.symbol_size(border=4)[0]
        screen = QGuiApplication.primaryScreen()
        dpr = screen.devicePixelRatio() if screen else 1.0
        scale = max(3, int(size * dpr) // modules)
        buf = io.BytesIO()
        qr.save(buf, kind="png", scale=scale, border=4, dark="#000000", light="#ffffff")
    except Exception:
        return None
    pm = QPixmap()
    pm.loadFromData(buf.getvalue())
    pm.setDevicePixelRatio(dpr)
    return pm


def qr_label() -> QLabel:
    lbl = QLabel()
    lbl.setAlignment(Qt.AlignCenter)
    lbl.setStyleSheet("background: #ffffff; border-radius: 10px; padding: 8px; color: #1c2163;")
    return lbl


class QrDialog(Dialog):
    """Show any clip as a QR code, so a phone camera can grab it."""

    def __init__(self, app, text: str):
        super().__init__(app, "QR code")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 18)
        lay.setSpacing(12)
        lay.addWidget(self.heading(_("Scan with your phone")))
        img = qr_label()
        pm = qr_pixmap(text)
        if pm is None:
            img.setText(_("This text is too long for a QR code.") if len(text) > 1500 else
                        "QR codes need the 'segno' package. Run install.bat again.")
        else:
            img.setPixmap(pm)
        lay.addWidget(img, 0, Qt.AlignHCenter)
        lay.addWidget(self.muted(text[:200] + ("…" if len(text) > 200 else "")))
        close = QPushButton(_("Close"))
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignRight)


class PhoneDialog(Dialog):
    checked = Signal(object)

    def __init__(self, app):
        super().__init__(app, "Phone link")
        self.resize(600, 680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 18)
        lay.setSpacing(10)
        lay.addWidget(self.heading(_("Phone link")))
        lay.addWidget(self.muted(_("Copy between your phone and this PC over your Wi-Fi. No account and no cloud: "
                                 "the phone talks straight to this PC. Both must be on the same Wi-Fi.")))
        self.toggle = QPushButton()
        self.toggle.clicked.connect(self.flip)
        lay.addWidget(self.toggle, 0, Qt.AlignLeft)
        self.qr = qr_label()
        self.qr.setMinimumSize(300, 300)
        lay.addWidget(self.qr, 0, Qt.AlignHCenter)
        row = QHBoxLayout()
        row.addWidget(QLabel(_("Address")))
        self.address = QComboBox()
        self.address.currentTextChanged.connect(self.pick_address)
        row.addWidget(self.address, 1)
        lay.addLayout(row)
        self.url = QLineEdit()
        self.url.setObjectName("field")
        self.url.setReadOnly(True)
        lay.addWidget(self.url)
        lay.addWidget(self.section(_("Connection check")))
        self.report = QLabel(_("Turn the phone link on to check the connection."))
        self.report.setWordWrap(True)
        self.report.setTextFormat(Qt.RichText)
        lay.addWidget(self.report)
        fix_row = QHBoxLayout()
        self.fw = QPushButton(_("Fix connection"))
        self.fw.setToolTip(_("Lets phones reach ClipVault on private networks, removes Windows Firewall blocks on "
                           "Python, and sets your current network to Private. Windows asks you to confirm."))
        self.fw.clicked.connect(self.allow_firewall)
        self.fw.setEnabled(winapi.IS_WINDOWS)
        recheck = QPushButton(_("Check again"))
        recheck.clicked.connect(self.run_check)
        fix_row.addWidget(self.fw)
        fix_row.addWidget(recheck)
        fix_row.addStretch(1)
        lay.addLayout(fix_row)
        lay.addWidget(self.muted(_("Still nothing? Make sure the phone uses the same Wi-Fi, not mobile data or a guest "
                                 "network, and try the next address in the list.")))
        self.checked.connect(self.show_report)
        self.note = self.muted("")
        lay.addWidget(self.note)
        lay.addStretch(1)
        close = QPushButton(_("Close"))
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignRight)
        self.refresh()

    def flip(self):
        if self.app.phone_running():
            self.app.stop_phone()
        else:
            err = self.app.start_phone()
            if err:
                self.note.setText(err)
        self.refresh()

    def pick_address(self, ip: str):
        if ip and self.app.phone_running():
            self.app.phone.public_host = ip
            self.show_code()
            self.run_check()

    def allow_firewall(self):
        port = self.app.phone.port if self.app.phone_running() else 8787
        if winapi.fix_phone_network(port, DATA):
            self.note.setText(_("Fixing… confirm the Windows prompt, then scan the code again."))
            QTimer.singleShot(6000, self.run_check)
        else:
            self.note.setText(_("Windows didn't run the fix. You can allow Python in Windows Security, Firewall."))

    def run_check(self):
        if not self.app.phone_running():
            return
        self.report.setText(_("Checking…"))
        url = self.app.phone.url

        def work():
            import urllib.request
            rep = winapi.phone_network_report()
            try:
                urllib.request.urlopen(url, timeout=4).read(64)
                rep["server"] = True
            except Exception:
                rep["server"] = False
            self.checked.emit(rep)
        threading.Thread(target=work, daemon=True).start()

    def show_report(self, rep: dict):
        ok = "<span style='color:#2e9e5b'>✓</span> "
        bad = "<span style='color:#d13438'>✗</span> "
        lines = []
        if rep.get("server"):
            lines.append(ok + _("ClipVault answers at this address from this PC."))
        else:
            lines.append(bad + _("ClipVault doesn't answer at this address. Pick another address above."))
        for name in rep.get("public", []):
            lines.append(bad + _("Your network “{name}” is set to Public, so Windows blocks phones. Fix connection "
                                 "sets it to Private.", name=name))
        if rep.get("blocked"):
            lines.append(bad + _("Windows Firewall has {n} rule(s) blocking Python. Fix connection removes them.",
                                 n=rep["blocked"]))
        if rep.get("server") and not rep.get("public") and not rep.get("blocked"):
            lines.append(ok + _("Nothing on this PC is blocking the phone. If it still fails, the router may keep "
                                "devices apart (guest network or client isolation)."))
        if rep.get("error"):
            lines.append(_("Couldn't read the firewall settings: {error}", error=rep["error"]))
        self.report.setText("<br>".join(lines))

    def show_code(self):
        url = self.app.phone.url
        self.url.setText(url)
        pm = qr_pixmap(url)
        if pm is None:
            self.qr.setText(_("Open this address on your phone:"))
        else:
            self.qr.setPixmap(pm)

    def refresh(self):
        on = self.app.phone_running()
        self.toggle.setText(_("Turn off") if on else _("Turn on"))
        self.toggle.setObjectName("" if on else "primary")
        self.restyle()
        self.url.setVisible(on)
        self.address.setEnabled(on)
        if on:
            ips = phone_lan_ips()
            self.address.blockSignals(True)
            self.address.clear()
            self.address.addItems(ips)
            current = self.app.phone.public_host or ips[0]
            self.address.setCurrentText(current)
            self.address.blockSignals(False)
            self.app.phone.public_host = current
            self.show_code()
            self.run_check()
        else:
            self.qr.clear()
            self.qr.setText(_("Phone link is off."))


def fmt_time(ts: float) -> str:
    return time.strftime("%H:%M", time.localtime(ts))


