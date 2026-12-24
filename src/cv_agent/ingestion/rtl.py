"""Puts Arabic text from PDFs back into reading order. A PDF stores letters by their place on the
page, so a left-to-right reader returns every Arabic line backwards."""

from __future__ import annotations

import re
import unicodedata

_ARABIC = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-ﻼ]")
_ARABIC_WORD = re.compile(r"[ء-ي]{3,}")
_MARKS = re.compile(r"[ً-ْٰ]")
# English phrases and numbers read left to right even inside an Arabic line.
_LEFT_TO_RIGHT = re.compile(
    r"[A-Za-zÀ-ɏ](?:[^؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-ﻼ\n]*[A-Za-zÀ-ɏ0-9])?"
    r"|\d+(?:[.,:/\-]\d+)*%?"
)


def has_arabic(text: str) -> bool:
    return _ARABIC.search(text) is not None


def without_marks(text: str) -> str:
    return _MARKS.sub("", text)


def is_backwards(text: str) -> bool:
    """Arabic words often start with "ال" and end with "ة", and never start with "ة" or "ى"."""
    forwards = backwards = 0
    for word in _ARABIC_WORD.findall(_plain(text)):
        forwards += word.startswith("ال") + word.endswith(("ة", "ى"))
        backwards += word.endswith("لا") + word.startswith(("ة", "ى"))
    return backwards > forwards


def _plain(text: str) -> str:
    return without_marks(unicodedata.normalize("NFKC", text))


def _reverse_line(line: str) -> str:
    parts: list[str] = []
    end = 0
    for run in _LEFT_TO_RIGHT.finditer(line):
        parts += [*line[end : run.start()], run.group()]
        end = run.end()
    parts += line[end:]
    text = "".join(reversed(parts))
    first = re.search(r"[()]", text)
    if first and first.group() == ")" and text.count("(") == text.count(")"):
        text = text.translate(str.maketrans("()", ")("))
    return text


def reading_order(text: str) -> str:
    """Turns backwards lines round. Vowel marks are dropped: their place among the letters is lost
    on the page, and CVs do not need them."""
    return "\n".join(
        _reverse_line(without_marks(line)) if has_arabic(line) else line
        for line in text.split("\n")
    )
