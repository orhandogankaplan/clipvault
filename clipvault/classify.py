"""Decide what kind of thing a copied piece of text is.

The kind drives the icon in the list and a few filters ("only links").
Everything here is pure Python so it can be unit tested anywhere.
"""

import re

TEXT = "text"
LINK = "link"
EMAIL = "email"
COLOR = "color"
CODE = "code"
PATH = "path"
IMAGE = "image"
FILES = "files"

_URL = re.compile(r"^(https?://|www\.)\S+$", re.IGNORECASE)
_EMAIL = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_RGB = re.compile(r"^rgba?\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*(,\s*[\d.]+\s*)?\)$", re.IGNORECASE)
_WINPATH = re.compile(r'^"?[a-zA-Z]:\\[^\n<>|?*]*"?$')
_UNCPATH = re.compile(r"^\\\\[^\n<>|?*]+$")
_CODE_HINTS = re.compile(
    r"(^\s*(def|class|import|from|function|const|let|var|public|private|#include|using|SELECT|INSERT|UPDATE)\b)"
    r"|[{};]\s*$|=>|::|\)\s*\{|</\w+>",
    re.IGNORECASE | re.MULTILINE,
)


def classify_text(text: str) -> str:
    s = text.strip()
    if not s:
        return TEXT
    single_line = "\n" not in s
    if single_line:
        if _URL.match(s):
            return LINK
        if _EMAIL.match(s):
            return EMAIL
        if _HEX.match(s) or _RGB.match(s):
            return COLOR
        if _WINPATH.match(s) or _UNCPATH.match(s):
            return PATH
    hits = len(_CODE_HINTS.findall(s))
    lines = s.count("\n") + 1
    if hits >= 2 or (hits >= 1 and lines >= 2):
        return CODE
    return TEXT


def preview(text: str, limit: int = 160) -> str:
    """One tidy line for the list: collapses whitespace, trims long text."""
    one = " ".join(text.split())
    return one if len(one) <= limit else one[: limit - 1] + "…"
