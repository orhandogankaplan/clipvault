import json
import sqlite3
import time

import pytest

from clipvault.classify import CODE, IMAGE, LINK, TEXT
from clipvault.store import Store


@pytest.fixture
def st():
    s = Store()
    yield s
    s.close()


def test_tags(st):
    a, _ = st.add_text("alpha")
    b, _ = st.add_text("beta")
    st.add_text("gamma")
    st.set_tag(a, "Work")
    st.set_tag(b, "Work")
    assert st.tags() == [("Work", 2)]
    assert {c.text for c in st.search(tag="Work")} == {"alpha", "beta"}
    assert [c.text for c in st.search("alp", tag="Work")] == ["alpha"]
    st.set_tag(a, "  ")
    assert st.get(a).tag is None


def test_update_text_reclassifies_and_reindexes(st):
    cid, _ = st.add_text("hello")
    assert st.update_text(cid, "https://example.com") == cid
    clip = st.get(cid)
    assert clip.kind == LINK and st.search("example")[0].id == cid
    assert st.search("hello") == []
    # copying the new text again is recognised as the same clip
    assert st.add_text("https://example.com")[0] == cid


def test_update_text_merges_into_existing(st):
    keep, _ = st.add_text("same")
    other, _ = st.add_text("different")
    st.set_pinned(other, True)
    st.set_tag(other, "X")
    assert st.update_text(other, "same") == keep
    clip = st.get(keep)
    assert clip.pinned and clip.tag == "X" and st.get(other) is None and st.count() == 1


def test_update_text_refuses_images_and_blank(st):
    img, _ = st.add_image(b"p", 1, 1)
    t, _ = st.add_text("x")
    assert st.update_text(img, "y") is None
    assert st.update_text(t, "   ") is None


def test_stats(st):
    now = time.time()
    st.add_text("a", source_app="chrome.exe", now=now)
    st.add_text("b", source_app="chrome.exe", now=now)
    c, _ = st.add_text("def f():\n    return 1", source_app="Code.exe", now=now - 86400)
    st.touch(c)
    st.touch(c)
    s = st.stats(days=7, now=now)
    assert len(s["per_day"]) == 7 and s["per_day"][-1][1] == 2 and s["per_day"][-2][1] == 1
    assert s["apps"][0] == ("chrome.exe", 2)
    assert dict(s["kinds"])[CODE] == 1 and dict(s["kinds"])[TEXT] == 2
    assert s["top"][0].id == c and s["total"] == 3 and s["uses"] == 5


def test_export_import_roundtrip(st, tmp_path):
    a, _ = st.add_text("keep me", source_app="x.exe")
    st.set_pinned(a, True)
    st.set_tag(a, "Work")
    img, _ = st.add_image(b"\x89PNG..", 3, 4)
    st.set_image_text(img, "words in picture")
    st.add_snippet(";hi", "Greeting", "Hello there")
    data = json.loads(json.dumps(st.export_data()))  # must be JSON-safe

    other = Store()
    other.add_text("already here")
    assert other.import_data(data) == (2, 1)
    assert other.import_data(data) == (0, 0)  # second import adds nothing
    clip = other.search("keep")[0]
    assert clip.pinned and clip.tag == "Work" and clip.source_app == "x.exe"
    pic = other.search("picture")[0]
    assert pic.kind == IMAGE and pic.image == b"\x89PNG.."
    assert other.snippets()[0].body == "Hello there"
    with pytest.raises(ValueError):
        other.import_data({"clips": []})


def test_snippets_crud(st):
    sid = st.add_snippet(";mail", "Email", "me@example.com")
    with pytest.raises(ValueError):
        st.add_snippet(";mail", "", "dup")
    with pytest.raises(ValueError):
        st.add_snippet("has space", "", "x")
    st.add_snippet(";sig", "Signature", "Best,\nOrhan")
    assert [s.trigger for s in st.snippets("orhan")] == [";sig"]
    st.snippet_used(sid)
    assert st.snippets()[0].trigger == ";mail"
    st.update_snippet(sid, ";email", "Email", "new@example.com")
    assert st.snippets("new@")[0].trigger == ";email"
    st.delete_snippet(sid)
    assert [s.trigger for s in st.snippets()] == [";sig"]


def test_link_meta(st):
    assert st.link_meta("https://a.com") is None
    st.set_link_meta("https://a.com", "A site", b"ico")
    assert st.link_meta("https://a.com") == ("A site", b"ico")


def test_migrates_old_database(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript("""CREATE TABLE clips (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, text TEXT, image BLOB,
        width INTEGER, height INTEGER, hash TEXT NOT NULL UNIQUE, source_app TEXT, created REAL NOT NULL,
        last_used REAL NOT NULL, use_count INTEGER NOT NULL DEFAULT 1, pinned INTEGER NOT NULL DEFAULT 0);
        INSERT INTO clips (kind, text, hash, created, last_used) VALUES ('text', 'old', 'h', 1, 1);""")
    db.commit()
    db.close()
    s = Store(path)
    assert s.get(1).text == "old" and s.get(1).tag is None
    s.set_tag(1, "T")
    assert s.get(1).tag == "T"
