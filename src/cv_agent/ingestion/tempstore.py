from __future__ import annotations

import logging
import os
import shutil
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

log = logging.getLogger(__name__)

PREFIX = "cv-"


def base_dir(configured: str | None = None) -> Path:
    path = Path(configured) if configured else Path(tempfile.gettempdir()) / "cv-agent-uploads"
    path.mkdir(parents=True, exist_ok=True)
    with suppress(OSError):
        os.chmod(path, 0o700)
    return path


@contextmanager
def temporary_upload(data: bytes, suffix: str, configured_dir: str | None = None) -> Iterator[Path]:
    """Write an upload to a private temporary folder and remove the folder when done."""
    folder = Path(tempfile.mkdtemp(prefix=PREFIX, dir=base_dir(configured_dir)))
    path = folder / f"upload{suffix}"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        yield path
    finally:
        _remove(folder)


def sweep(configured_dir: str | None = None, *, older_than_s: int = 3600) -> int:
    """Remove upload folders left behind by a crash."""
    root = base_dir(configured_dir)
    cutoff = time.time() - older_than_s
    removed = 0
    for entry in root.glob(f"{PREFIX}*"):
        try:
            if entry.is_dir() and entry.stat().st_mtime < cutoff:
                _remove(entry)
                removed += 1
        except OSError:
            continue
    return removed


def _remove(folder: Path) -> None:
    for attempt in range(3):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
        time.sleep(0.1 * (attempt + 1))
    log.warning("could not delete a temporary upload folder", extra={"folder": str(folder)})
