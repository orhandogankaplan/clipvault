"""Colour themes. Each one is checked for readable contrast in the tests."""

from __future__ import annotations

_DARK_KINDS = {"text": "#a6adb8", "link": "#6cb6ff", "email": "#c4a7ff", "color": "#f5b942",
               "code": "#7ee787", "path": "#ff9f8f", "image": "#5fd7e0"}
_LIGHT_KINDS = {"text": "#5f6672", "link": "#1f63d1", "email": "#7a4fd0", "color": "#a86a00",
                "code": "#1d7f3a", "path": "#b8432f", "image": "#0e7c86"}

_RISO_KINDS = {"text": "#4b5280", "link": "#1f5fd1", "email": "#7a3fc9", "color": "#a25a00",
               "code": "#0f7a4a", "path": "#c0392b", "image": "#0d7682"}
_RISO_NIGHT_KINDS = {"text": "#b7bce6", "link": "#7fb2ff", "email": "#cfa8ff", "color": "#ffd84d",
                     "code": "#7ee0a8", "path": "#ff9f8f", "image": "#6fe0ea"}

# Riso and Riso Night are ClipVault's own look: risograph print ink (blue text on cool paper),
# fluorescent pink for what you act on, highlighter yellow for what matched your search.
THEMES: dict[str, dict] = {
    "Riso": dict(BG="#eceef6", PANEL="#f7f8fc", RAISED="#dfe3f1", LINE="#c5cbe2", FG="#1c2163",
                 MUTED="#545b8e", FAINT="#9298bd", ACCENT="#e0115a", ON_ACCENT="#ffffff", MARK="#ffd23f",
                 DANGER="#c62f1d", dark=False, kinds=_RISO_KINDS),
    "Riso Night": dict(BG="#151940", PANEL="#1c2150", RAISED="#262c62", LINE="#353c78", FG="#f3f1ff",
                       MUTED="#a6abd8", FAINT="#6b71a8", ACCENT="#ff5c93", ON_ACCENT="#151940", MARK="#ffd84d",
                       DANGER="#ff9a8f", dark=True, kinds=_RISO_NIGHT_KINDS),
    "Glacier": dict(BG="#1a2130", PANEL="#202839", RAISED="#2a3447", LINE="#323d52", FG="#e5ecf4",
                    MUTED="#8e9bb0", FAINT="#5f6b80", ACCENT="#88c0d0", ON_ACCENT="#1a2130", MARK="#ebcb8b",
                    DANGER="#ff9a8f", dark=True,
                    kinds={**_DARK_KINDS, "color": "#ebcb8b", "link": "#81a1f1"}),
    "Synthwave": dict(BG="#190f28", PANEL="#211536", RAISED="#2d1d48", LINE="#38265a", FG="#f6eefe",
                      MUTED="#a592c2", FAINT="#6c5a8c", ACCENT="#ff4fd8", ON_ACCENT="#190f28", MARK="#4fd8ff",
                      DANGER="#ff8a8a", dark=True,
                      kinds={**_DARK_KINDS, "link": "#4fd8ff", "code": "#b6ff6b", "color": "#ffd34f"}),
    "Forest": dict(BG="#111915", PANEL="#16211b", RAISED="#1f2d25", LINE="#26372d", FG="#e6efe8",
                   MUTED="#8ea597", FAINT="#5a6e61", ACCENT="#8bd17c", ON_ACCENT="#111915", MARK="#e3d27a",
                   DANGER="#ff9585", dark=True, kinds={**_DARK_KINDS, "code": "#e3d27a"}),
    "Amber": dict(BG="#121419", PANEL="#191c23", RAISED="#232731", LINE="#2a2f3a", FG="#ecebe8",
                  MUTED="#8b919c", FAINT="#5c626d", ACCENT="#f5b942", ON_ACCENT="#121419", MARK="#f5b942",
                  DANGER="#ff8f80", dark=True, kinds=_DARK_KINDS),
    "Graphite": dict(BG="#151515", PANEL="#1b1b1b", RAISED="#262626", LINE="#2e2e2e", FG="#ededed",
                     MUTED="#9a9a9a", FAINT="#606060", ACCENT="#ededed", ON_ACCENT="#151515", MARK="#9a9a9a",
                     DANGER="#ff8f80", dark=True,
                     kinds={k: "#b5b5b5" for k in _DARK_KINDS}),
}
for _name, _t in THEMES.items():
    _t.setdefault("style", "riso" if _name.startswith("Riso") else "fluent")

def _lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = out
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def mix(a: str, b: str, t: float) -> str:
    """Blend two #rrggbb colours: t=0 -> a, t=1 -> b."""
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


# ---------------------------------------------------------------- Windows
# The default: Windows 11's own design language (Fluent), tinted with the user's accent colour.
_WIN_LIGHT_KINDS = {"text": "#5c5c5c", "link": "#005fb8", "email": "#6b3fb5", "color": "#8a5300",
                    "code": "#0e7a3c", "path": "#b4361f", "image": "#00727c"}
_WIN_DARK_KINDS = {"text": "#c8c8c8", "link": "#60cdff", "email": "#c9a6ff", "color": "#f7c55c",
                   "code": "#6ccb8b", "path": "#ff9b85", "image": "#5fd6df"}
DEFAULT_ACCENT = "#0078d4"


def windows_theme(dark: bool, accent: str | None = None) -> dict:
    accent = accent or DEFAULT_ACCENT
    if dark:
        base = dict(BG="#202020", PANEL="#272727", RAISED="#2f2f2f", LINE="#3a3a3a", FG="#ffffff",
                    MUTED="#b5b5b5", FAINT="#6e6e6e", DANGER="#ff99a4", dark=True, kinds=_WIN_DARK_KINDS)
        acc = accent
        for _ in range(12):  # lighten until it reads well on the dark surface (Windows does the same)
            if contrast(acc, base["BG"]) >= 4.5:
                break
            acc = mix(acc, "#ffffff", 0.15)
    else:
        base = dict(BG="#f3f3f3", PANEL="#fbfbfb", RAISED="#eaeaea", LINE="#e0e0e0", FG="#1b1b1b",
                    MUTED="#616161", FAINT="#a0a0a0", DANGER="#c42b1c", dark=False, kinds=_WIN_LIGHT_KINDS)
        acc = accent
        for _ in range(12):
            if contrast(acc, base["BG"]) >= 4.5:
                break
            acc = mix(acc, "#000000", 0.15)
    on = "#ffffff" if contrast("#ffffff", acc) >= contrast("#000000", acc) else "#000000"
    return dict(base, ACCENT=acc, ON_ACCENT=on, MARK=acc, style="fluent")


THEMES = {"Windows Light": windows_theme(False), "Windows Dark": windows_theme(True), **THEMES}
AUTO = "Auto"
NAMES = [AUTO] + list(THEMES)
_RENAMED = {"Midnight": "Windows Dark", "Paper": "Windows Light"}


def resolve(name: str, system_dark: bool = True, accent: str | None = None) -> dict:
    name = _RENAMED.get(name, name)
    if name == AUTO or name not in THEMES:
        name = "Windows Dark" if system_dark else "Windows Light"
    if name in ("Windows Dark", "Windows Light"):
        return windows_theme(name == "Windows Dark", accent)
    return THEMES[name]
