"""Fetch a copied link's page title and icon for the preview."""

from __future__ import annotations

import html
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Optional

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ClipVault/1.0"


class _Head(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.og_title = ""
        self.icons: list[tuple[int, str]] = []
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self._in_title = True
        elif tag == "meta" and a.get("property", a.get("name", "")).lower() == "og:title":
            self.og_title = a.get("content", "")
        elif tag == "link" and "icon" in a.get("rel", "").lower() and a.get("href"):
            rel = a["rel"].lower()
            rank = 0 if rel in ("icon", "shortcut icon") else 1 if "apple" not in rel else 2
            self.icons.append((rank, a["href"]))

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title and len(self.title) < 300:
            self.title += data


def parse(page: str, base_url: str) -> tuple[Optional[str], str]:
    """(title, absolute icon URL) from a page's HTML."""
    p = _Head()
    try:
        p.feed(page)
    except Exception:
        pass
    title = re.sub(r"\s+", " ", html.unescape(p.og_title or p.title)).strip() or None
    href = sorted(p.icons)[0][1] if p.icons else "/favicon.ico"
    return title, urllib.parse.urljoin(base_url, href)


def normalise(url: str) -> Optional[str]:
    url = url.strip()
    if url.lower().startswith("www."):
        url = "https://" + url
    return url if re.match(r"https?://[^\s/]+", url, re.I) else None


def fetch(url: str, timeout: float = 6) -> tuple[Optional[str], Optional[bytes]]:
    url = normalise(url)
    if not url:
        return None, None
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if "html" not in r.headers.get("content-type", "html"):
            return None, None
        raw = r.read(300_000)
        charset = r.headers.get_content_charset() or "utf-8"
        final = r.geturl()
    title, icon_url = parse(raw.decode(charset, "replace"), final)
    icon = None
    try:
        with urllib.request.urlopen(urllib.request.Request(icon_url, headers={"User-Agent": UA}),
                                    timeout=timeout) as r:
            data = r.read(150_000)
            if data and len(data) < 150_000:
                icon = data
    except Exception:
        pass
    return title, icon
