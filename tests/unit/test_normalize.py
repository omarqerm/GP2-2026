from __future__ import annotations

from cv_agent.ingestion import normalize


def test_normalize_collapses_whitespace_and_bullets() -> None:
    raw = "Name\r\n\r\n\r\n\r\n• Built things fast \n\t● Led  team\x00\n"
    out = normalize.normalize_text(raw)
    assert out == "Name\n\n- Built things fast\n- Led team"


def test_detect_script() -> None:
    assert normalize.detect_script("Software engineer with Python") == "latin"
    assert normalize.detect_script("مهندس برمجيات بخبرة سبع سنوات") == "arabic"
    assert normalize.detect_script("مهندس Python FastAPI Docker برمجيات") == "mixed"
    assert normalize.detect_script("1234 ---") == "unknown"


def test_quality_empty_and_low() -> None:
    assert normalize.assess_quality("")[0] == "empty"
    assert normalize.assess_quality("short")[0] == "empty"
    quality, notes = normalize.assess_quality("word " * 20)
    assert quality == "low" and any("short" in n for n in notes)
    good, notes = normalize.assess_quality("engineer built services for customers " * 30)
    assert good == "good" and notes == []


def test_truncate_prefers_line_break() -> None:
    text = "\n".join(f"line {i} with some words" for i in range(100))
    cut, truncated = normalize.truncate(text, 500)
    assert truncated and len(cut) <= 500 and cut.endswith("words")
    same, flag = normalize.truncate("abc", 10)
    assert same == "abc" and flag is False


def test_sha_is_stable() -> None:
    assert normalize.sha256_text("a") == normalize.sha256_text("a")
    assert normalize.sha256_text("a") != normalize.sha256_text("b")
