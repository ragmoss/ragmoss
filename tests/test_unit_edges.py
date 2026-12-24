import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from ragmoss.chunking import chunk_text
from ragmoss.config import Settings
from ragmoss.db import Database
from ragmoss.errors import RagError
from ragmoss.filestorage import FileStorage, raw_hash
from ragmoss.passwords import hash_password


def test_chunk_text_empty_and_heading_only():
    assert chunk_text("", chunk_chars=100, overlap_chars=0) == []
    assert chunk_text("   ", chunk_chars=100, overlap_chars=0) == []
    chunks = chunk_text("# Only a heading\n\nBody text here.", chunk_chars=100, overlap_chars=0)
    assert chunks and chunks[0].heading_path == ("Only a heading",)


def test_chunk_text_paragraph_boundaries():
    text = "First paragraph.\n\nSecond paragraph with more words here."
    chunks = chunk_text(text, chunk_chars=1000, overlap_chars=0)
    assert len(chunks) == 1
    assert "First paragraph" in chunks[0].text


def test_filestorage_requires_key_when_dir_set(tmp_path):
    settings = Settings(
        qdrant_url="http://qdrant:6333",
        embedding_url="http://embedding:8001",
        embedding_model="m",
        embedding_dim=8,
        db_path=tmp_path / "rag.db",
        file_storage_dir=tmp_path / "files",
    )
    with pytest.raises(RagError):
        FileStorage(settings)


def test_filestorage_load_missing_and_delete(tmp_path):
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
    assert storage.load(doc_id="nope", content_hash="x", suffix=".pdf") is None
    storage.save(doc_id="d", content_hash=raw_hash(b"data"), data=b"data", suffix=".txt")
    storage.delete(doc_id="d", content_hash=raw_hash(b"data"), suffix=".txt")
    assert storage.load(doc_id="d", content_hash=raw_hash(b"data"), suffix=".txt") is None


def test_db_sessions_and_audit(tmp_path):
    db = Database(tmp_path / "rag.db")
    user = db.create_user("alice", password_hash=hash_password("pw123456"))
    session_id, csrf = db.create_session(user_id=user.id, is_admin=False, ttl_minutes=30)
    session = db.get_session(session_id)
    assert session is not None and session["user_id"] == user.id
    assert session["csrf_token"] == csrf
    db.delete_session(session_id)
    assert db.get_session(session_id) is None
    db.audit(user_id=user.id, tool="rag_store", details={"doc_id": "1"})
    assert db.get_user(user.id) is not None
    db.close()


def test_db_token_lifecycle(tmp_path):
    import secrets

    db = Database(tmp_path / "rag.db")
    user = db.create_user("alice")
    token = "rag_" + secrets.token_urlsafe(24)
    db.create_token(user_id=user.id, token=token, label="l", scopes=["read"])
    assert db.verify_token(token) is not None
    assert db.scopes_for_token(token) == ["read"]
    record = db.list_tokens(user.id)[0]
    assert db.revoke_token(record.id)
    assert db.verify_token(token) is None
    db.close()


def test_config_host_and_port_validators(tmp_path):
    from pydantic import ValidationError as PydanticValidationError

    with pytest.raises(PydanticValidationError):
        Settings(
            qdrant_url="http://qdrant:6333",
            embedding_url="http://embedding:8001",
            embedding_model="m",
            embedding_dim=8,
            db_path=tmp_path / "rag.db",
            port=70000,
        )
    with pytest.raises(PydanticValidationError):
        Settings(
            qdrant_url="http://qdrant:6333",
            embedding_url="http://embedding:8001",
            embedding_model="m",
            embedding_dim=8,
            db_path=tmp_path / "rag.db",
            host="",
        )
