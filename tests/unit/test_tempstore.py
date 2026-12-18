from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from cv_agent.ingestion import tempstore


def test_file_exists_only_inside_the_block(tmp_path: Path) -> None:
    with tempstore.temporary_upload(b"hello", ".txt", str(tmp_path)) as path:
        assert path.read_bytes() == b"hello"
        if os.name != "nt":
            assert path.stat().st_mode & 0o777 == 0o600
    assert not path.exists() and list(tmp_path.iterdir()) == []


def test_file_is_deleted_when_reading_fails(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError), tempstore.temporary_upload(b"x", ".pdf", str(tmp_path)):
        raise RuntimeError("extraction failed")
    assert list(tmp_path.iterdir()) == []


def test_sweep_removes_only_old_leftovers(tmp_path: Path) -> None:
    old = tmp_path / "cv-old"
    old.mkdir()
    (old / "upload.pdf").write_bytes(b"x")
    past = time.time() - 7200
    os.utime(old, (past, past))
    fresh = tmp_path / "cv-fresh"
    fresh.mkdir()
    assert tempstore.sweep(str(tmp_path)) == 1
    assert not old.exists() and fresh.exists()
