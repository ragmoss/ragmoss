"""Optional original-file storage, encrypted at rest with one
server key. Access control is the visibility filter, not the key."""

from __future__ import annotations

import hashlib
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from .config import Settings
from .errors import RagError


class FileStorage:
    """File Storage."""

    def __init__(self, settings: Settings) -> None:
        """Initialize the object."""
        self._dir = settings.file_storage_dir
        self._fernet: Fernet | None = None
        if self._dir is not None:
            if not settings.storage_key:
                raise RagError("RAG_STORAGE_KEY is required when file storage is enabled")
            try:
                self._fernet = Fernet(settings.storage_key.get_secret_value().encode())
            except (ValueError, TypeError) as exc:
                raise RagError("RAG_STORAGE_KEY is not a valid Fernet key") from exc

    @property
    def enabled(self) -> bool:
        """Enabled."""
        return self._dir is not None and self._fernet is not None

    def _path(self, doc_id: str, content_hash: str, suffix: str) -> Path:
        """Path."""
        if self._dir is None:
            raise RagError("file storage is not enabled")
        return self._dir / doc_id / f"{content_hash}{suffix}"

    def save(self, *, doc_id: str, content_hash: str, data: bytes, suffix: str) -> None:
        """Save."""
        if not self.enabled:
            return
        path = self._path(doc_id, content_hash, suffix)
        path.parent.mkdir(parents=True, exist_ok=True)
        if self._fernet is None:
            return
        path.write_bytes(self._fernet.encrypt(data))

    def load(self, *, doc_id: str, content_hash: str, suffix: str) -> bytes | None:
        """Load."""
        if not self.enabled:
            return None
        path = self._path(doc_id, content_hash, suffix)
        if not path.exists():
            return None
        if self._fernet is None:
            return None
        try:
            return self._fernet.decrypt(path.read_bytes())
        except InvalidToken:
            return None

    def delete(self, *, doc_id: str, content_hash: str, suffix: str) -> None:
        """Delete."""
        if not self.enabled:
            return
        path = self._path(doc_id, content_hash, suffix)
        if path.exists():
            path.unlink()
        try:
            path.parent.rmdir()
        except OSError:
            pass

    def delete_doc(self, doc_id: str) -> None:
        """Delete Doc."""
        if not self.enabled or self._dir is None:
            return
        import shutil

        shutil.rmtree(self._dir / doc_id, ignore_errors=True)


def raw_hash(data: bytes) -> str:
    """Raw Hash."""
    return hashlib.sha256(data).hexdigest()
