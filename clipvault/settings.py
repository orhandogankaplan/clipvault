"""User settings, stored as JSON next to the database."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 0x1, 0x2, 0x4, 0x8

HOTKEYS = ["Ctrl+Shift+V", "Ctrl+Alt+V", "Alt+V", "Ctrl+Shift+Space", "Ctrl+`"]
PLAIN_HOTKEYS = ["Ctrl+Alt+Shift+V", "Ctrl+Shift+B", "Alt+Shift+V", "Off"]
GRAB_HOTKEYS = ["Ctrl+Alt+Shift+T", "Win+Shift+T", "Ctrl+Shift+Alt+S", "Off"]
BACKDROPS = ["None", "Mica", "Acrylic"]
_MODS = {"ctrl": MOD_CONTROL, "shift": MOD_SHIFT, "alt": MOD_ALT, "win": MOD_WIN}
_KEYS = {"space": 0x20, "`": 0xC0}


def parse_hotkey(text: str) -> tuple[int, int]:
    """'Ctrl+Shift+V' -> (MOD_CONTROL | MOD_SHIFT, 0x56)."""
    parts = [p.strip().lower() for p in text.split("+") if p.strip()]
    if not parts:
        raise ValueError("empty hotkey")
    *mods, key = parts
    m = 0
    for name in mods:
        if name not in _MODS:
            raise ValueError(f"unknown modifier {name!r}")
        m |= _MODS[name]
    if key in _KEYS:
        vk = _KEYS[key]
    elif len(key) == 1 and key.isalnum():
        vk = ord(key.upper())
    elif key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        vk = 0x70 + int(key[1:]) - 1
    else:
        raise ValueError(f"unknown key {key!r}")
    if not m:
        raise ValueError("a hotkey needs at least one modifier")
    return m, vk


@dataclass
class Settings:
    hotkey: str = "Ctrl+Shift+V"
    keep_days: int = 30
    max_items: int = 2000
    record_images: bool = True
    keep_open: bool = False
    theme: str = "Auto"
    animations: bool = True
    read_image_text: bool = True
    glass: bool = False
    compact: bool = False
    expand_snippets: bool = True
    fetch_link_titles: bool = True
    ai_key: str = ""
    ai_model: str = "claude-haiku-5-5"
    language: str = "Auto"
    plain_hotkey: str = "Ctrl+Alt+Shift+V"
    clean_links: bool = True
    mask_secrets: bool = True
    secret_minutes: int = 10
    grab_hotkey: str = "Ctrl+Alt+Shift+T"
    open_near_caret: bool = True
    backdrop: str = "None"  # None, Mica (Windows 11) or Acrylic
    tour_done: bool = False
    stickies: list = field(default_factory=list)  # [{"id": 3, "x": .., "y": .., "w": .., "h": ..}]
    ignored_apps: list = field(default_factory=lambda: ["KeePass.exe", "KeePassXC.exe", "1Password.exe",
                                                         "Bitwarden.exe"])
    first_run: bool = True

    @classmethod
    def load(cls, path: str) -> "Settings":
        s = cls()
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return s
        known = {f.name: f.type for f in fields(cls)}
        for key, value in data.items():
            if key in known and type(value) is type(getattr(s, key)):
                setattr(s, key, value)
        try:
            parse_hotkey(s.hotkey)
        except ValueError:
            s.hotkey = cls.hotkey
        for name in ("plain_hotkey", "grab_hotkey"):
            if getattr(s, name) != "Off":
                try:
                    parse_hotkey(getattr(s, name))
                except ValueError:
                    setattr(s, name, getattr(cls, name))
        if s.backdrop not in BACKDROPS:
            s.backdrop = "None"
        if data.get("glass") and "backdrop" not in data:  # setting from v1.0-v1.3
            s.backdrop = "Acrylic"
        s.secret_minutes = max(0, min(10_080, s.secret_minutes))
        s.keep_days = max(1, min(3650, s.keep_days))
        s.max_items = max(50, min(100_000, s.max_items))
        return s

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)

    def is_ignored(self, app: str | None) -> bool:
        return bool(app) and app.lower() in {a.strip().lower() for a in self.ignored_apps if a.strip()}
