import time

import pytest

from clipvault.classify import CODE, COLOR, EMAIL, IMAGE, LINK, PATH, TEXT, classify_text, preview
from clipvault.store import MAX_TEXT_BYTES, Store, fts_query


@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.close()


# ------------------------------------------------------------------ classify
@pytest.mark.parametrize("text,kind", [
    ("https://github.com/orhandogankaplan", LINK),
    ("www.example.com/path?x=1", LINK),
    ("kaplanorhandogan@gmail.com", EMAIL),
    ("#39d353", COLOR),
    ("rgb(57, 211, 83)", COLOR),
    (r"C:\Users\orhan\Documents\notes.txt", PATH),
    (r"\\server\share\file.docx", PATH),
    ("def hello():\n    return 1", CODE),
    ("const x = () => {\n  return 1;\n}", CODE),
    ("Bugün akşam toplantı var", TEXT),
    ("https://a.com and more words", TEXT),
])
def test_classify(text, kind):
    assert classify_text(text) == kind


def test_preview_collapses_and_trims():
    assert preview("a\n\n  b\tc") == "a b c"
    long = "x" * 500
    assert len(preview(long, 100)) == 100 and preview(long, 100).endswith("…")


# ---------------------------------------------------------------------- store
def test_add_and_list_newest_first(store):
    store.add_text("first", now=1)
    store.add_text("second", now=2)
    assert [c.text for c in store.search()] == ["second", "first"]


def test_duplicate_moves_to_top_instead_of_adding(store):
    a, new_a = store.add_text("same", now=1)
    store.add_text("other", now=2)
    b, new_b = store.add_text("same", source_app="Code.exe", now=3)
    assert a == b and new_a and not new_b
    assert store.count() == 2
    top = store.search()[0]
    assert top.text == "same" and top.use_count == 2 and top.source_app == "Code.exe"


def test_blank_and_huge_text_ignored(store):
    assert store.add_text("   \n ") is None
    assert store.add_text("x" * (MAX_TEXT_BYTES + 1)) is None
    assert store.count() == 0


def test_kind_is_stored(store):
    cid, _ = store.add_text("https://claude.ai")
    assert store.get(cid).kind == LINK


def test_search_prefix_and_all_words(store):
    store.add_text("git pull origin main", now=1)
    store.add_text("git push", now=2)
    store.add_text("pull request link", now=3)
    assert [c.text for c in store.search("git pul")] == ["git pull origin main"]
    assert {c.text for c in store.search("pu")} == {"git pull origin main", "git push", "pull request link"}


def test_search_ignores_turkish_diacritics_and_case(store):
    store.add_text("Wi-Fi şifresi: Kedi123")
    assert store.search("sifre")
    assert store.search("ŞİFRE")
    assert store.search("kedi")


def test_search_punctuation_only_falls_back_to_like(store):
    store.add_text("#39d353")
    store.add_text("plain")
    assert [c.text for c in store.search("#")] == ["#39d353"]


def test_search_by_source_app(store):
    store.add_text("hello", source_app="chrome.exe")
    assert store.search("chrome")


def test_search_filter_by_kind(store):
    store.add_text("https://a.com", now=1)
    store.add_text("note", now=2)
    assert [c.kind for c in store.search(kinds=[LINK])] == [LINK]


def test_pinned_always_first(store):
    old, _ = store.add_text("old but pinned", now=1)
    store.add_text("new", now=2)
    store.set_pinned(old, True)
    assert store.search()[0].text == "old but pinned"
    assert store.toggle_pin(old) is False
    assert store.search()[0].text == "new"


def test_touch_moves_to_top(store):
    a, _ = store.add_text("a", now=1)
    store.add_text("b", now=2)
    store.touch(a, now=3)
    assert store.search()[0].text == "a"


def test_delete_also_removes_from_index(store):
    cid, _ = store.add_text("secret token")
    store.delete(cid)
    assert store.search("secret") == []


def test_prune_keeps_pinned(store):
    now = time.time()
    old, _ = store.add_text("old", now=now - 40 * 86400)
    pinned, _ = store.add_text("old pinned", now=now - 40 * 86400)
    store.set_pinned(pinned, True)
    store.add_text("fresh", now=now)
    assert store.prune(max_age_days=30, max_items=None, now=now) == 1
    assert {c.text for c in store.search()} == {"old pinned", "fresh"}


def test_prune_max_items(store):
    for i in range(10):
        store.add_text(f"item {i}", now=i + 1)
    store.prune(max_age_days=None, max_items=3)
    assert [c.text for c in store.search()] == ["item 9", "item 8", "item 7"]


def test_clear_keeps_pinned(store):
    a, _ = store.add_text("keep")
    store.add_text("drop")
    store.set_pinned(a, True)
    store.clear()
    assert [c.text for c in store.search()] == ["keep"]


def test_images_dedupe_and_list(store):
    png = b"\x89PNG fake bytes"
    a, new = store.add_image(png, 10, 20, now=1)
    b, new2 = store.add_image(png, 10, 20, now=2)
    assert a == b and new and not new2
    clip = store.get(a)
    assert clip.kind == IMAGE and clip.image == png and (clip.width, clip.height) == (10, 20)
    assert store.search("image")


def test_same_bytes_as_text_and_image_are_different(store):
    store.add_text("abc")
    store.add_image(b"abc", 1, 1)
    assert store.count() == 2


def test_fts_query_builder():
    assert fts_query("git pull") == '"git"* AND "pull"*'
    assert fts_query('a"b') == '"a"* AND "b"*'
    assert fts_query("#->") is None


def test_persists_to_disk(tmp_path):
    db = tmp_path / "sub" / "clips.db"
    s = Store(db)
    s.add_text("remember me")
    s.close()
    s2 = Store(db)
    assert s2.search("remember")[0].text == "remember me"
    s2.close()
