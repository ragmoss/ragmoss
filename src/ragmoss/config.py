"""Application settings.

Single source of truth: pydantic-settings. Precedence is
explicit CLI flag > environment > .env (local development only) >
default. The .env file is loaded only through build_settings (the
CLI entry point); plain Settings() reads the environment only.
Empty values in the environment or .env are treated as unset.
Secrets are only ever read from the environment.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings."""

    model_config = SettingsConfigDict(extra="ignore", env_ignore_empty=True)

    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)

    qdrant_url: str | None = Field(
        default=None, validation_alias=AliasChoices("QDRANT_URL", "RAG_QDRANT_URL")
    )
    qdrant_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("QDRANT_API_KEY", "RAG_QDRANT_API_KEY")
    )
    qdrant_timeout: float = Field(default=30.0, gt=0)
    qdrant_tls_ca: Path | None = Field(
        default=None, validation_alias=AliasChoices("QDRANT_TLS_CA", "RAG_QDRANT_TLS_CA")
    )
    qdrant_verify: bool = Field(
        default=True, validation_alias=AliasChoices("QDRANT_VERIFY", "RAG_QDRANT_VERIFY")
    )
    # Access mode to Qdrant: none (default), api_key (full admin key),
    # jwt (self-signed, collection-scoped), jwt_token (pre-signed,
    # e.g. long-lived with value_exists revocation, issued externally).
    qdrant_auth_mode: str = Field(
        default="none",
        validation_alias=AliasChoices("QDRANT_AUTH_MODE", "RAG_QDRANT_AUTH_MODE"),
    )
    qdrant_jwt_secret: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("QDRANT_JWT_SECRET", "RAG_QDRANT_JWT_SECRET"),
    )
    qdrant_jwt_token: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("QDRANT_JWT_TOKEN", "RAG_QDRANT_JWT_TOKEN"),
    )
    qdrant_jwt_ttl_seconds: int = Field(
        default=3600,
        gt=0,
        validation_alias=AliasChoices("QDRANT_JWT_TTL_SECONDS", "RAG_QDRANT_JWT_TTL_SECONDS"),
    )
    qdrant_jwt_marker_collection: str | None = Field(
        default=None,
        validation_alias=AliasChoices("QDRANT_JWT_MARKER_COLLECTION"),
    )
    qdrant_jwt_marker_key: str = Field(
        default="service",
        validation_alias=AliasChoices("QDRANT_JWT_MARKER_KEY"),
    )
    qdrant_jwt_marker_value: str = Field(
        default="ragmoss",
        validation_alias=AliasChoices("QDRANT_JWT_MARKER_VALUE"),
    )

    embedding_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("EMBEDDING_BASE_URL", "EMBEDDING_URL", "RAG_EMBEDDING_URL"),
    )
    embedding_model: str = Field(
        default="Qwen/Qwen3-Embedding-0.6B",
        validation_alias=AliasChoices("EMBEDDING_MODEL", "RAG_EMBEDDING_MODEL"),
    )
    embedding_provider: str = Field(
        default="openai",
        validation_alias=AliasChoices("EMBEDDING_PROVIDER", "RAG_EMBEDDING_PROVIDER"),
    )
    embedding_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("EMBEDDING_API_KEY", "RAG_EMBEDDING_API_KEY"),
    )
    embedding_timeout: float = Field(default=30.0, gt=0)
    embedding_dim: int | None = Field(
        default=1024, gt=0, validation_alias=AliasChoices("EMBEDDING_DIM", "RAG_EMBEDDING_DIM")
    )

    collection: str = Field(default="rag", min_length=1)
    db_path: Path = Field(
        default=Path("data/rag.db"),
        validation_alias=AliasChoices("RAG_DB_PATH", "DB_PATH"),
    )
    # The only token set at application start. It can create users and
    # issue user tokens via the admin MCP tools; it is not a user token
    # and is never stored in the database.
    admin_token: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("RAG_ADMIN_TOKEN", "ADMIN_TOKEN"),
    )
    log_level: str = "INFO"
    tls_cert: Path | None = Field(
        default=None, validation_alias=AliasChoices("RAG_TLS_CERT", "TLS_CERT")
    )
    tls_key: Path | None = Field(
        default=None, validation_alias=AliasChoices("RAG_TLS_KEY", "TLS_KEY")
    )

    # Optional original-file storage, encrypted at rest with one
    # server key. Disabled when file_storage_dir is None.
    file_storage_dir: Path | None = Field(
        default=None,
        validation_alias=AliasChoices("RAG_FILE_STORAGE_DIR", "FILE_STORAGE_DIR"),
    )
    storage_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("RAG_STORAGE_KEY", "STORAGE_KEY"),
    )
    session_ttl_minutes: int = Field(default=30, ge=5, le=60)
    admin_session_ttl_minutes: int = Field(default=15, ge=5, le=60)

    chunk_chars: int = Field(default=800, gt=0)
    overlap_chars: int = Field(default=120, ge=0)
    max_doc_chars: int = Field(default=1_000_000, gt=0)
    max_doc_bytes: int = Field(default=20_971_520, gt=0)
    prefetch_limit: int = Field(default=50, ge=5, le=200)
    share_request_ttl_days: int = Field(default=7, ge=1)

    @field_validator("qdrant_auth_mode")
    @classmethod
    def _auth_mode(cls, value: str) -> str:
        """Auth Mode."""
        if value not in {"none", "api_key", "jwt", "jwt_token"}:
            raise ValueError("qdrant_auth_mode must be one of: none, api_key, jwt, jwt_token")
        return value

    @field_validator("embedding_provider")
    @classmethod
    def _provider(cls, value: str) -> str:
        """Provider."""
        if value not in {"openai", "tei", "ollama"}:
            raise ValueError("embedding_provider must be one of: openai, tei, ollama")
        return value

    @field_validator("host")
    @classmethod
    def _host(cls, value: str) -> str:
        """Host."""
        if not value.strip():
            raise ValueError("host must not be empty")
        return value

    @model_validator(mode="after")
    def _cross_field(self) -> Settings:
        """Cross Field."""
        if self.overlap_chars >= self.chunk_chars:
            raise ValueError("overlap_chars must be smaller than chunk_chars")
        if (self.tls_cert is None) != (self.tls_key is None):
            raise ValueError("tls_cert and tls_key must be set together")
        return self

    def require_serving(self) -> None:
        """Fail fast when the server cannot run without these."""
        missing = []
        if not self.qdrant_url:
            missing.append("QDRANT_URL")
        if not self.embedding_url:
            missing.append("EMBEDDING_BASE_URL")
        if missing:
            raise ValueError(f"Missing required settings: {', '.join(missing)}")


def build_settings(overrides: dict[str, Any] | None = None) -> Settings:
    """Build settings, letting explicit CLI values win over the environment.

    This is the only place the .env file is loaded, so Settings() in
    tests and other callers never picks up a developer's local .env.
    """
    return Settings(  # type: ignore[call-arg]  # _env_file is a BaseSettings init kwarg, not a model field
        _env_file=".env",
        **{k: v for k, v in (overrides or {}).items() if v is not None},
    )
