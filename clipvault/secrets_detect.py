"""Spot copied text that looks private: passwords, card numbers, IBANs, API keys and tokens.

Such clips are masked in the list and deleted after a few minutes (both adjustable).
"""

from __future__ import annotations

import math
import re
from typing import Optional

_KEY_PATTERNS = [
    ("API key", re.compile(r"^sk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}$")),
    ("GitHub token", re.compile(r"^(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}$|^github_pat_[A-Za-z0-9_]{40,}$")),
    ("AWS key", re.compile(r"^AKIA[0-9A-Z]{16}$")),
    ("Slack token", re.compile(r"^xox[abpors]-[A-Za-z0-9\-]{10,}$")),
    ("Google API key", re.compile(r"^AIza[0-9A-Za-z_\-]{35}$")),
    ("Stripe key", re.compile(r"^(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}$")),
    ("Token", re.compile(r"^eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}$")),  # JWT
    ("Private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]
_CARD = re.compile(r"^(?:\d[ -]?){13,19}$")
_IBAN = re.compile(r"^[A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}$")


def luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _iban_ok(text: str) -> bool:
    s = text.replace(" ", "")
    s = s[4:] + s[:4]
    num = "".join(str(int(c, 36)) for c in s)
    return int(num) % 97 == 1


def _entropy(s: str) -> float:
    counts = {c: s.count(c) for c in set(s)}
    return -sum(n / len(s) * math.log2(n / len(s)) for n in counts.values())


def _password_like(s: str) -> bool:
    if not 8 <= len(s) <= 64 or any(c.isspace() for c in s):
        return False
    if re.match(r"^(?:https?://|www\.|[A-Za-z]:\\|\\\\|/)", s) or "@" in s and "." in s.split("@")[-1]:
        return False  # links, paths, emails
    if re.fullmatch(r"[A-Za-z]+|\d+|[a-z_][a-z0-9_.]*\(?\)?|#[0-9a-fA-F]{3,8}", s):
        return False  # plain words, numbers, identifiers, colours
    classes = sum(bool(re.search(p, s)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    return classes >= 3 and _entropy(s) >= 2.8


def detect(text: str) -> Optional[str]:
    """A short label ('Card number', 'Password', ...) if the text looks secret, else None."""
    s = (text or "").strip()
    if not s or len(s) > 4000:
        return None
    for label, pattern in _KEY_PATTERNS:
        if pattern.search(s):
            return label
    if "\n" in s:
        return None
    if _CARD.match(s):
        digits = re.sub(r"\D", "", s)
        if 13 <= len(digits) <= 19 and luhn(digits) and len(set(digits)) > 1:
            return "Card number"
    up = s.upper()
    if _IBAN.match(up) and _iban_ok(up):
        return "IBAN"
    if _password_like(s):
        return "Password"
    return None


def mask(text: str) -> str:
    s = (text or "").strip()
    tail = s[-4:] if len(s) > 10 else ""
    return "•" * min(12, max(6, len(s) - len(tail))) + tail
