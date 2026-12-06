"""Clipboard history storage: SQLite with a full-text index.

* Every distinct piece of content is stored once (keyed by a SHA-256 hash).
  Copying it again moves it back to the top instead of adding a duplicate.
* Text is indexed with FTS5 (unicode61, diacritics removed), so "sifre"
  finds "şifre" and every word of the query only has to start a word.
* Pinned clips are never pruned.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from .classify import FILES, IMAGE, classify_text
from .secrets_detect import detect as detect_secret

MAX_TEXT_BYTES = 1_000_000  # ignore giant copies (whole log files etc.)

SCHEMA = """
CREATE TABLE IF NOT EXISTS clips (
    id         INTEGER PRIMARY KEY,
    kind       TEXT    NOT NULL,
    text       TEXT,
    image      BLOB,
    width      INTEGER,
    height     INTEGER,
    hash       TEXT    NOT NULL UNIQUE,
    source_app TEXT,
    created    REAL    NOT NULL,
    last_used  REAL    NOT NULL,
    use_count  INTEGER NOT NULL DEFAULT 1,
    pinned     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS snippets (
    id        INTEGER PRIMARY KEY,
    trigger   TEXT    NOT NULL UNIQUE,
    name      TEXT    NOT NULL DEFAULT '',
    body      TEXT    NOT NULL,
    created   REAL    NOT NULL,
    use_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS link_meta (
    url     TEXT PRIMARY KEY,
    title   TEXT,
    icon    BLOB,
    fetched REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS clips_order ON clips (pinned DESC, last_used DESC);

CREATE VIRTUAL TABLE IF NOT EXISTS clips_fts USING fts5(
    text, source_app,
    content='clips', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS clips_ai AFTER INSERT ON clips BEGIN
    INSERT INTO clips_fts(rowid, text, source_app) VALUES (new.id, new.text, new.source_app);
END;
CREATE TRIGGER IF NOT EXISTS clips_ad AFTER DELETE ON clips BEGIN
    INSERT INTO clips_fts(clips_fts, rowid, text, source_app) VALUES ('delete', old.id, old.text, old.source_app);
END;
CREATE TRIGGER IF NOT EXISTS clips_au AFTER UPDATE OF text, source_app ON clips BEGIN
    INSERT INTO clips_fts(clips_fts, rowid, text, source_app) VALUES ('delete', old.id, old.text, old.source_app);
    INSERT INTO clips_fts(rowid, text, source_app) VALUES (new.id, new.text, new.source_app);
END;
"""

_WORD = re.compile(r"\w+", re.UNICODE)
_COLUMNS = "id, kind, text, image, width, height, source_app, created, last_used, use_count, pinned, tag, secret"


@dataclass
class Clip:
    id: int
    kind: str
    text: Optional[str]
    image: Optional[bytes]
    width: Optional[int]
    height: Optional[int]
    source_app: Optional[str]
    created: float
    last_used: float
    use_count: int
    pinned: bool
    tag: Optional[str] = None
    secret: Optional[str] = None  # 'Password', 'Card number' ... when the text looks private

    @classmethod
    def from_row(cls, row: tuple) -> "Clip":
        return cls(*row[:10], bool(row[10]), row[11] if len(row) > 11 else None,
                   row[12] if len(row) > 12 else None)


@dataclass
class Snippet:
    id: int
    trigger: str
    name: str
    body: str
    created: float
    use_count: int


def _hash(data: bytes, kind: str) -> str:
    return hashlib.sha256(kind.encode() + b"\0" + data).hexdigest()


def fts_query(query: str) -> Optional[str]:
    """Turn what the user typed into an FTS5 prefix query.

    "git pull orig" -> '"git"* AND "pull"* AND "orig"*'
    Returns None when the query has no word characters (e.g. "#" or "->").
    """
    words = _WORD.findall(query)
    if not words:
        return None
    return " AND ".join('"' + w.replace('"', '""') + '"*' for w in words)


class Store:
    def __init__(self, path: str | Path = ":memory:"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(clips)")}
        if "tag" not in cols:  # databases made by v0.1-v0.3
            self.db.execute("ALTER TABLE clips ADD COLUMN tag TEXT")
        if "secret" not in cols:  # databases made before v1.3
            self.db.execute("ALTER TABLE clips ADD COLUMN secret TEXT")
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    # ------------------------------------------------------------------ write
    def _upsert(self, kind: str, digest: str, values: dict, now: float) -> tuple[int, bool]:
        row = self.db.execute("SELECT id FROM clips WHERE hash = ?", (digest,)).fetchone()
        if row:
            self.db.execute(
                "UPDATE clips SET last_used = ?, use_count = use_count + 1,"
                " source_app = COALESCE(?, source_app) WHERE id = ?",
                (now, values.get("source_app"), row[0]),
            )
            self.db.commit()
            return row[0], False
        cols = ["kind", "hash", "created", "last_used"] + list(values)
        cur = self.db.execute(
            f"INSERT INTO clips ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
            [kind, digest, now, now, *values.values()],
        )
        self.db.commit()
        return cur.lastrowid, True

    def add_text(self, text: str, source_app: Optional[str] = None, now: Optional[float] = None) -> Optional[tuple[int, bool]]:
        """Store copied text. Returns (id, is_new) or None if it was ignored."""
        if not text or not text.strip():
            return None
        data = text.encode("utf-8", "surrogatepass")
        if len(data) > MAX_TEXT_BYTES:
            return None
        kind = classify_text(text)
        res = self._upsert(kind, _hash(data, "text"), {"text": text, "source_app": source_app}, now or time.time())
        label = detect_secret(text)
        if label:
            self.db.execute("UPDATE clips SET secret = ? WHERE id = ?", (label, res[0]))
            self.db.commit()
        return res

    def add_files(self, paths: list[str], source_app: Optional[str] = None,
                  now: Optional[float] = None) -> Optional[tuple[int, bool]]:
        """Files copied in Explorer. Stored as their full paths, one per line."""
        paths = [p for p in paths if p]
        if not paths:
            return None
        text = "\n".join(paths)
        return self._upsert(FILES, _hash(text.encode("utf-8", "surrogatepass"), FILES),
                            {"text": text, "source_app": source_app}, now or time.time())

    def add_image(self, png: bytes, width: int, height: int, source_app: Optional[str] = None,
                  now: Optional[float] = None) -> Optional[tuple[int, bool]]:
        if not png:
            return None
        return self._upsert(
            IMAGE, _hash(png, IMAGE),
            {"image": png, "width": width, "height": height, "source_app": source_app,
             "text": f"image {width}x{height}"},
            now or time.time(),
        )

    def set_image_text(self, clip_id: int, text: str) -> None:
        """Attach OCR text to an image so search finds it. Stored as 'image WxH' + newline + text."""
        clip = self.get(clip_id)
        if clip is None or clip.kind != IMAGE:
            return
        head = f"image {clip.width}x{clip.height}"
        self.db.execute("UPDATE clips SET text = ? WHERE id = ?",
                        (head + ("\n" + text.strip() if text.strip() else "\n"), clip_id))
        self.db.commit()

    def images_needing_ocr(self, limit: int = 20) -> list[int]:
        """Images never OCR'd yet (their text has no newline), newest first."""
        rows = self.db.execute("SELECT id FROM clips WHERE kind = ? AND instr(text, char(10)) = 0"
                               " ORDER BY last_used DESC LIMIT ?", (IMAGE, limit)).fetchall()
        return [r[0] for r in rows]

    def touch(self, clip_id: int, now: Optional[float] = None) -> None:
        """Mark a clip as just used (pasted from ClipVault): moves it to the top."""
        self.db.execute("UPDATE clips SET last_used = ?, use_count = use_count + 1 WHERE id = ?",
                        (now or time.time(), clip_id))
        self.db.commit()

    def set_pinned(self, clip_id: int, pinned: bool) -> None:
        self.db.execute("UPDATE clips SET pinned = ? WHERE id = ?", (int(pinned), clip_id))
        self.db.commit()

    def toggle_pin(self, clip_id: int) -> bool:
        clip = self.get(clip_id)
        if clip is None:
            return False
        self.set_pinned(clip_id, not clip.pinned)
        return not clip.pinned

    def delete(self, clip_id: int) -> None:
        self.db.execute("DELETE FROM clips WHERE id = ?", (clip_id,))
        self.db.commit()

    def set_secret(self, clip_id: int, label: Optional[str]) -> None:
        self.db.execute("UPDATE clips SET secret = ? WHERE id = ?", (label, clip_id))
        self.db.commit()

    def delete_expired_secrets(self, minutes: float, now: Optional[float] = None) -> int:
        """Delete unpinned private-looking clips not used for `minutes`. 0 keeps them."""
        if not minutes or minutes <= 0:
            return 0
        cur = self.db.execute("DELETE FROM clips WHERE secret IS NOT NULL AND pinned = 0 AND last_used < ?",
                              ((now or time.time()) - minutes * 60,))
        self.db.commit()
        return cur.rowcount

    def clear(self, keep_pinned: bool = True) -> int:
        cur = self.db.execute("DELETE FROM clips" + (" WHERE pinned = 0" if keep_pinned else ""))
        self.db.commit()
        return cur.rowcount

    def prune(self, max_age_days: Optional[float] = 30, max_items: Optional[int] = 2000,
              now: Optional[float] = None) -> int:
        """Remove old, unpinned clips. Returns how many were removed."""
        now = now or time.time()
        removed = 0
        if max_age_days is not None:
            cur = self.db.execute("DELETE FROM clips WHERE pinned = 0 AND last_used < ?",
                                  (now - max_age_days * 86400,))
            removed += cur.rowcount
        if max_items is not None:
            cur = self.db.execute(
                "DELETE FROM clips WHERE pinned = 0 AND id NOT IN ("
                " SELECT id FROM clips WHERE pinned = 0 ORDER BY last_used DESC LIMIT ?)",
                (max_items,),
            )
            removed += cur.rowcount
        self.db.commit()
        return removed

    # ------------------------------------------------------------------- read
    def get(self, clip_id: int) -> Optional[Clip]:
        row = self.db.execute(f"SELECT {_COLUMNS} FROM clips WHERE id = ?", (clip_id,)).fetchone()
        return Clip.from_row(row) if row else None

    def count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM clips").fetchone()[0]

    def counts(self) -> dict:
        """{'all': n, 'pinned': n, 'link': n, ...} for the filter chips."""
        out = {"all": self.count(),
               "pinned": self.db.execute("SELECT COUNT(*) FROM clips WHERE pinned = 1").fetchone()[0]}
        out.update(dict(self.db.execute("SELECT kind, COUNT(*) FROM clips GROUP BY kind").fetchall()))
        return out

    def search(self, query: str = "", kinds: Optional[Iterable[str]] = None, limit: int = 200,
               pinned_only: bool = False, tag: Optional[str] = None) -> list[Clip]:
        """Newest first, pinned on top. An empty query lists everything."""
        where, params = (["c.pinned = 1"] if pinned_only else []), []
        if tag is not None:
            where.append("c.tag = ?")
            params.append(tag)
        q = query.strip()
        if q:
            fq = fts_query(q)
            if fq:
                where.append("c.id IN (SELECT rowid FROM clips_fts WHERE clips_fts MATCH ?)")
                params.append(fq)
            else:  # punctuation-only query such as "#" or "=>"
                where.append("c.text LIKE ? ESCAPE '\\'")
                params.append("%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
        kinds = list(kinds or [])
        if kinds:
            where.append(f"c.kind IN ({', '.join('?' * len(kinds))})")
            params.extend(kinds)
        sql = f"SELECT {', '.join('c.' + c.strip() for c in _COLUMNS.split(','))} FROM clips c"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY c.pinned DESC, c.last_used DESC LIMIT ?"
        params.append(limit)
        return [Clip.from_row(r) for r in self.db.execute(sql, params).fetchall()]

    # ------------------------------------------------------------ collections
    def set_tag(self, clip_id: int, tag: Optional[str]) -> None:
        tag = (tag or "").strip() or None
        self.db.execute("UPDATE clips SET tag = ? WHERE id = ?", (tag, clip_id))
        self.db.commit()

    def tags(self) -> list[tuple[str, int]]:
        return self.db.execute("SELECT tag, COUNT(*) FROM clips WHERE tag IS NOT NULL"
                               " GROUP BY tag ORDER BY tag COLLATE NOCASE").fetchall()

    # ------------------------------------------------------------------ edit
    def update_text(self, clip_id: int, text: str) -> Optional[int]:
        """Replace a text clip's content. If identical text already exists elsewhere,
        that clip is kept (and pinned/tagged like this one) and this one removed.
        Returns the id that now holds the text."""
        clip = self.get(clip_id)
        if clip is None or clip.kind == IMAGE or not text.strip():
            return None
        digest = _hash(text.encode("utf-8", "surrogatepass"), "text")
        other = self.db.execute("SELECT id FROM clips WHERE hash = ? AND id != ?", (digest, clip_id)).fetchone()
        if other:
            self.db.execute("UPDATE clips SET pinned = MAX(pinned, ?), tag = COALESCE(tag, ?), last_used = ?"
                            " WHERE id = ?", (int(clip.pinned), clip.tag, time.time(), other[0]))
            self.db.execute("DELETE FROM clips WHERE id = ?", (clip_id,))
            self.db.commit()
            return other[0]
        self.db.execute("UPDATE clips SET text = ?, hash = ?, kind = ?, secret = ? WHERE id = ?",
                        (text, digest, classify_text(text), detect_secret(text), clip_id))
        self.db.commit()
        return clip_id

    # ----------------------------------------------------------------- stats
    def stats(self, days: int = 14, now: Optional[float] = None) -> dict:
        now = now or time.time()
        midnight = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
        per_day = []
        for i in range(days - 1, -1, -1):
            start = midnight - i * 86400
            n = self.db.execute("SELECT COUNT(*) FROM clips WHERE created >= ? AND created < ?",
                                (start, start + 86400)).fetchone()[0]
            per_day.append((start, n))
        apps = self.db.execute("SELECT source_app, COUNT(*) n FROM clips WHERE source_app IS NOT NULL"
                               " GROUP BY source_app ORDER BY n DESC LIMIT 6").fetchall()
        kinds = self.db.execute("SELECT kind, COUNT(*) n FROM clips GROUP BY kind ORDER BY n DESC").fetchall()
        top = self.db.execute(f"SELECT {_COLUMNS} FROM clips WHERE use_count > 1"
                              " ORDER BY use_count DESC, last_used DESC LIMIT 5").fetchall()
        total_uses = self.db.execute("SELECT COALESCE(SUM(use_count), 0) FROM clips").fetchone()[0]
        return {"per_day": per_day, "apps": apps, "kinds": kinds, "top": [Clip.from_row(r) for r in top],
                "total": self.count(), "uses": total_uses}

    # ---------------------------------------------------------------- backup
    def export_data(self) -> dict:
        import base64
        clips = []
        for row in self.db.execute(f"SELECT {_COLUMNS} FROM clips WHERE secret IS NULL ORDER BY id"):
            c = Clip.from_row(row)
            d = {"kind": c.kind, "text": c.text, "source_app": c.source_app, "created": c.created,
                 "last_used": c.last_used, "use_count": c.use_count, "pinned": c.pinned, "tag": c.tag}
            if c.image:
                d.update(image=base64.b64encode(c.image).decode(), width=c.width, height=c.height)
            clips.append(d)
        snippets = [{"trigger": s.trigger, "name": s.name, "body": s.body} for s in self.snippets()]
        return {"app": "ClipVault", "format": 1, "exported": time.time(), "clips": clips, "snippets": snippets}

    def import_data(self, data: dict) -> tuple[int, int]:
        """Merge a backup in. Returns (clips added, snippets added); duplicates are skipped."""
        import base64
        if not isinstance(data, dict) or data.get("app") != "ClipVault":
            raise ValueError("this is not a ClipVault backup")
        added = 0
        for d in data.get("clips", []):
            when = float(d.get("last_used") or d.get("created") or time.time())
            if d.get("kind") == IMAGE and d.get("image"):
                res = self.add_image(base64.b64decode(d["image"]), int(d.get("width") or 0),
                                     int(d.get("height") or 0), d.get("source_app"), now=when)
                if res and res[1] and d.get("text") and "\n" in d["text"]:
                    self.set_image_text(res[0], d["text"].split("\n", 1)[1])
            else:
                res = self.add_text(d.get("text") or "", d.get("source_app"), now=when)
            if res and res[1]:
                added += 1
                self.db.execute("UPDATE clips SET created = ?, use_count = ?, pinned = ?, tag = ? WHERE id = ?",
                                (float(d.get("created") or when), int(d.get("use_count") or 1),
                                 int(bool(d.get("pinned"))), d.get("tag"), res[0]))
        self.db.commit()
        snips = 0
        for d in data.get("snippets", []):
            try:
                self.add_snippet(d["trigger"], d.get("name", ""), d["body"])
                snips += 1
            except (KeyError, ValueError):
                pass
        return added, snips

    # -------------------------------------------------------------- snippets
    def add_snippet(self, trigger: str, name: str, body: str) -> int:
        trigger = trigger.strip()
        if not trigger or " " in trigger or not body:
            raise ValueError("a snippet needs a shortcut without spaces and some text")
        try:
            cur = self.db.execute("INSERT INTO snippets (trigger, name, body, created) VALUES (?, ?, ?, ?)",
                                  (trigger, name.strip(), body, time.time()))
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"the shortcut {trigger} is already used") from exc
        self.db.commit()
        return cur.lastrowid

    def update_snippet(self, snippet_id: int, trigger: str, name: str, body: str) -> None:
        trigger = trigger.strip()
        if not trigger or " " in trigger or not body:
            raise ValueError("a snippet needs a shortcut without spaces and some text")
        try:
            self.db.execute("UPDATE snippets SET trigger = ?, name = ?, body = ? WHERE id = ?",
                            (trigger, name.strip(), body, snippet_id))
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"the shortcut {trigger} is already used") from exc
        self.db.commit()

    def delete_snippet(self, snippet_id: int) -> None:
        self.db.execute("DELETE FROM snippets WHERE id = ?", (snippet_id,))
        self.db.commit()

    def snippets(self, query: str = "") -> list[Snippet]:
        sql = "SELECT id, trigger, name, body, created, use_count FROM snippets"
        params: list = []
        if query.strip():
            sql += " WHERE trigger LIKE ? OR name LIKE ? OR body LIKE ?"
            q = f"%{query.strip()}%"
            params = [q, q, q]
        sql += " ORDER BY use_count DESC, trigger COLLATE NOCASE"
        return [Snippet(*r) for r in self.db.execute(sql, params)]

    def snippet_used(self, snippet_id: int) -> None:
        self.db.execute("UPDATE snippets SET use_count = use_count + 1 WHERE id = ?", (snippet_id,))
        self.db.commit()

    # ------------------------------------------------------------- link meta
    def link_meta(self, url: str) -> Optional[tuple[Optional[str], Optional[bytes]]]:
        row = self.db.execute("SELECT title, icon FROM link_meta WHERE url = ?", (url,)).fetchone()
        return (row[0], row[1]) if row else None

    def set_link_meta(self, url: str, title: Optional[str], icon: Optional[bytes]) -> None:
        self.db.execute("INSERT OR REPLACE INTO link_meta (url, title, icon, fetched) VALUES (?, ?, ?, ?)",
                        (url, title, icon, time.time()))
        self.db.commit()
