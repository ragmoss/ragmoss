import pytest
from pydantic import ValidationError

from ragmoss.config import Settings, build_settings


def test_cli_overrides_beat_defaults():
    settings = build_settings({"port": 9000, "host": "0.0.0.0"})
    assert settings.port == 9000
    assert settings.host == "0.0.0.0"


def test_overlap_must_be_smaller_than_chunk_size():
    with pytest.raises(ValidationError):
        Settings(chunk_chars=100, overlap_chars=100)


def test_require_serving_fails_fast_without_urls():
    with pytest.raises(ValueError, match="Missing required settings"):
        Settings(_env_file=None).require_serving()


def test_empty_env_vars_fall_back_to_defaults(monkeypatch):
    monkeypatch.setenv("RAG_FILE_STORAGE_DIR", "")
    monkeypatch.setenv("RAG_ADMIN_TOKEN", "")
    monkeypatch.setenv("QDRANT_API_KEY", "")
    monkeypatch.setenv("QDRANT_URL", "")
    settings = Settings(_env_file=None)
    assert settings.file_storage_dir is None
    assert settings.admin_token is None
    assert settings.qdrant_api_key is None
    assert settings.qdrant_url is None


def test_build_settings_loads_env_file(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        "QDRANT_URL=http://from-env:6333\nRAG_FILE_STORAGE_DIR=\n"
    )
    monkeypatch.chdir(tmp_path)
    settings = build_settings()
    assert settings.qdrant_url == "http://from-env:6333"
    assert settings.file_storage_dir is None


def test_settings_ignores_env_file_in_cwd(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("RAG_ADMIN_TOKEN=leaked\n")
    monkeypatch.chdir(tmp_path)
    assert Settings().admin_token is None
