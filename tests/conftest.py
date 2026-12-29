import hashlib
import os
import uuid
from pathlib import Path

import pytest

from ragmoss.config import Settings
from ragmoss.db import Database
from ragmoss.service import RagService

# Plain-alias (non-prefixed) env vars that Settings reads, so a developer's
# shell-exported values cannot leak into tests. Prefixed RAG_*, QDRANT_*,
# and EMBEDDING_* keys are scrubbed by prefix below.
_PLAIN_ALIAS_ENV_VARS = {
    "HOST",
    "PORT",
    "LOG_LEVEL",
    "COLLECTION",
    "DB_PATH",
    "ADMIN_TOKEN",
    "TLS_CERT",
    "TLS_KEY",
    "FILE_STORAGE_DIR",
    "STORAGE_KEY",
    "SESSION_TTL_MINUTES",
    "ADMIN_SESSION_TTL_MINUTES",
    "CHUNK_CHARS",
    "OVERLAP_CHARS",
    "MAX_DOC_CHARS",
    "MAX_DOC_BYTES",
    "PREFETCH_LIMIT",
    "SHARE_REQUEST_TTL_DAYS",
}


@pytest.fixture(autouse=True)
def _scrub_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep shell-exported settings out of every test."""
    for key in list(os.environ):
        if key.startswith(("RAG_", "QDRANT_", "EMBEDDING_")) or key in _PLAIN_ALIAS_ENV_VARS:
            monkeypatch.delenv(key, raising=False)


class FakeEmbedding:
    def __init__(self, dim: int = 8) -> None:
        self.dim = dim

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            digest = hashlib.sha256(text.encode()).digest()
            vectors.append([(digest[i % len(digest)] - 127.5) / 127.5 for i in range(self.dim)])
        return vectors

    async def probe(self) -> int:
        return self.dim


class FakeQdrant:
    """In-memory stand-in implementing the QdrantStore surface used by the service."""

    def __init__(self) -> None:
        self.points: dict[uuid.UUID, dict] = {}
        self.ensured_dim: int | None = None

    def ensure_collection(self, dim: int) -> None:
        self.ensured_dim = dim

    def upsert_chunks(self, *, doc_id, space, title, source, tags, owners, shared_with, chunks):
        for index, (text, vector, heading_path, page) in enumerate(chunks):
            point_id = uuid.uuid5(uuid.NAMESPACE_URL, f"{doc_id}:{index}")
            self.points[point_id] = {
                "doc_id": doc_id, "chunk_index": index, "text": text,
                "heading_path": list(heading_path), "page": page, "space": space,
                "title": title, "vector": vector, "owners": list(owners),
                "shared_with": list(shared_with),
            }

    def _visible(self, point: dict, flt) -> bool:
        # The service builds the filter with qdrant_client models; the
        # fake accepts the built filter object only through the service
        # tests that use a plain dict filter instead.
        if isinstance(flt, dict):
            return point["doc_id"] in flt.get("doc_ids", []) if "doc_ids" in flt else True
        return True

    def search_dense(self, *, query_vector, flt, limit):
        return self._search(limit=limit)

    def search_text(self, *, query_text, flt, limit):
        return self._search(limit=limit)

    def search_hybrid(self, *, query_text, query_vector, flt, limit, prefetch_limit):
        return self._search(limit=limit)

    def _search(self, *, limit: int):
        return [
            {"score": 1.0, "doc_id": p["doc_id"], "chunk_index": p["chunk_index"],
             "text": p["text"], "heading_path": p["heading_path"],
             "space": p["space"], "title": p["title"]}
            for p in list(self.points.values())[:limit]
        ]

    def delete_by_doc(self, doc_id: str) -> None:
        self.points = {k: v for k, v in self.points.items() if v["doc_id"] != doc_id}

    def set_owners(self, doc_id: str, owners: list[str]) -> None:
        for point in self.points.values():
            if point["doc_id"] == doc_id:
                point["owners"] = list(owners)

    def set_shared_with(self, doc_id: str, shared_with: list[str]) -> None:
        for point in self.points.values():
            if point["doc_id"] == doc_id:
                point["shared_with"] = list(shared_with)


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return Settings(
        qdrant_url="http://qdrant:6333",
        embedding_url="http://embedding:8001",
        embedding_model="test-model",
        embedding_dim=8,
        db_path=tmp_path / "rag.db",
        collection="rag_test",
    )


@pytest.fixture()
def db(settings: Settings) -> Database:
    database = Database(settings.db_path)
    yield database
    database.close()


@pytest.fixture()
def fake_qdrant() -> FakeQdrant:
    return FakeQdrant()


@pytest.fixture()
def service(settings: Settings, db: Database, fake_qdrant: FakeQdrant) -> RagService:
    return RagService(settings, db, fake_qdrant, FakeEmbedding(dim=8))  # type: ignore[arg-type]


@pytest.fixture()
def alice(db: Database):
    return db.create_user("alice")


@pytest.fixture()
def bob(db: Database):
    return db.create_user("bob")
