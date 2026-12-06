"""A small, language-agnostic code tokenizer for colouring code previews."""

from __future__ import annotations

import re

KEYWORDS = set("""
and as assert async await break case catch class const continue def default del delete do elif else enum
except export extends false final finally fn for foreach from func function go if impl import in interface
is lambda let match mod module mut new nil none not null or package pass private protected pub public raise
return self static struct super switch this throw throws trait true try type typeof use using var void
while with yield select insert update delete where join left right inner outer group order by having limit
values into set create table drop alter echo fi then esac done local
""".split())

_TOKEN = re.compile(r"""
    (?P<comment>\#[^\n]*|//[^\n]*|/\*.*?\*/|--\s[^\n]*)
  | (?P<string>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)
  | (?P<number>\b(?:0x[0-9a-fA-F]+|\d+(?:\.\d+)?(?:e[+-]?\d+)?)\b)
  | (?P<word>[A-Za-z_][A-Za-z0-9_]*)(?P<call>\s*\()?
""", re.S | re.X)


def tokenize(text: str) -> list[tuple[int, int, str]]:
    """[(start, length, kind)] with kind in comment, string, number, keyword, function."""
    out = []
    for m in _TOKEN.finditer(text):
        kind = m.lastgroup
        if m.group("comment") is not None:
            out.append((m.start(), m.end() - m.start(), "comment"))
        elif m.group("string") is not None:
            out.append((m.start(), m.end() - m.start(), "string"))
        elif m.group("number") is not None:
            out.append((m.start(), m.end() - m.start(), "number"))
        elif m.group("word") is not None:
            word = m.group("word")
            if word.lower() in KEYWORDS:
                out.append((m.start("word"), len(word), "keyword"))
            elif m.group("call"):
                out.append((m.start("word"), len(word), "function"))
        del kind
    return out
