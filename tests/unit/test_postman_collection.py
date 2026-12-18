from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COLLECTION = ROOT / "docs" / "postman" / "cv-insight.postman_collection.json"


def test_collection_schemas_match_the_code() -> None:
    import runpy

    built = runpy.run_path(str(ROOT / "scripts" / "make_postman_collection.py"))["collection"]
    saved = json.loads(COLLECTION.read_text(encoding="utf-8"))
    assert saved == json.loads(json.dumps(built)), (
        "docs/postman is out of date: run scripts/make_postman_collection.py"
    )
