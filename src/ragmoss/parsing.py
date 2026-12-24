"""File parsing for the ``ingest`` CLI and the ``rag_upload_file`` MCP tool.

Supported types: ``.txt`` / ``.md`` (direct), ``.pdf`` (PyMuPDF,
one page per chunk source, with page numbers), and
``.docx`` / ``.odt`` / ``.html`` / ``.epub`` via pandoc.
PDF is never parsed through pandoc: it is an output format there.
"""

from __future__ import annotations

import shutil
import subprocess  # nosec B404
import tempfile
from pathlib import Path

from .errors import RagError, ValidationError

_PANDOC_EXTENSIONS = {".docx", ".odt", ".html", ".htm", ".epub"}


def _parse_pdf(data: bytes) -> list[tuple[int | None, str]]:
    """Parse Pdf."""
    import pymupdf  # local import: only needed for PDF ingestion

    pages: list[tuple[int | None, str]] = []
    with pymupdf.open(stream=data, filetype="pdf") as document:
        for number, page in enumerate(document, start=1):
            text = page.get_text().strip()
            if text:
                pages.append((number, text))
    if not pages:
        raise ValidationError("no text extracted from PDF")
    return pages


def _parse_pandoc(data: bytes, suffix: str) -> list[tuple[int | None, str]]:
    """Parse Pandoc."""
    if shutil.which("pandoc") is None:
        raise RagError("pandoc is required to ingest this file type but was not found")
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as handle:
        handle.write(data)
        handle.flush()
        try:
            result = subprocess.run(  # nosec B603 B607
                ["pandoc", handle.name, "-t", "plain"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RagError("pandoc timed out parsing file") from exc
    if result.returncode != 0:
        raise RagError(f"pandoc failed parsing file: {result.stderr.strip()[:200]}")
    text = result.stdout.strip()
    if not text:
        raise ValidationError("no text extracted from file")
    return [(None, text)]


def parse_bytes(filename: str, data: bytes, *, max_doc_bytes: int) -> list[tuple[int | None, str]]:
    """Parse *data* (from *filename*) into ``(page, text)`` pages. Page is
    ``None`` for formats without pagination (text, markdown, pandoc output)."""
    if len(data) > max_doc_bytes:
        raise ValidationError(f"file exceeds max_doc_bytes ({max_doc_bytes})")
    if not data:
        raise ValidationError("file is empty")
    suffix = Path(filename).suffix.lower()
    if suffix in {".txt", ".md", ".markdown"}:
        text = data.decode("utf-8", errors="replace").strip()
        if not text:
            raise ValidationError("file is empty")
        return [(None, text)]
    if suffix == ".pdf":
        return _parse_pdf(data)
    if suffix in _PANDOC_EXTENSIONS:
        return _parse_pandoc(data, suffix)
    raise ValidationError(
        f"unsupported file type {suffix!r}: use .txt, .md, .pdf, .docx, .odt, .html, .epub"
    )


def parse_file(path: Path, *, max_doc_bytes: int) -> list[tuple[int | None, str]]:
    """Parse *path* (CLI wrapper over :func:`parse_bytes`)."""
    if not path.is_file():
        raise ValidationError(f"file not found: {path}")
    if path.stat().st_size > max_doc_bytes:
        raise ValidationError(f"file exceeds max_doc_bytes ({max_doc_bytes})")
    return parse_bytes(path.name, path.read_bytes(), max_doc_bytes=max_doc_bytes)
