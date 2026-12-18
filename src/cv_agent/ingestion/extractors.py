"""File type sniffing and text extraction for PDF, DOC, DOCX and plain text. Synchronous by
design; callers run it in a worker thread on a file in the temporary upload folder."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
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
    import pdfplumber

    notes: list[str] = []
    pages_text: list[str] = []
    page_count: int | None = None
    try:
        with pdfplumber.open(path) as pdf:
            page_count = len(pdf.pages)
            if page_count > MAX_PDF_PAGES:
                notes.append(f"only the first {MAX_PDF_PAGES} of {page_count} pages were read")
            for page in pdf.pages[:MAX_PDF_PAGES]:
                pages_text.append(page.extract_text() or "")
        text = "\n\n".join(pages_text)
        extractor = "pdfplumber"
    except Exception as exc:
        log.info("pdfplumber failed, falling back to pypdf", extra={"error": str(exc)[:200]})
        text, extractor = "", "pdfplumber-failed"

    if len(text.strip()) < 50:
        try:
            from pypdf import PdfReader

            reader = PdfReader(path)
            page_count = page_count or len(reader.pages)
            alt = "\n\n".join((p.extract_text() or "") for p in reader.pages[:MAX_PDF_PAGES])
            if len(alt.strip()) > len(text.strip()):
                text, extractor = alt, "pypdf"
        except Exception as exc:
            notes.append(f"pypdf fallback failed: {type(exc).__name__}")
    return ExtractedDocument(
        text=text, kind="pdf", page_count=page_count, extractor=extractor, notes=notes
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
