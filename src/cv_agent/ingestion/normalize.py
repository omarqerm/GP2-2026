from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Literal

Script = Literal["latin", "arabic", "mixed", "unknown"]
Quality = Literal["good", "low", "empty"]

_ARABIC = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")
_LATIN = re.compile(r"[A-Za-zÀ-ɏ]")
_BULLETS = re.compile(r"^[ \t]*[•●▪◦‣⁃·∙]+[ \t]*", re.M)
_WS = re.compile(r"[ \t ​‌‍﻿]+")
_DIRECTION_MARKS = re.compile(r"[\u200e\u200f\u061c\u202a-\u202e\u2066-\u2069]")
_NL = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _DIRECTION_MARKS.sub("", text)
    text = _BULLETS.sub("- ", text)
    text = _WS.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _NL.sub("\n\n", text)
    return text.strip()


def detect_script(text: str) -> Script:
    arabic = len(_ARABIC.findall(text))
    latin = len(_LATIN.findall(text))
    total = arabic + latin
    if total == 0:
        return "unknown"
    ratio = arabic / total
    if ratio >= 0.7:
        return "arabic"
    if ratio <= 0.15:
        return "latin"
    return "mixed"


def main_language(text: str) -> Literal["en", "ar"]:
    """The language most of the letters are in. Arabic CVs often list tools in English."""
    return "ar" if len(_ARABIC.findall(text)) > len(_LATIN.findall(text)) else "en"


def assess_quality(text: str, *, page_count: int | None = None) -> tuple[Quality, list[str]]:
    notes: list[str] = []
    stripped = text.strip()
    if len(stripped) < 30:
        return "empty", ["no extractable text (scanned image or empty document)"]
    words = stripped.split()
    if len(words) < 60:
        notes.append(f"very short text ({len(words)} words)")
    avg_len = sum(len(w) for w in words) / max(len(words), 1)
    if avg_len > 14:
        notes.append("unusually long tokens; extraction may have dropped spaces")
    letters = sum(1 for ch in stripped if ch.isalpha())
    if letters / len(stripped) < 0.45:
        notes.append("low letter ratio; text may be garbled or table-heavy")
    if detect_script(stripped) == "arabic":
        singles = sum(1 for w in words if len(w) == 1 and _ARABIC.match(w))
        if singles / len(words) > 0.25:
            notes.append("many isolated Arabic letters; PDF text layer likely unshaped or reversed")
    if page_count and page_count > 0 and len(stripped) / page_count < 200:
        notes.append("little text per page; document may be mostly images")
    return ("low" if notes else "good"), notes


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def truncate(text: str, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    cut = text[:max_chars]
    last_break = cut.rfind("\n")
    if last_break > max_chars * 0.8:
        cut = cut[:last_break]
    return cut.rstrip(), True
