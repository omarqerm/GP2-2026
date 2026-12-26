"""psycopg cannot use Windows' default event loop."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Coroutine
from typing import Any

WINDOWS = sys.platform == "win32"


def run[T](main: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(main, loop_factory=asyncio.SelectorEventLoop if WINDOWS else None)
