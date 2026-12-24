"""Finds side-by-side columns on a PDF page, so each column is read on its own."""

from __future__ import annotations

import re
from typing import Any

from cv_agent.ingestion.rtl import has_arabic

GAP = 12  # points of empty space between the columns
MIN_ROWS = 6
_YEAR = re.compile(r"(?:19|20)\d\d|[٠-٩]{4}")

Row = list[dict[str, Any]]


def split_columns(page: Any) -> list[Any]:
    """The parts of the page in reading order: what is above the columns, each column, what is
    below. A page without columns comes back whole."""
    rows = _rows(page.extract_words())
    best: tuple[int, float, list[Row]] | None = None
    for step in range(20, 81):
        x = page.width * step / 100
        for run in _runs(rows, x):
            size = min(_count(run, x, left=True), _count(run, x, left=False))
            if size >= MIN_ROWS and (best is None or size > best[0]) and _is_columns(run, x):
                best = (size, x, run)
    if best is None:
        return [page]

    _, x, run = best
    top = min(w["top"] for w in run[0])
    bottom = max(w["bottom"] for w in run[-1])
    left = _part(page, lambda cx, cy: top <= cy <= bottom and cx < x)
    right = _part(page, lambda cx, cy: top <= cy <= bottom and cx >= x)
    arabic = has_arabic("".join(w["text"] for row in run for w in row))
    columns = [right, left] if arabic else [left, right]
    above = _part(page, lambda cx, cy: cy < top)
    below = _part(page, lambda cx, cy: cy > bottom)
    return [above, *columns, below]


def _rows(words: list[dict[str, Any]]) -> list[Row]:
    rows: list[Row] = []
    for word in sorted(words, key=lambda w: w["top"]):
        if rows and word["top"] - rows[-1][0]["top"] < 3:
            rows[-1].append(word)
        else:
            rows.append([word])
    return rows


def _runs(rows: list[Row], x: float) -> list[list[Row]]:
    """Neighbouring rows that leave the gap at `x` empty."""
    runs: list[list[Row]] = [[]]
    for row in rows:
        if any(w["x0"] < x + GAP / 2 and w["x1"] > x - GAP / 2 for w in row):
            runs.append([])
        else:
            runs[-1].append(row)
    return runs


def _side(row: Row, x: float, *, left: bool) -> str:
    return " ".join(w["text"] for w in row if (w["x0"] < x) == left)


def _count(run: list[Row], x: float, *, left: bool) -> int:
    return sum(1 for row in run if _side(row, x, left=left))


def _is_columns(run: list[Row], x: float) -> bool:
    """Dates lined up beside the jobs they belong to are not a column of their own."""
    for left in (True, False):
        texts = [t for t in (_side(row, x, left=left) for row in run) if t]
        if sum(1 for t in texts if _YEAR.search(t)) > 0.4 * len(texts):
            return False
    return True


def _part(page: Any, keep: Any) -> Any:
    def inside(obj: dict[str, Any]) -> bool:
        return bool(keep((obj["x0"] + obj["x1"]) / 2, (obj["top"] + obj["bottom"]) / 2))

    return page.filter(inside)
