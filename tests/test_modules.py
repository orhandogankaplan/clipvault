import json
import time
import urllib.error
import urllib.request

import pytest

from clipvault import ai, codehl, linkmeta, phone
from clipvault.privacy import day_group
from clipvault.snippets import TriggerBuffer, expand


# ----------------------------------------------------------------- snippets
def test_expand_placeholders():
    now = time.mktime((2026, 12, 6, 15, 4, 0, 0, 0, -1))
    text, back = expand("Hi {weekday} {date} {time} [{clipboard}]", now, clipboard="X")
    assert text == "Hi Sunday 06.12.2026 15:04 [X]" and back == 0


def test_expand_cursor():
    text, back = expand("<b>{cursor}</b>")
    assert text == "<b></b>" and back == 4
    text, back = expand("a{cursor}b{cursor}c")
    assert text == "abc" and back == 2


def test_trigger_buffer():
    b = TriggerBuffer([";mail", ";m", ";sig"])
    assert b.feed("hello ;mai") is None
    assert b.feed("l") == ";mail"  # longest trigger wins
    assert b.feed("x;sig") is None  # inside a word: ignored
    b.reset()
    assert b.feed(";si") is None
    b.backspace()
    b.feed("i")
    assert b.feed("g") == ";sig"
    assert b.feed("(;m") == ";m"
    b.feed(";ma")
    b.feed("\n")
    assert b.feed("il") is None


# ----------------------------------------------------------------------- ai
def test_ai_request_and_parse():
    req = ai.build_request("sk-test", "Summarise", "long text")
    body = json.loads(req.data)
    assert req.full_url == ai.API_URL and req.get_header("X-api-key") == "sk-test"
    assert body["model"] == ai.DEFAULT_MODEL and "long text" in body["messages"][0]["content"]
    assert ai.parse_response({"content": [{"type": "text", "text": " Done. "}]}) == "Done."
    with pytest.raises(ai.AIError, match="overloaded"):
        ai.parse_response({"type": "error", "error": {"message": "overloaded"}})
    with pytest.raises(ai.AIError, match="API key"):
        ai.build_request("  ", "Summarise", "x")
    with pytest.raises(ai.AIError):
        ai.build_request("k", "Nope", "x")


# ----------------------------------------------------------------- linkmeta
def test_linkmeta_parse():
    page = """<html><head><title> My &amp; Site </title>
    <link rel="apple-touch-icon" href="/apple.png"><link rel="icon" href="img/fav.png"></head></html>"""
    assert linkmeta.parse(page, "https://ex.com/a/b") == ("My & Site", "https://ex.com/a/img/fav.png")
    og = '<meta property="og:title" content="OG title"><title>t</title>'
    assert linkmeta.parse(og, "https://x.io")[0] == "OG title"
    assert linkmeta.parse("<p>nothing</p>", "https://x.io/p") == (None, "https://x.io/favicon.ico")
    assert linkmeta.normalise("www.a.com") == "https://www.a.com"
    assert linkmeta.normalise("ftp://a") is None


# ------------------------------------------------------------------ codehl
def test_codehl():
    src = 'def f(x):  # note\n    return "a#b" + 42'
    toks = {(src[s:s + n], k) for s, n, k in codehl.tokenize(src)}
    assert ("def", "keyword") in toks and ("f", "function") in toks
    assert ("# note", "comment") in toks and ('"a#b"', "string") in toks
    assert ("42", "number") in toks and ("return", "keyword") in toks
    assert ("x", "keyword") not in toks


# -------------------------------------------------------------- day groups
def test_day_group():
    now = time.mktime((2026, 12, 20, 15, 0, 0, 0, 0, -1))
    assert day_group(now - 60, now) == "Today"
    assert day_group(now - 86400, now) == "Yesterday"
    assert day_group(now - 4 * 86400, now) == "This week"
    assert day_group(now - 12 * 86400, now) == "This month"
    assert day_group(now - 40 * 86400, now) == "November 2026"


# -------------------------------------------------------------------- phone
def test_phone_server_roundtrip():
    got = []
    pal = {"BG": "#000000", "PANEL": "#111111", "RAISED": "#222222", "LINE": "#333333", "FG": "#ffffff",
           "MUTED": "#999999", "ACCENT": "#f5b942", "ON_ACCENT": "#000000", "dark": True}
    srv = phone.PhoneServer(lambda: [{"text": "hello", "meta": "now"}], got.append, pal,
                            port=0, host="127.0.0.1")
    url = srv.start()
    try:
        base = url.split("?")[0]
        page = urllib.request.urlopen(url).read().decode()
        assert "ClipVault" in page and "#f5b942" in page
        data = json.loads(urllib.request.urlopen(f"{base}api/clips?t={srv.token}").read())
        assert data == {"clips": [{"text": "hello", "meta": "now"}]}
        req = urllib.request.Request(f"{base}api/send?t={srv.token}", method="POST",
                                     data=json.dumps({"text": "from phone"}).encode())
        assert json.loads(urllib.request.urlopen(req).read()) == {"ok": True}
        assert got == ["from phone"]
        for bad in (f"{base}api/clips", f"{base}api/clips?t=wrong", base):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(bad)
            assert e.value.code == 403
        req = urllib.request.Request(f"{base}api/send?t={srv.token}", method="POST", data=b'{"text":" "}')
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        assert e.value.code == 400
    finally:
        srv.stop()
    assert not srv.running


def test_lan_ips_ordering(monkeypatch):
    monkeypatch.setattr(phone, "lan_ip", lambda: "192.168.1.20")
    monkeypatch.setattr(phone.socket, "getaddrinfo", lambda *a, **k: [
        (0, 0, 0, "", ("192.168.56.1", 0)), (0, 0, 0, "", ("172.20.0.1", 0)),
        (0, 0, 0, "", ("10.0.0.5", 0)), (0, 0, 0, "", ("127.0.0.1", 0)), (0, 0, 0, "", ("169.254.3.3", 0))])
    assert phone.lan_ips() == ["192.168.1.20", "10.0.0.5", "172.20.0.1", "192.168.56.1"]


def test_public_host_in_url():
    srv = phone.PhoneServer(lambda: [], lambda t: None, {}, port=8787, token="abc")
    srv.public_host = "192.168.1.9"
    assert srv.url == "http://192.168.1.9:8787/?t=abc"
