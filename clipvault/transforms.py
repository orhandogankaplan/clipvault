"""Text transforms offered in the popup's action menu (Ctrl+K / right click)."""

from __future__ import annotations

import base64
import binascii
import json
import re
import urllib.parse
from typing import Callable, Optional

from .classify import LINK


def _title(s: str) -> str:
    return " ".join(w[:1].upper() + w[1:].lower() if w else w for w in s.split(" "))


def _upper(s: str) -> str:  # Turkish-aware: i -> İ
    return s.replace("i", "İ").upper()


def _lower(s: str) -> str:  # Turkish-aware: I -> ı, İ -> i
    return s.replace("I", "ı").replace("İ", "i").lower()


def _json(s: str) -> str:
    return json.dumps(json.loads(s), indent=2, ensure_ascii=False)


def _b64decode(s: str) -> str:
    raw = re.sub(r"\s+", "", s)
    raw += "=" * (-len(raw) % 4)
    try:
        return base64.b64decode(raw, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as exc:
        raise ValueError("not valid Base64 text") from exc


def _one_line(s: str) -> str:
    return re.sub(r"\s*\n\s*", " ", s.strip())


def _slug(s: str) -> str:
    table = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = s.translate(table).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _md_link(s: str) -> str:
    url = s.strip()
    host = urllib.parse.urlparse(url if "://" in url else "https://" + url).netloc
    return f"[{host or url}]({url})"


# (label, function, only_for_kinds or None)
TRANSFORMS: list[tuple[str, Callable[[str], str], Optional[set]]] = [
    ("UPPERCASE", _upper, None),
    ("lowercase", _lower, None),
    ("Title Case", _title, None),
    ("Trim spaces", str.strip, None),
    ("Join into one line", _one_line, None),
    ("slug-for-urls", _slug, None),
    ("Format JSON", _json, None),
    ("URL encode", lambda s: urllib.parse.quote(s, safe=""), None),
    ("URL decode", urllib.parse.unquote, None),
    ("Base64 encode", lambda s: base64.b64encode(s.encode()).decode(), None),
    ("Base64 decode", _b64decode, None),
    ("Markdown link", _md_link, {LINK}),
]


def available(kind: str) -> list[tuple[str, Callable[[str], str]]]:
    return [(label, fn) for label, fn, only in TRANSFORMS if only is None or kind in only]


def apply(label: str, text: str) -> str:
    """Raises ValueError with a readable message if the text can't be transformed."""
    for name, fn, _ in TRANSFORMS:
        if name == label:
            try:
                return fn(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"not valid JSON ({exc.msg}, line {exc.lineno})") from exc
    raise KeyError(label)
