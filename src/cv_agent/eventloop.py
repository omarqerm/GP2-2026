"""psycopg's async mode cannot run on the ProactorEventLoop that Windows uses by default."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Coroutine
from typing import Any

WINDOWS = sys.platform == "win32"


def run[T](main: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(main, loop_factory=asyncio.SelectorEventLoop if WINDOWS else None)
