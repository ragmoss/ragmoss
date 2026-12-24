"""Qdrant access: collection provisioning, upsert, hybrid search.

The project owns collection setup: on start (and via ``qdrant init``)
it creates the collection if missing and validates the schema, so a
user can point at an existing Qdrant (including an enterprise one).
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

import jwt as pyjwt
from qdrant_client import QdrantClient
from qdrant_client import models as qm

from .config import Settings
from .errors import QdrantError

_NAMESPACE = uuid.UUID("11111111-1111-1111-1111-111111111111")


def point_id(doc_id: str, chunk_index: int) -> uuid.UUID:
    """Point Id."""
    return uuid.uuid5(_NAMESPACE, f"{doc_id}:{chunk_index}")


def visibility_filter(
    user_id: str, space: str | None = None, visibility: str = "all", spaces: list[str] | None = None
) -> qm.Filter:
    """Visibility is always built server-side: owners OR shared_with.

    ``visibility`` narrows it per request: ``mine`` (own only),
    ``shared`` (shared-in only), ``all`` (both, the default).
    """
    if visibility == "mine":
        condition = qm.Filter(
            must=[qm.FieldCondition(key="owners", match=qm.MatchAny(any=[user_id]))]
        )
    elif visibility == "shared":
        condition = qm.Filter(
            must=[qm.FieldCondition(key="shared_with", match=qm.MatchAny(any=[user_id]))]
        )
    else:
        condition = qm.Filter(
            should=[
                qm.FieldCondition(key="owners", match=qm.MatchAny(any=[user_id])),
                qm.FieldCondition(key="shared_with", match=qm.MatchAny(any=[user_id])),
            ]
        )
    must: list[Any] = [condition]
    wanted = list(spaces) if spaces else ([space] if space else [])
    if wanted:
        if len(wanted) == 1:
            must.append(qm.FieldCondition(key="space", match=qm.MatchValue(value=wanted[0])))
        else:
            must.append(
                qm.Filter(
                    should=[
                        qm.FieldCondition(key="space", match=qm.MatchValue(value=s))
                        for s in wanted
                    ]
                )
            )
    return qm.Filter(must=must)


def doc_filter(doc_id: str) -> qm.Filter:
    """Doc Filter."""
    return qm.Filter(must=[qm.FieldCondition(key="doc_id", match=qm.MatchValue(value=doc_id))])


def _auth_mode(settings: Settings) -> str:
    """Resolve the effective access mode. ``none`` with an API key
    present falls back to ``api_key`` for backwards compatibility."""
    mode = settings.qdrant_auth_mode
    if mode == "none" and settings.qdrant_api_key:
        return "api_key"
    return mode


def _is_auth_error(exc: Exception) -> bool:
    """Is Auth Error."""
    status = getattr(exc, "status_code", None)
    if status in (401, 403):
        return True
    text = str(exc)
    return "401" in text or "403" in text or "Unauthorized" in text or "Forbidden" in text


class _JwtProvider:
    """Signs short-lived, collection-scoped JWTs and refreshes them."""

    def __init__(self, settings: Settings) -> None:
        """Initialize the object."""
        self._settings = settings
        self._lock = threading.Lock()
        self._token: str | None = None
        self._expires_at: float = 0.0

    def __call__(self) -> str:
        """Return the current token."""
        with self._lock:
            if self._token is None or time.time() > self._expires_at - 60:
                self._token = self._sign()
                self._expires_at = time.time() + self._settings.qdrant_jwt_ttl_seconds
            return self._token

    def _sign(self) -> str:
        """Sign a short-lived, collection-scoped JWT."""
        secret = self._settings.qdrant_jwt_secret
        if secret is None:
            raise QdrantError("QDRANT_JWT_SECRET is required for jwt mode")
        payload: dict[str, Any] = {
            "exp": int(time.time()) + self._settings.qdrant_jwt_ttl_seconds,
            "access": [{"collection": self._settings.collection, "access": "rw"}],
        }
        if self._settings.qdrant_jwt_marker_collection:
            payload["value_exists"] = {
                "collection": self._settings.qdrant_jwt_marker_collection,
                "matches": [
                    {
                        "key": self._settings.qdrant_jwt_marker_key,
                        "value": self._settings.qdrant_jwt_marker_value,
                    },
                ],
            }
        return pyjwt.encode(payload, secret.get_secret_value(), algorithm="HS256")


class QdrantStore:
    """Qdrant Store."""

    def __init__(self, settings: Settings, client: QdrantClient | None = None) -> None:
        """Initialize the object."""
        self._settings = settings
        self._client = client or self._build_client(settings)

    @staticmethod
    def _build_client(settings: Settings) -> QdrantClient:
        """Build a Qdrant client from settings."""
        if not settings.qdrant_url:
            raise QdrantError("QDRANT_URL is not set")
        parsed = urlparse(settings.qdrant_url)
        kwargs: dict[str, Any] = {
            "url": settings.qdrant_url,
            "timeout": settings.qdrant_timeout,
            "https": parsed.scheme == "https",
        }
        mode = _auth_mode(settings)
        if mode == "api_key":
            if not settings.qdrant_api_key:
                raise QdrantError("QDRANT_API_KEY is required for api_key mode")
            kwargs["api_key"] = settings.qdrant_api_key.get_secret_value()
        elif mode == "jwt_token":
            if not settings.qdrant_jwt_token:
                raise QdrantError("QDRANT_JWT_TOKEN is required for jwt_token mode")
            kwargs["api_key"] = settings.qdrant_jwt_token.get_secret_value()
        elif mode == "jwt":
            if not settings.qdrant_jwt_secret:
                raise QdrantError("QDRANT_JWT_SECRET is required for jwt mode")
            kwargs["auth_token_provider"] = _JwtProvider(settings)
        if settings.qdrant_tls_ca is not None and not settings.qdrant_tls_ca.exists():
            raise QdrantError(f"Qdrant TLS CA file does not exist: {settings.qdrant_tls_ca}")
        # TLS verification uses the system trust store; a custom CA
        # bundle is installed via the environment (SSL_CERT_FILE).
        return QdrantClient(**kwargs)

    def _run(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Run a Qdrant call, turning auth failures into a clear error."""
        try:
            return fn(*args, **kwargs)
        except QdrantError:
            raise
        except Exception as exc:
            if _is_auth_error(exc):
                raise QdrantError(
                    "Qdrant rejected the service token (401/403): the token may "
                    "be revoked or expired. Check QDRANT_JWT_TOKEN / "
                    "QDRANT_JWT_SECRET and the marker collection."
                ) from exc
            raise QdrantError(str(exc)) from exc

    def ensure_collection(self, dim: int) -> None:
        """Create the collection if missing and validate its schema."""
        if not self._settings.qdrant_url:
            raise QdrantError("QDRANT_URL is not set")
        try:
            if self._run(self._client.collection_exists, self._settings.collection):
                self._validate(dim)
                return
            if _auth_mode(self._settings) == "jwt":
                raise QdrantError(
                    f"collection {self._settings.collection!r} does not exist and "
                    "jwt mode is read-write only; create it once with an admin "
                    "key (api_key mode) or pre-create it in Qdrant"
                )
            self._run(
                self._client.create_collection,
                collection_name=self._settings.collection,
                vectors_config={
                    "dense": qm.VectorParams(
                        size=dim,
                        distance=qm.Distance.COSINE,
                        hnsw_config=qm.HnswConfigDiff(m=16, ef_construct=128),
                    )
                },
                hnsw_config=qm.HnswConfigDiff(m=16, ef_construct=128),
            )
            self._create_indexes()
        except QdrantError:
            raise
        except Exception as exc:  # noqa: BLE001 - surface as domain error
            raise QdrantError(f"failed to provision Qdrant collection: {exc}") from exc

    def _validate(self, dim: int) -> None:
        """Validate."""
        info = self._run(self._client.get_collection, self._settings.collection)
        vectors = getattr(info.config.params, "vectors", None)
        if isinstance(vectors, dict):
            dense = vectors.get("dense")
            size = getattr(dense, "size", None) if dense else None
            if size is not None and size != dim:
                raise QdrantError(
                    f"collection {self._settings.collection!r} has dense size {size},"
                    f" expected {dim} for this embedding model"
                )
        # Payload indexes are created at provisioning time; a missing
        # index surfaces as a search error rather than being hidden here.

    def _create_indexes(self) -> None:
        """Create Indexes."""
        client = self._client
        name = self._settings.collection
        client.create_payload_index(
            collection_name=name,
            field_name="owners",
            field_schema=qm.KeywordIndexParams(type=qm.KeywordIndexType.KEYWORD, is_tenant=True),
        )
        client.create_payload_index(
            collection_name=name,
            field_name="shared_with",
            field_schema=qm.KeywordIndexParams(type=qm.KeywordIndexType.KEYWORD),
        )
        client.create_payload_index(
            collection_name=name,
            field_name="space",
            field_schema=qm.KeywordIndexParams(type=qm.KeywordIndexType.KEYWORD),
        )
        client.create_payload_index(
            collection_name=name,
            field_name="doc_id",
            field_schema=qm.KeywordIndexParams(type=qm.KeywordIndexType.KEYWORD),
        )
        client.create_payload_index(
            collection_name=name,
            field_name="page",
            field_schema=qm.IntegerIndexParams(type=qm.IntegerIndexType.INTEGER),
        )
        client.create_payload_index(
            collection_name=name,
            field_name="chunk_index",
            field_schema=qm.IntegerIndexParams(type=qm.IntegerIndexType.INTEGER),
        )
        client.create_payload_index(
            collection_name=name,
            field_name="text",
            field_schema=qm.TextIndexParams(
                type=qm.TextIndexType.TEXT,
                tokenizer=qm.TokenizerType.MULTILINGUAL,
                lowercase=True,
                scoring=True,
            ),
        )

    def upsert_chunks(
        self,
        *,
        doc_id: str,
        space: str,
        title: str | None,
        source: str | None,
        tags: list[str],
        owners: list[str],
        shared_with: list[str],
        chunks: list[tuple[str, list[float], tuple[str, ...], int | None]],
    ) -> None:
        """Upsert chunks into Qdrant in batches."""
        batch_size = 128
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            points = []
            for offset, (text, vector, heading_path, page) in enumerate(batch):
                index = start + offset
                points.append(
                    qm.PointStruct(
                        id=point_id(doc_id, index),
                        vector={"dense": vector},
                        payload={
                            "doc_id": doc_id,
                            "chunk_index": index,
                            "text": text,
                            "heading_path": list(heading_path),
                            "page": page,
                            "space": space,
                            "title": title,
                            "source": source,
                            "tags": tags,
                            "owners": list(owners),
                            "shared_with": list(shared_with),
                        },
                    )
                )
            self._run(
                self._client.upsert,
                collection_name=self._settings.collection,
                points=points,
                wait=True,
            )

    def search_dense(
        self, *, query_vector: list[float], flt: qm.Filter, limit: int
    ) -> list[dict[str, Any]]:
        """Dense-only search."""
        response = self._run(
            self._client.query_points,
            collection_name=self._settings.collection,
            query=query_vector,
            using="dense",
            query_filter=flt,
            limit=limit,
            with_payload=["doc_id", "chunk_index", "text", "heading_path", "space", "title"],
            with_vectors=False,
        )
        return self._to_hits(response.points)

    def search_text(self, *, query_text: str, flt: qm.Filter, limit: int) -> list[dict[str, Any]]:
        """Keyword-only search over the BM25 text index."""
        response = self._run(
            self._client.query_points,
            collection_name=self._settings.collection,
            query=qm.TextQuery(text=query_text),
            using="text",
            query_filter=flt,
            limit=limit,
            with_payload=["doc_id", "chunk_index", "text", "heading_path", "space", "title"],
            with_vectors=False,
        )
        return self._to_hits(response.points)

    def search_hybrid(
        self,
        *,
        query_text: str,
        query_vector: list[float],
        flt: qm.Filter,
        limit: int,
        prefetch_limit: int,
    ) -> list[dict[str, Any]]:
        """Hybrid search: dense + BM25, fused with RRF."""
        response = self._run(
            self._client.query_points,
            collection_name=self._settings.collection,
            query=qm.FusionQuery(fusion=qm.Fusion.RRF),
            prefetch=[
                qm.Prefetch(query=query_vector, using="dense", limit=prefetch_limit, filter=flt),
                qm.Prefetch(
                    query=qm.TextQuery(text=query_text),
                    using="text",
                    limit=prefetch_limit,
                    filter=flt,
                ),
            ],
            limit=limit,
            with_payload=["doc_id", "chunk_index", "text", "heading_path", "space", "title"],
            with_vectors=False,
        )
        return self._to_hits(response.points)

    @staticmethod
    def _to_hits(points: Any) -> list[dict[str, Any]]:
        """To Hits."""
        hits = []
        for point in points:
            payload = point.payload or {}
            hits.append(
                {
                    "score": point.score,
                    "doc_id": payload.get("doc_id"),
                    "chunk_index": payload.get("chunk_index"),
                    "text": payload.get("text"),
                    "heading_path": payload.get("heading_path") or [],
                    "space": payload.get("space"),
                    "title": payload.get("title"),
                }
            )
        return hits

    def delete_by_doc(self, doc_id: str) -> None:
        """Delete all points of a document."""
        self._run(
            self._client.delete,
            collection_name=self._settings.collection,
            points_selector=qm.FilterSelector(filter=doc_filter(doc_id)),
            wait=True,
        )

    def set_owners(self, doc_id: str, owners: list[str]) -> None:
        """Update the owners payload of all chunks of a document."""
        self._run(
            self._client.set_payload,
            collection_name=self._settings.collection,
            payload={"owners": list(owners)},
            points=qm.FilterSelector(filter=doc_filter(doc_id)),
            wait=True,
        )

    def set_shared_with(self, doc_id: str, shared_with: list[str]) -> None:
        """Update the shared_with payload of all chunks of a document."""
        self._run(
            self._client.set_payload,
            collection_name=self._settings.collection,
            payload={"shared_with": list(shared_with)},
            points=qm.FilterSelector(filter=doc_filter(doc_id)),
            wait=True,
        )
