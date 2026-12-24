"""File parsing for the ``ingest`` CLI (not MCP).

Supported types: ``.txt`` / ``.md`` (direct), ``.pdf`` (PyMuPDF,
one page per chunk source, with page numbers), and
``.docx`` / ``.odt`` / ``.html`` / ``.epub`` via pandoc.
PDF is never parsed through pandoc: it is an output format there.
"""

from __future__ import annotations

import shutil
import subprocess  # nosec B404
from pathlib import Path

from .errors import RagError, ValidationError

_PANDOC_EXTENSIONS = {".docx", ".odt", ".html", ".htm", ".epub"}


def _read_text(path: Path) -> str:
    """Read Text."""
    return path.read_bytes().decode("utf-8", errors="replace")


def _parse_pdf(path: Path) -> list[tuple[int | None, str]]:
    """Parse Pdf."""
    import pymupdf  # local import: only needed for PDF ingestion

    pages: list[tuple[int | None, str]] = []
    with pymupdf.open(path) as document:
        for number, page in enumerate(document, start=1):
            text = page.get_text().strip()
            if text:
                pages.append((number, text))
    if not pages:
        raise ValidationError(f"no text extracted from PDF: {path}")
    return pages


def _parse_pandoc(path: Path) -> list[tuple[int | None, str]]:
    """Parse Pandoc."""
    if shutil.which("pandoc") is None:
        raise RagError("pandoc is required to ingest this file type but was not found")
    try:
        result = subprocess.run(  # nosec B603 B607
            
            ["pandoc", str(path), "-t", "plain"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RagError(f"pandoc timed out parsing {path}") from exc
    if result.returncode != 0:
        raise RagError(f"pandoc failed parsing {path}: {result.stderr.strip()[:200]}")
    text = result.stdout.strip()
    if not text:
        raise ValidationError(f"no text extracted from: {path}")
    return [(None, text)]


def parse_file(path: Path, *, max_doc_bytes: int) -> list[tuple[int | None, str]]:
    """Parse *path* into ``(page, text)`` pages. Page is ``None`` for
    formats without pagination (text, markdown, pandoc output)."""
    if not path.is_file():
        raise ValidationError(f"file not found: {path}")
    if path.stat().st_size > max_doc_bytes:
        raise ValidationError(f"file exceeds max_doc_bytes ({max_doc_bytes})")
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".markdown"}:
        text = _read_text(path).strip()
        if not text:
            raise ValidationError(f"file is empty: {path}")
        return [(None, text)]
    if suffix == ".pdf":
        return _parse_pdf(path)
    if suffix in _PANDOC_EXTENSIONS:
        return _parse_pandoc(path)
    raise ValidationError(
        f"unsupported file type {suffix!r}: use .txt, .md, .pdf, .docx, .odt, .html, .epub"
    )
