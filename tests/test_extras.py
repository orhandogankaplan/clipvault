import json

import pytest

from clipvault import transforms
from clipvault.classify import LINK, TEXT
from clipvault.settings import MOD_ALT, MOD_CONTROL, MOD_SHIFT, Settings, parse_hotkey
from clipvault.store import Store


# --------------------------------------------------------------- transforms
@pytest.mark.parametrize("label,src,out", [
    ("UPPERCASE", "istanbul ılık", "İSTANBUL ILIK"),
    ("lowercase", "IRMAK İZMİR", "ırmak izmir"),
    ("Title Case", "hello big world", "Hello Big World"),
    ("Trim spaces", "  x  ", "x"),
    ("Join into one line", "a\n  b\n\nc", "a b c"),
    ("slug-for-urls", "Çok Güzel Başlık!", "cok-guzel-baslik"),
    ("URL encode", "a b&c", "a%20b%26c"),
    ("URL decode", "a%20b", "a b"),
    ("Base64 encode", "merhaba", "bWVyaGFiYQ=="),
    ("Base64 decode", "bWVyaGFiYQ", "merhaba"),
    ("Markdown link", "https://github.com/x", "[github.com](https://github.com/x)"),
])
def test_transforms(label, src, out):
    assert transforms.apply(label, src) == out


def test_json_format_and_error():
    assert json.loads(transforms.apply("Format JSON", '{"a":[1,2]}')) == {"a": [1, 2]}
    with pytest.raises(ValueError, match="not valid JSON"):
        transforms.apply("Format JSON", "{nope")
    with pytest.raises(ValueError):
        transforms.apply("Base64 decode", "!!!")


def test_markdown_only_for_links():
    assert "Markdown link" in [l for l, _ in transforms.available(LINK)]
    assert "Markdown link" not in [l for l, _ in transforms.available(TEXT)]


# ----------------------------------------------------------------- settings
def test_parse_hotkey():
    assert parse_hotkey("Ctrl+Shift+V") == (MOD_CONTROL | MOD_SHIFT, 0x56)
    assert parse_hotkey("Alt+V") == (MOD_ALT, 0x56)
    assert parse_hotkey("Ctrl+Shift+Space") == (MOD_CONTROL | MOD_SHIFT, 0x20)
    assert parse_hotkey("Ctrl+`") == (MOD_CONTROL, 0xC0)
    assert parse_hotkey("Ctrl+F5") == (MOD_CONTROL, 0x74)
    for bad in ("", "V", "Hyper+V", "Ctrl+Enterr"):
        with pytest.raises(ValueError):
            parse_hotkey(bad)


def test_settings_roundtrip_and_validation(tmp_path):
    path = str(tmp_path / "s" / "settings.json")
    s = Settings.load(path)
    assert s.first_run and s.hotkey == "Ctrl+Shift+V"
    s.first_run = False
    s.keep_days = 7
    s.save(path)
    assert Settings.load(path).keep_days == 7 and not Settings.load(path).first_run

    with open(path, "w") as f:
        json.dump({"hotkey": "Nope+Q", "keep_days": "x", "max_items": 5, "junk": 1}, f)
    s = Settings.load(path)
    assert s.hotkey == "Ctrl+Shift+V" and s.keep_days == 30 and s.max_items == 50


def test_corrupt_settings_fall_back(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{broken")
    assert Settings.load(str(path)).hotkey == "Ctrl+Shift+V"


def test_ignored_apps():
    s = Settings()
    assert s.is_ignored("keepassxc.exe")
    assert not s.is_ignored("chrome.exe")
    assert not s.is_ignored(None)


# -------------------------------------------------------------- store extras
def test_counts_by_kind():
    st = Store()
    st.add_text("https://a.com")
    st.add_text("https://b.com")
    pid, _ = st.add_text("note")
    st.set_pinned(pid, True)
    c = st.counts()
    assert c["all"] == 3 and c[LINK] == 2 and c[TEXT] == 1 and c["pinned"] == 1


def test_search_pinned_only():
    st = Store()
    a, _ = st.add_text("alpha")
    st.add_text("alpha two")
    st.set_pinned(a, True)
    assert [c.text for c in st.search("alpha", pinned_only=True)] == ["alpha"]


# ------------------------------------------------------------------- themes
from clipvault import ocr, themes  # noqa: E402
from clipvault.classify import IMAGE  # noqa: E402


@pytest.mark.parametrize("name", list(themes.THEMES))
def test_theme_contrast(name):
    t = themes.THEMES[name]
    for bg in (t["BG"], t["PANEL"], t["RAISED"]):
        assert themes.contrast(t["FG"], bg) >= 7, name
        assert themes.contrast(t["MUTED"], bg) >= 3.5, name
    assert themes.contrast(t["ON_ACCENT"], t["ACCENT"]) >= 4.5, name
    for kind, color in t["kinds"].items():
        assert themes.contrast(color, t["BG"]) >= 3.5, (name, kind)
    assert "MARK" in t
    assert set(t["kinds"]) == {"text", "link", "email", "color", "code", "path", "image"}


def test_theme_resolve_and_mix():
    assert themes.resolve("Auto", True)["BG"] == "#202020"
    assert themes.resolve("Auto", False)["BG"] == "#f3f3f3"
    assert themes.resolve("Glacier") is themes.THEMES["Glacier"]
    assert themes.resolve("Midnight")["dark"]  # old name from v0.3
    assert themes.resolve("Riso")["style"] == "riso"


@pytest.mark.parametrize("accent", ["#0078d4", "#ffb900", "#e81123", "#00cc6a", "#744da9", "#000000", "#ffffff"])
@pytest.mark.parametrize("dark", [True, False])
def test_windows_theme_any_accent_is_readable(accent, dark):
    t = themes.windows_theme(dark, accent)
    assert themes.contrast(t["ACCENT"], t["BG"]) >= 4.5
    assert themes.contrast(t["ON_ACCENT"], t["ACCENT"]) >= 4.5
    assert themes.mix("#000000", "#ffffff", 0.5) == "#808080"


# ---------------------------------------------------------------------- ocr
def test_ocr_clean():
    assert ocr.clean("  Hello   world \r\n\n|\n a \nError 404:  not found ") == \
        "Hello world\na\nError 404: not found"


def test_image_text_makes_image_searchable():
    st = Store()
    cid, _ = st.add_image(b"png", 800, 600)
    assert st.images_needing_ocr() == [cid]
    st.set_image_text(cid, "TypeError: cannot read property")
    assert st.images_needing_ocr() == []
    assert [c.id for c in st.search("typeerror")] == [cid]
    clip = st.get(cid)
    assert clip.kind == IMAGE and clip.text.split("\n", 1)[1] == "TypeError: cannot read property"


def test_image_without_text_is_not_retried():
    st = Store()
    cid, _ = st.add_image(b"png2", 10, 10)
    st.set_image_text(cid, "")
    assert st.images_needing_ocr() == []


def test_settings_new_fields(tmp_path):
    s = Settings.load(str(tmp_path / "x.json"))
    assert s.theme == "Auto" and s.animations and s.read_image_text
