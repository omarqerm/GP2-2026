from __future__ import annotations

from pathlib import Path

import pytest

from cv_agent.errors import UnsupportedMediaTypeError
from cv_agent.ingestion import extractors, normalize


@pytest.mark.parametrize(
    ("name", "kind", "script"),
    [
        ("cv_en.pdf", "pdf", "latin"),
        ("cv_en.docx", "docx", "latin"),
        ("cv_en.txt", "txt", "latin"),
        ("cv_ar.docx", "docx", "arabic"),
        ("cv_ar.txt", "txt", "arabic"),
    ],
)
def test_sniff_and_extract(fixture_path: Path, name: str, kind: str, script: str) -> None:
    data = (fixture_path / name).read_bytes()
    assert extractors.sniff_kind(data, name, None) == kind
    doc = extractors.extract(data, kind)  # type: ignore[arg-type]
    text = normalize.normalize_text(doc.text)
    assert len(text) > 500
    assert normalize.detect_script(text) == script
    assert normalize.assess_quality(text, page_count=doc.page_count)[0] == "good"


def test_docx_tables_are_included(fixture_path: Path) -> None:
    doc = extractors.extract((fixture_path / "cv_en.docx").read_bytes(), "docx")
    assert "Python | 7" in doc.text


def test_pdf_page_count_and_extractor(fixture_path: Path) -> None:
    doc = extractors.extract((fixture_path / "cv_en.pdf").read_bytes(), "pdf")
    assert doc.page_count == 1 and doc.extractor in {"pdfplumber", "pypdf"}
    assert "Nimbus HR Systems" in doc.text


def test_blank_pdf_is_empty(fixture_path: Path) -> None:
    doc = extractors.extract((fixture_path / "blank.pdf").read_bytes(), "pdf")
    assert normalize.assess_quality(normalize.normalize_text(doc.text))[0] == "empty"


def test_rejects_legacy_doc_and_binary(fixture_path: Path) -> None:
    with pytest.raises(UnsupportedMediaTypeError) as exc:
        extractors.sniff_kind((fixture_path / "legacy.doc").read_bytes(), "legacy.doc", None)
    assert exc.value.code == "legacy_doc_unsupported"
    with pytest.raises(UnsupportedMediaTypeError):
        extractors.sniff_kind((fixture_path / "binary.bin").read_bytes(), "weird.bin", None)


def test_extension_mismatch_is_rejected() -> None:
    with pytest.raises(UnsupportedMediaTypeError) as exc:
        extractors.sniff_kind(b"just some text", "resume.pdf", "application/pdf")
    assert exc.value.code == "corrupt_file"


def test_markdown_by_extension_or_type() -> None:
    assert extractors.sniff_kind(b"# Jane\n- Python", "cv.md", None) == "txt"
    assert extractors.sniff_kind(b"plain", None, "text/plain; charset=utf-8") == "txt"


def test_cp1256_text_is_decoded() -> None:
    data = "مهندس برمجيات".encode("cp1256")
    doc = extractors.extract(data, "txt")
    assert "مهندس" in doc.text and any("cp1256" in n for n in doc.notes)
