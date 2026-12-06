"""Respect the clipboard formats apps use to say "don't record this".

Password managers (Bitwarden, 1Password, KeePassXC, ...) and Windows itself
mark secrets with special clipboard formats. Windows' own clipboard history
(Win+V) honours them, and so does ClipVault:

* ExcludeClipboardContentFromMonitorProcessing  -> never record
* Clipboard Viewer Ignore                       -> never record
* CanIncludeInClipboardHistory = 0 (DWORD)      -> never record
"""

from typing import Callable, Iterable, Optional

ALWAYS_SKIP = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")
HISTORY_FLAG = "CanIncludeInClipboardHistory"


def is_sensitive(formats: Iterable[str], read: Callable[[str], Optional[bytes]]) -> bool:
    """formats: clipboard format names (Qt wraps Windows ones as
    'application/x-qt-windows-mime;value="Name"'). read(fmt) returns raw bytes."""
    for fmt in formats:
        if any(name in fmt for name in ALWAYS_SKIP):
            return True
        if HISTORY_FLAG in fmt:
            data = read(fmt) or b""
            if len(data) >= 4 and int.from_bytes(data[:4], "little") == 0:
                return True
    return False


def ago(ts: float, now: float) -> str:
    """Short relative time for the list: 'now', '5m', '3h', '2d', '6w' (Turkish: 'şimdi', '5 dk' ...)."""
    from .i18n import is_tr
    tr = is_tr()
    s = max(0, int(now - ts))
    if s < 45:
        return "şimdi" if tr else "now"
    if s < 3600:
        n, unit = max(1, round(s / 60)), ("dk" if tr else "m")
    elif s < 86400:
        n, unit = round(s / 3600), ("sa" if tr else "h")
    elif s < 14 * 86400:
        n, unit = round(s / 86400), ("g" if tr else "d")
    else:
        n, unit = round(s / 604800), ("hf" if tr else "w")
    return f"{n} {unit}" if tr else f"{n}{unit}"


def day_group(ts: float, now: float) -> str:
    """Section heading for the list: Today, Yesterday, This week, This month, or 'March 2026'."""
    import time as _t
    from .i18n import MONTHS_TR, _, is_tr
    lt, ln = _t.localtime(ts), _t.localtime(now)
    midnight = _t.mktime(ln[:3] + (0, 0, 0, 0, 0, -1))
    if ts >= midnight:
        return _("Today")
    if ts >= midnight - 86400:
        return _("Yesterday")
    if ts >= midnight - 6 * 86400:
        return _("This week")
    if (lt.tm_year, lt.tm_mon) == (ln.tm_year, ln.tm_mon):
        return _("This month")
    if is_tr():
        return f"{MONTHS_TR[lt.tm_mon - 1]} {lt.tm_year}"
    return _t.strftime("%B %Y", lt)
