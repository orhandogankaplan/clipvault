import pytest

from clipvault import i18n, links, secrets_detect as sd
from clipvault.privacy import ago, day_group


@pytest.mark.parametrize("text,label", [
    ("4111 1111 1111 1111", "Card number"),
    ("4111-1111-1111-1111", "Card number"),
    ("TR33 0006 1005 1978 6457 8413 26", "IBAN"),
    ("sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123", "API key"),
    ("ghp_" + "a1B2c3D4e5" * 4, "GitHub token"),
    ("AKIAIOSFODNN7EXAMPLE", "AWS key"),
    ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U", "Token"),
    ("Kedi!2024xQ", "Password"),
    ("-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----", "Private key"),
])
def test_detect_secrets(text, label):
    assert sd.detect(text) == label


@pytest.mark.parametrize("text", [
    "hello world", "https://github.com/orhandogankaplan", "kaplan@gmail.com", r"C:\Users\x\a.txt",
    "4111 1111 1111 1112", "1234567890123", "#39d353", "Merhaba", "snake_case_name", "2026-12-06",
    "def f(x):\n    return x", "TR33 0006 1005 1978 6457 8413 27", "password", "12345678",
])
def test_not_secret(text):
    assert sd.detect(text) is None


def test_mask():
    assert sd.mask("4111 1111 1111 1111").endswith("1111") and "4111 " not in sd.mask("4111 1111 1111 1111")
    assert set(sd.mask("abc12345")) == {"•"}


@pytest.mark.parametrize("src,out", [
    ("https://ex.com/a?utm_source=x&utm_medium=y&id=5", "https://ex.com/a?id=5"),
    ("https://ex.com/?fbclid=abc", "https://ex.com/"),
    ("https://youtu.be/xyz?si=abc", "https://youtu.be/xyz"),
    ("https://www.instagram.com/reel/abc/?igsh=xyz", "https://www.instagram.com/reel/abc/"),
    ("https://example.org/search?q=si&si=keep", "https://example.org/search?q=si&si=keep"),
    ("https://ex.com/a#frag?utm_source=x", "https://ex.com/a#frag?utm_source=x"),
    ("not a link", "not a link"),
    ("https://ex.com/a?b=1", "https://ex.com/a?b=1"),
])
def test_clean_url(src, out):
    assert links.clean_url(src) == out


def test_i18n():
    i18n.set_language("en")
    assert i18n._("Paste") == "Paste"
    assert i18n._("{n} clips", n=3) == "3 clips"
    i18n.set_language("tr")
    try:
        assert i18n._("Paste") == "Yapıştır"
        assert i18n._("{n} clips", n=3) == "3 kayıt"
        assert i18n._("Some untranslated text") == "Some untranslated text"
        assert ago(0, 5 * 60) == "5 dk"
        assert ago(0, 10) == "şimdi"
        assert day_group(0, 0) == "Bugün"
    finally:
        i18n.set_language("en")


def test_every_turkish_template_keeps_placeholders():
    import re
    for en, tr in i18n.TR.items():
        assert set(re.findall(r"\{(\w+)\}", en)) == set(re.findall(r"\{(\w+)\}", tr)), en


def test_language_auto():
    assert i18n.resolve("Auto", 0x041F) == "tr"
    assert i18n.resolve("Auto", 0x0409) == "en"
    assert i18n.resolve("Türkçe", 0x0409) == "tr"
    assert i18n.resolve("English", 0x041F) == "en"


def test_store_marks_and_expires_secrets():
    import time
    from clipvault.store import Store
    st = Store()
    a, _ = st.add_text("4111 1111 1111 1111", now=time.time() - 3600)
    b, _ = st.add_text("hello")
    p, _ = st.add_text("Kedi!2024xQ", now=time.time() - 3600)
    st.set_pinned(p, True)
    assert st.get(a).secret == "Card number" and st.get(b).secret is None
    assert st.delete_expired_secrets(0) == 0
    assert st.delete_expired_secrets(10) == 1  # the pinned password stays
    assert st.get(a) is None and st.get(p) is not None
    assert all(c["text"] != "Kedi!2024xQ" for c in st.export_data()["clips"])


def test_phone_image_upload_and_texts():
    import json
    import urllib.request
    from clipvault import phone
    got = []
    srv = phone.PhoneServer(lambda: [], lambda t: None, {"BG": "#000000"}, port=0, host="127.0.0.1",
                            on_image=got.append, texts={"send": "Bilgisayara gönder", "lang": "tr",
                                                        "js": {**phone.DEFAULT_TEXTS["js"], "copy": "Kopyala"}})
    url = srv.start()
    try:
        page = urllib.request.urlopen(url).read().decode()
        assert "Bilgisayara gönder" in page and '"Kopyala"' in page and 'lang="tr"' in page
        base = url.split("?")[0]
        req = urllib.request.Request(f"{base}api/image?t={srv.token}", data=b"\x89PNGdata", method="POST")
        assert json.loads(urllib.request.urlopen(req).read()) == {"ok": True}
        assert got == [b"\x89PNGdata"]
    finally:
        srv.stop()


def test_files_kind():
    from clipvault.store import Store
    st = Store()
    cid, new = st.add_files([r"C:\Users\x\a.txt", r"C:\Users\x\b.png"], "explorer.exe")
    assert new and st.get(cid).kind == "files"
    assert st.search("b.png")[0].id == cid
    assert st.add_files([r"C:\Users\x\a.txt", r"C:\Users\x\b.png"])[0] == cid
    assert st.add_files([]) is None


def test_settings_v14(tmp_path):
    import json
    from clipvault.settings import Settings
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"glass": True, "grab_hotkey": "Bad+X"}))
    s = Settings.load(str(p))
    assert s.backdrop == "Acrylic" and s.grab_hotkey == "Ctrl+Alt+Shift+T" and s.stickies == []
    p.write_text(json.dumps({"backdrop": "Nope"}))
    assert Settings.load(str(p)).backdrop == "None"


def test_showcase_seed():
    from clipvault import showcase
    from clipvault.store import Store
    st = Store()
    showcase.seed_text(st)
    kinds = {c.kind for c in st.search(limit=100)}
    assert {"code", "link", "text", "color", "email", "path"} <= kinds
    assert any(c.secret for c in st.search(limit=100))
    assert any(c.pinned for c in st.search(limit=100)) and st.tags() == [("Work", 2)]
    assert len(st.snippets()) == 4
    assert st.link_meta("https://github.com/orhandogankaplan/clipvault")[0].startswith("clipvault")


def test_showcase_never_uses_real_data_dir(monkeypatch):
    import sys
    from clipvault import winapi
    monkeypatch.setattr(sys, "argv", ["x", "--screenshots"])
    assert "ClipVault-showcase" in winapi.data_dir()
