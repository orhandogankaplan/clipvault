from clipvault.privacy import ago, is_sensitive

QT = 'application/x-qt-windows-mime;value="{}"'


def test_plain_text_is_recorded():
    assert not is_sensitive(["text/plain", "text/html"], lambda f: None)


def test_password_manager_exclude_flag():
    fmts = ["text/plain", QT.format("ExcludeClipboardContentFromMonitorProcessing")]
    assert is_sensitive(fmts, lambda f: b"")


def test_clipboard_viewer_ignore():
    assert is_sensitive([QT.format("Clipboard Viewer Ignore")], lambda f: None)


def test_can_include_in_history_zero_means_skip():
    fmt = QT.format("CanIncludeInClipboardHistory")
    assert is_sensitive([fmt], lambda f: (0).to_bytes(4, "little"))
    assert not is_sensitive([fmt], lambda f: (1).to_bytes(4, "little"))


def test_ago():
    assert ago(100, 120) == "now"
    assert ago(0, 5 * 60) == "5m"
    assert ago(0, 3 * 3600) == "3h"
    assert ago(0, 2 * 86400) == "2d"
    assert ago(0, 21 * 86400) == "3w"
    assert ago(200, 100) == "now"
