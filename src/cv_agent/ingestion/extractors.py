"""File type sniffing and text extraction for PDF, DOC, DOCX and plain text. Synchronous by
design; callers run it in a worker thread on a file in the temporary upload folder."""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from cv_agent.errors import UnsupportedMediaTypeError

log = logging.getLogger(__name__)

Kind = Literal["pdf", "doc", "docx", "txt"]

CANONICAL_TYPES: dict[Kind, str] = {
    "pdf": "application/pdf",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
}
_EXT_TO_KIND: dict[str, Kind] = {
    ".pdf": "pdf",
    ".doc": "doc",
    ".docx": "docx",
    ".txt": "txt",
    ".md": "txt",
    ".markdown": "txt",
    ".text": "txt",
}
MAX_PDF_PAGES = 30
CONVERT_TIMEOUT_S = 40
_WINDOWS_SOFFICE = (
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
)
_TEXT_ENCODINGS = ("utf-8-sig", "utf-8", "cp1256", "latin-1")


@dataclass
class ExtractedDocument:
    text: str
    kind: Kind
    page_count: int | None = None
    extractor: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def content_type(self) -> str:
        return CANONICAL_TYPES[self.kind]


def sniff_kind(data: bytes, filename: str | None = None, declared_type: str | None = None) -> Kind:
    """Decide the file kind from magic bytes first, then extension, then declared type."""
    head = data[:8]
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if filename and "." in filename else ""
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        declared = (declared_type or "").split(";")[0].strip()
        if ext == ".doc" or declared == "application/msword":
            return "doc"
        raise UnsupportedMediaTypeError(
            "Unsupported file type; upload a PDF, DOC or DOCX file",
            code="unsupported_media_type",
        )
    if head.startswith(b"PK\x03\x04"):
        if b"word/document.xml" in data:
            return "docx"
        raise UnsupportedMediaTypeError(
            "ZIP container is not a Word document", code="unsupported_media_type"
        )

    if ext in (".pdf", ".doc", ".docx"):
        raise UnsupportedMediaTypeError(
            f"File does not look like a valid {ext[1:].upper()} document", code="corrupt_file"
        )
    if _looks_like_text(data):
        return "txt"
    if ext in _EXT_TO_KIND:
        return _EXT_TO_KIND[ext]
    if declared_type and declared_type.split(";")[0].strip() in ("text/plain", "text/markdown"):
        return "txt"
    raise UnsupportedMediaTypeError(
        "Unsupported file type; upload a PDF, DOC or DOCX file",
        code="unsupported_media_type",
        details={"declared_type": declared_type, "filename": filename},
    )


def _looks_like_text(data: bytes) -> bool:
    sample = data[:65536]
    if not sample:
        return False
    if b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError:
        # may still be a legacy single-byte encoding; accept if mostly printable
        printable = sum(1 for b in sample if b >= 32 or b in (9, 10, 13))
        return printable / len(sample) > 0.97
    return True


def find_soffice(configured: str | None = None) -> str | None:
    if configured:
        return configured if Path(configured).is_file() else shutil.which(configured)
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    if os.name == "nt":
        for candidate in _WINDOWS_SOFFICE:
            if Path(candidate).is_file():
                return candidate
    return None


def extract(path: Path, kind: Kind, *, soffice: str | None = None) -> ExtractedDocument:
    if kind == "pdf":
        return _extract_pdf(path)
    if kind == "doc":
        return _extract_doc(path, soffice)
    if kind == "docx":
        return _extract_docx(path)
    return _extract_txt(path.read_bytes())


def _extract_doc(path: Path, soffice: str | None) -> ExtractedDocument:
    binary = find_soffice(soffice)
    if binary is None:
        raise UnsupportedMediaTypeError(
            "Reading .doc files needs LibreOffice on the server; "
            "install it or upload a .docx or PDF",
            code="legacy_doc_unsupported",
        )
    out_dir = path.parent
    with tempfile.TemporaryDirectory(prefix="lo-profile-", dir=out_dir) as profile:
        subprocess.run(
            [
                binary,
                f"-env:UserInstallation={Path(profile).as_uri()}",
                "--headless",
                "--norestore",
                "--convert-to",
                "docx",
                "--outdir",
                str(out_dir),
                str(path),
            ],
            check=True,
            capture_output=True,
            timeout=CONVERT_TIMEOUT_S,
        )
    converted = out_dir / f"{path.stem}.docx"
    if not converted.is_file():
        raise ValueError("LibreOffice did not produce a .docx file")
    doc = _extract_docx(converted)
    return ExtractedDocument(
        text=doc.text, kind="doc", extractor="libreoffice+python-docx", notes=doc.notes
    )


def _extract_pdf(path: Path) -> ExtractedDocument:
    notes: list[str] = []
    page_count: int | None = None
    best_text, best_score, extractor = "", 0, "none"
    for name, reader in _PDF_READERS:
        try:
            text, pages = reader(path)
        except Exception as exc:
            log.info("pdf reader failed", extra={"reader": name, "error": str(exc)[:200]})
            notes.append(f"{name} failed: {type(exc).__name__}")
            continue
        page_count = page_count or pages
        score = _pdf_text_score(text)
        if score > best_score:
            best_text, best_score, extractor = text, score, name
        if best_score >= _GOOD_CHARS_PER_PAGE * min(pages or 1, MAX_PDF_PAGES):
            break
    if page_count and page_count > MAX_PDF_PAGES:
        notes.append(f"only the first {MAX_PDF_PAGES} of {page_count} pages were read")
    return ExtractedDocument(
        text=_CID.sub("", best_text),
        kind="pdf",
        page_count=page_count,
        extractor=extractor,
        notes=notes,
    )


_CID = re.compile(r"\(cid:\d+\)")
_GOOD_CHARS_PER_PAGE = 200


def _pdf_text_score(text: str) -> int:
    return sum(1 for ch in _CID.sub("", text) if ch.isalnum())


def _read_pdfplumber(path: Path) -> tuple[str, int]:
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        pages = [_page_text(p.extract_text) for p in pdf.pages[:MAX_PDF_PAGES]]
        return "\n\n".join(pages), len(pdf.pages)


def _read_pdfium(path: Path) -> tuple[str, int]:
    import pypdfium2

    pdf = pypdfium2.PdfDocument(path)
    try:
        pages: list[str] = []
        for i in range(min(len(pdf), MAX_PDF_PAGES)):
            page = pdf[i]
            textpage = page.get_textpage()
            pages.append(_page_text(textpage.get_text_bounded))
            textpage.close()
            page.close()
        return "\n\n".join(pages).replace("\r\n", "\n"), len(pdf)
    finally:
        pdf.close()


def _read_pypdf(path: Path) -> tuple[str, int]:
    from pypdf import PdfReader

    reader = PdfReader(path)
    if reader.is_encrypted:
        reader.decrypt("")
    pages = [_page_text(p.extract_text) for p in reader.pages[:MAX_PDF_PAGES]]
    return "\n\n".join(pages), len(reader.pages)


def _page_text(read: Callable[[], str | None]) -> str:
    try:
        return read() or ""
    except Exception as exc:
        log.info("pdf page skipped", extra={"error": str(exc)[:200]})
        return ""


_PDF_READERS: tuple[tuple[str, Callable[[Path], tuple[str, int]]], ...] = (
    ("pdfplumber", _read_pdfplumber),
    ("pdfium", _read_pdfium),
    ("pypdf", _read_pypdf),
)


def _extract_docx(path: Path) -> ExtractedDocument:
    from docx import Document
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(str(path))
    parts: list[str] = []
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            parts.append(Paragraph(child, doc).text)
        elif child.tag == qn("w:tbl"):
            table = Table(child, doc)
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells]
                seen: list[str] = []
                for c in cells:
                    if c and (not seen or seen[-1] != c):
                        seen.append(c)
                if seen:
                    parts.append(" | ".join(seen))
    for section in doc.sections:
        try:
            header = "\n".join(p.text for p in section.header.paragraphs if p.text.strip())
            if header:
                parts.insert(0, header)
        except Exception:
            pass
    return ExtractedDocument(text="\n".join(parts), kind="docx", extractor="python-docx")


def _extract_txt(data: bytes) -> ExtractedDocument:
    notes: list[str] = []
    text = ""
    for enc in _TEXT_ENCODINGS:
        try:
            text = data.decode(enc)
            if enc not in ("utf-8", "utf-8-sig"):
                notes.append(f"decoded as {enc}")
            break
        except UnicodeDecodeError:
            continue
    return ExtractedDocument(text=text, kind="txt", extractor="text", notes=notes)
