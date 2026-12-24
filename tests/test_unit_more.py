import pytest

from ragmoss.chunking import chunk_text
from ragmoss.config import Settings
from ragmoss.errors import ValidationError
from ragmoss.filestorage import FileStorage, raw_hash
from ragmoss.hashing import content_hash, normalize_text
from ragmoss.parsing import parse_bytes
from ragmoss.passwords import hash_password, verify_password
from ragmoss.qdrant_store import visibility_filter


def test_chunk_text_respects_heading_and_overlap():
    text = "# Title\n\n" + " ".join(f"word{i}" for i in range(200))
    chunks = chunk_text(text, chunk_chars=100, overlap_chars=10)
    assert chunks
    assert all(len(c.text) <= 100 + 20 for c in chunks)
    assert chunks[0].heading_path == ("Title",)


def test_chunk_text_hard_splits_long_words():
    chunks = chunk_text("x" * 500, chunk_chars=100, overlap_chars=0)
    assert len(chunks) == 5
    assert all(len(c.text) <= 100 for c in chunks)


def test_hashing_is_stable_and_normalizes():
    assert content_hash("Hello\nworld") == content_hash("Hello\nworld  ")
    assert normalize_text("a\r\nb") == "a\nb"


def test_password_hash_roundtrip():
    hashed = hash_password("secret123")
    assert hashed != "secret123"
    assert verify_password("secret123", hashed)
    assert not verify_password("wrong", hashed)


def test_parse_bytes_rejects_unknown_and_oversize():
    with pytest.raises(ValidationError):
        parse_bytes("x.exe", b"data", max_doc_bytes=100)
    with pytest.raises(ValidationError):
        parse_bytes("x.txt", b"data", max_doc_bytes=2)
    with pytest.raises(ValidationError):
        parse_bytes("x.txt", b"", max_doc_bytes=100)


def test_filestorage_disabled_without_dir(tmp_path):
    settings = Settings(
        qdrant_url="http://qdrant:6333",
        embedding_url="http://embedding:8001",
        embedding_model="m",
        embedding_dim=8,
        db_path=tmp_path / "rag.db",
    )
    assert not FileStorage(settings).enabled


def test_filestorage_encrypts_when_key_present(tmp_path):
    from cryptography.fernet import Fernet
    from pydantic import SecretStr

    settings = Settings(
        qdrant_url="http://qdrant:6333",
        embedding_url="http://embedding:8001",
        embedding_model="m",
        embedding_dim=8,
        db_path=tmp_path / "rag.db",
        file_storage_dir=tmp_path / "files",
        storage_key=SecretStr(Fernet.generate_key().decode()),
    )
    storage = FileStorage(settings)
    assert storage.enabled
    storage.save(doc_id="d1", content_hash=raw_hash(b"payload"), data=b"payload", suffix=".pdf")
    assert storage.load(doc_id="d1", content_hash=raw_hash(b"payload"), suffix=".pdf") == b"payload"
    storage.delete_doc("d1")
    assert storage.load(doc_id="d1", content_hash=raw_hash(b"payload"), suffix=".pdf") is None


def test_config_rejects_invalid_embedding_dim(tmp_path):
    from pydantic import ValidationError as PydanticValidationError

    with pytest.raises(PydanticValidationError):
        Settings(
            qdrant_url="http://qdrant:6333",
            embedding_url="http://embedding:8001",
            embedding_model="m",
            embedding_dim=-1,
            db_path=tmp_path / "rag.db",
        )


def test_visibility_filter_variants():
    mine = visibility_filter("u1", space="ai", visibility="mine")
    assert mine.must[0].must[0].key == "owners"
    shared = visibility_filter("u1", space="ai", visibility="shared")
    assert shared.must[0].must[0].key == "shared_with"
    allf = visibility_filter("u1", space="ai", visibility="all")
    assert len(allf.must[0].should) == 2
    assert allf.must[0].should[0].key == "owners"
    multi = visibility_filter("u1", space=None, visibility="all", spaces=["a", "b"])
    assert multi.must[1].should[0].key == "space"
