import shutil
from pathlib import Path

import pytest

from ragmoss.parsing import parse_file
from ragmoss.service import RagService


def test_parse_txt(tmp_path: Path):
    path = tmp_path / "notes.txt"
    path.write_text("# Title\n\nHello world.", encoding="utf-8")
    assert parse_file(path, max_doc_bytes=1024) == [(None, "# Title\n\nHello world.")]


def test_parse_pdf_keeps_page_numbers(tmp_path: Path):
    import pymupdf

    path = tmp_path / "doc.pdf"
    doc = pymupdf.Document()
    for text in ["First page", "Second page"]:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    doc.save(path)
    doc.close()
    assert parse_file(path, max_doc_bytes=1024 * 1024) == [(1, "First page"), (2, "Second page")]


def test_parse_rejects_oversize_and_unknown(tmp_path: Path):
    path = tmp_path / "big.txt"
    path.write_text("x" * 100, encoding="utf-8")
    from ragmoss.errors import ValidationError

    with pytest.raises(ValidationError):
        parse_file(path, max_doc_bytes=10)
    with pytest.raises(ValidationError):
        parse_file(tmp_path / "x.xyz", max_doc_bytes=1000)


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc not installed")
def test_parse_docx_via_pandoc(tmp_path: Path):
    md = tmp_path / "note.md"
    md.write_text("# From Markdown\n\nBody text.", encoding="utf-8")
    docx = tmp_path / "note.docx"
    import subprocess

    subprocess.run(["pandoc", str(md), "-o", str(docx)], check=True, capture_output=True)
    pages = parse_file(docx, max_doc_bytes=1024 * 1024)
    assert pages and "Body text" in pages[0][1]


async def test_ingest_txt_and_pdf_pages(service: RagService, alice, tmp_path: Path):
    txt = tmp_path / "a.txt"
    txt.write_text("Ingested plain text", encoding="utf-8")
    result = await service.ingest_file(user=alice, path=txt, space="notes")
    assert result.chunks == 1
    doc = service.get_document(user=alice, doc_id=result.doc_id)
    assert doc["chunks"][0]["page"] is None

    import pymupdf

    pdf = tmp_path / "b.pdf"
    document = pymupdf.Document()
    page = document.new_page()
    page.insert_text((72, 72), "PDF page one")
    document.save(pdf)
    document.close()
    result = await service.ingest_file(user=alice, path=pdf, space="notes")
    doc = service.get_document(user=alice, doc_id=result.doc_id)
    assert doc["chunks"][0]["page"] == 1
