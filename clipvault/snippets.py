"""Snippets: saved text you insert by typing a short trigger such as ;mail."""

from __future__ import annotations

import re
import time
from typing import Iterable, Optional

PLACEHOLDERS = {
    "{date}": "today's date",
    "{time}": "the current time",
    "{weekday}": "the day of the week",
    "{clipboard}": "what is on the clipboard now",
    "{cursor}": "where the cursor ends up",
}
_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def expand(body: str, now: Optional[float] = None, clipboard: str = "") -> tuple[str, int]:
    """Fill the placeholders. Returns (text, characters after the cursor),
    so the caller can press Left that many times to put the cursor in place."""
    t = time.localtime(now if now is not None else time.time())
    out = (body.replace("{date}", time.strftime("%d.%m.%Y", t))
               .replace("{time}", time.strftime("%H:%M", t))
               .replace("{weekday}", _WEEKDAYS[t.tm_wday])
               .replace("{clipboard}", clipboard))
    idx = out.find("{cursor}")
    if idx < 0:
        return out, 0
    out = out[:idx] + out[idx + len("{cursor}"):].replace("{cursor}", "")
    return out, len(out) - idx


class TriggerBuffer:
    """Remembers what was just typed and spots a trigger at the end of it.

    A trigger only fires at the start of a word, so ';mail' fires after
    'write to ;mail' but 'x;mail' does not.
    """
    MAX = 48

    def __init__(self, triggers: Iterable[str] = ()):
        self.buf = ""
        self.triggers: list[str] = []
        self.set_triggers(triggers)

    def set_triggers(self, triggers: Iterable[str]) -> None:
        self.triggers = sorted({t for t in triggers if t}, key=len, reverse=True)

    def reset(self) -> None:
        self.buf = ""

    def backspace(self) -> None:
        self.buf = self.buf[:-1]

    def feed(self, text: str) -> Optional[str]:
        for ch in text:
            if ch in "\r\n\t":
                self.buf = ""
                continue
            self.buf = (self.buf + ch)[-self.MAX:]
        for trig in self.triggers:
            if self.buf.endswith(trig):
                before = self.buf[:-len(trig)]
                if not before or not re.match(r"\w", before[-1]):
                    self.buf = ""
                    return trig
        return None
