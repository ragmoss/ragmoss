from agentic_rag.chunking import chunk_text
from agentic_rag.hashing import content_hash, normalize_text


def test_heading_path_is_context_not_content():
    chunks = chunk_text(
        "# Alpha\n\nFirst paragraph.\n\n## Beta\n\nSecond paragraph.", chunk_chars=800
    )
    assert chunks[0].heading_path == ("Alpha",)
    assert chunks[0].text == "First paragraph."
    assert chunks[1].heading_path == ("Alpha", "Beta")
    assert "Second paragraph." in chunks[1].embed_text


def test_chunk_respects_size():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 20 for i in range(10))
    chunks = chunk_text(text, chunk_chars=120, overlap_chars=20)
    assert len(chunks) > 1
    assert all(len(c.text) <= 120 + 20 for c in chunks)


def test_hash_ignores_line_endings_and_trailing_whitespace():
    assert content_hash("hello\r\nworld  \n") == content_hash("hello\nworld")
    assert normalize_text("a\r\nb") == "a\nb"
