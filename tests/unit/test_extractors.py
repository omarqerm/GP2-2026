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
    doc = extractors.extract(fixture_path / name, kind)  # type: ignore[arg-type]
    text = normalize.normalize_text(doc.text)
    assert len(text) > 500
    assert normalize.detect_script(text) == script
    assert normalize.assess_quality(text, page_count=doc.page_count)[0] == "good"


def test_docx_tables_are_included(fixture_path: Path) -> None:
    doc = extractors.extract(fixture_path / "cv_en.docx", "docx")
    assert "Python | 7" in doc.text


def test_pdf_page_count_and_extractor(fixture_path: Path) -> None:
    doc = extractors.extract(fixture_path / "cv_en.pdf", "pdf")
    assert doc.page_count == 1 and doc.extractor == "pdfplumber"
    assert "Nimbus HR Systems" in doc.text


def test_damaged_pdf_is_still_read(fixture_path: Path, tmp_path: Path) -> None:
    data = (fixture_path / "cv_en.pdf").read_bytes()
    damaged = tmp_path / "damaged.pdf"
    damaged.write_bytes(data[: data.rfind(b"xref")])
    doc = extractors.extract(damaged, "pdf")
    assert doc.extractor == "pdfium"
    assert "Nimbus HR Systems" in doc.text


def test_pdf_falls_back_when_text_is_unmapped_glyphs(
    fixture_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(extractors, "_read_pdfplumber", lambda p: ("(cid:3)(cid:17)" * 400, 1))
    monkeypatch.setattr(
        extractors,
        "_PDF_READERS",
        (("pdfplumber", extractors._read_pdfplumber), *extractors._PDF_READERS[1:]),
    )
    doc = extractors.extract(fixture_path / "cv_en.pdf", "pdf")
    assert doc.extractor == "pdfium" and "(cid:" not in doc.text


def test_blank_pdf_is_empty(fixture_path: Path) -> None:
    doc = extractors.extract(fixture_path / "blank.pdf", "pdf")
    assert normalize.assess_quality(normalize.normalize_text(doc.text))[0] == "empty"


def test_doc_is_recognised_and_other_ole_files_rejected(fixture_path: Path) -> None:
    data = (fixture_path / "legacy.doc").read_bytes()
    assert extractors.sniff_kind(data, "legacy.doc", None) == "doc"
    assert extractors.sniff_kind(data, None, "application/msword") == "doc"
    with pytest.raises(UnsupportedMediaTypeError):
        extractors.sniff_kind(data, "sheet.xls", None)
    with pytest.raises(UnsupportedMediaTypeError):
        extractors.sniff_kind((fixture_path / "binary.bin").read_bytes(), "weird.bin", None)


def test_extension_mismatch_is_rejected() -> None:
    with pytest.raises(UnsupportedMediaTypeError) as exc:
        extractors.sniff_kind(b"just some text", "resume.pdf", "application/pdf")
    assert exc.value.code == "corrupt_file"


def test_markdown_by_extension_or_type() -> None:
    assert extractors.sniff_kind(b"# Jane\n- Python", "cv.md", None) == "txt"
    assert extractors.sniff_kind(b"plain", None, "text/plain; charset=utf-8") == "txt"


def test_cp1256_text_is_decoded(tmp_path: Path) -> None:
    path = tmp_path / "cv.txt"
    path.write_bytes("مهندس برمجيات".encode("cp1256"))
    doc = extractors.extract(path, "txt")
    assert "مهندس" in doc.text and any("cp1256" in n for n in doc.notes)


def test_doc_without_libreoffice_is_rejected(fixture_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(extractors, "find_soffice", lambda configured=None: None)
    with pytest.raises(UnsupportedMediaTypeError) as exc:
        extractors.extract(fixture_path / "cv_en.doc", "doc")
    assert exc.value.code == "legacy_doc_unsupported"


@pytest.mark.skipif(extractors.find_soffice() is None, reason="LibreOffice not installed")
def test_doc_is_converted_with_libreoffice(fixture_path: Path, tmp_path: Path) -> None:
    path = tmp_path / "cv.doc"
    path.write_bytes((fixture_path / "cv_en.doc").read_bytes())
    doc = extractors.extract(path, "doc")
    assert doc.kind == "doc" and "Nimbus HR Systems" in doc.text


def _image_only_pdf(source: Path, target: Path) -> Path:
    import pypdfium2

    pdf = pypdfium2.PdfDocument(source)
    pdf[0].render(scale=2).to_pil().convert("RGB").save(target, "PDF", resolution=144)
    pdf.close()
    return target


def test_scanned_pdf_without_tesseract_stays_empty(
    fixture_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(extractors, "find_tesseract", lambda configured=None: None)
    scan = _image_only_pdf(fixture_path / "cv_en.pdf", tmp_path / "scan.pdf")
    doc = extractors.extract(scan, "pdf")
    assert normalize.assess_quality(normalize.normalize_text(doc.text))[0] == "empty"


@pytest.mark.skipif(extractors.find_tesseract() is None, reason="Tesseract not installed")
def test_scanned_pdf_is_read_with_ocr(fixture_path: Path, tmp_path: Path) -> None:
    scan = _image_only_pdf(fixture_path / "cv_en.pdf", tmp_path / "scan.pdf")
    doc = extractors.extract(scan, "pdf")
    assert doc.extractor == "tesseract" and "Nimbus HR Systems" in doc.text
    assert any("OCR" in n for n in doc.notes)


@pytest.mark.skipif(extractors.find_tesseract() is None, reason="Tesseract not installed")
def test_scanned_arabic_pdf_is_read_with_ocr(fixture_path: Path) -> None:
    doc = extractors.extract(fixture_path / "cv_ar_scan.pdf", "pdf")
    text = normalize.normalize_text(doc.text)
    assert doc.extractor == "tesseract" and "مهندس برمجيات" in text
    assert normalize.detect_script(text) in {"arabic", "mixed"}


def _pdf(path: Path, rows: list[tuple[str, str]], x: int = 230) -> Path:
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path))
    c.drawString(40, 800, "Lina Haddad, backend developer in Amman with ten years of experience")
    for i, (left, right) in enumerate(rows):
        c.drawString(40, 770 - i * 18, left)
        c.drawString(x, 770 - i * 18, right)
    c.save()
    return path


def test_pdf_columns_are_read_one_after_the_other(tmp_path: Path) -> None:
    rows = [(f"Skill number {i}", f"Built payment service {i} for three banks") for i in range(9)]
    text = extractors.extract(_pdf(tmp_path / "two.pdf", rows), "pdf").text
    lines = text.splitlines()
    assert lines[0].startswith("Lina Haddad")
    assert lines[1:10] == [left for left, _ in rows]
    assert lines[10:] == [right for _, right in rows]


def test_pdf_dates_stay_beside_their_jobs(tmp_path: Path) -> None:
    rows = [(f"Developer at company {i}", f"201{i} - 202{i}") for i in range(9)]
    text = extractors.extract(_pdf(tmp_path / "dates.pdf", rows, x=450), "pdf").text
    assert "Developer at company 3 2013 - 2023" in text


def test_docx_text_boxes_are_read_once(tmp_path: Path) -> None:
    from docx import Document
    from docx.oxml import parse_xml

    ns = (
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
    )
    box = "<w:txbxContent><w:p><w:r><w:t>Kubernetes</w:t></w:r></w:p></w:txbxContent>"
    doc = Document()
    doc.add_paragraph("Lina Haddad")._p.append(
        parse_xml(
            f"<w:r {ns}><mc:AlternateContent><mc:Choice Requires='wps'>{box}</mc:Choice>"
            f"<mc:Fallback>{box}</mc:Fallback></mc:AlternateContent></w:r>"
        )
    )
    path = tmp_path / "box.docx"
    doc.save(str(path))
    assert extractors.extract(path, "docx").text.split() == ["Lina", "Haddad", "Kubernetes"]
