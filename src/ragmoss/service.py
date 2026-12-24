"""RAG service: storage, search, sharing, dedup.

All visibility decisions are made here, server-side, from the
authenticated user_id. Agents never supply filters.
"""

from __future__ import annotations

import asyncio
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from .chunking import chunk_text
from .config import Settings
from .db import ChunkRow, Database, Document, User
from .embeddings import EmbeddingClient
from .errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from .filestorage import FileStorage, raw_hash
from .hashing import content_hash, normalize_text
from .qdrant_store import QdrantStore, visibility_filter


@dataclass(frozen=True)
class StoreResult:
    """Store Result."""

    doc_id: str
    deduplicated: bool = False
    chunks: int = 0


@dataclass(frozen=True)
class SearchHit:
    """Search Hit."""

    score: float
    doc_id: str
    chunk_index: int
    text: str
    heading_path: list[str] = field(default_factory=list)
    space: str | None = None
    title: str | None = None


class RagService:
    """Rag Service."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        qdrant: QdrantStore,
        embedding: EmbeddingClient,
        file_storage: FileStorage | None = None,
    ) -> None:
        """Initialize the object."""
        self.settings = settings
        self.db = db
        self.qdrant = qdrant
        self.embedding = embedding
        self.file_storage = file_storage or FileStorage(settings)

    # -- helpers -------------------------------------------------------

    def _audit(self, user_id: str | None, tool: str, details: dict[str, Any]) -> None:
        """Audit."""
        self.db.audit(user_id=user_id, tool=tool, details=details)

    def _is_visible(self, doc: Document, user_id: str) -> bool:
        """Is Visible."""
        if self.db.is_owner(doc.doc_id, user_id):
            return True
        return self._has_accepted_grant(doc.doc_id, user_id)

    def _has_accepted_grant(self, doc_id: str, user_id: str) -> bool:
        """Has Accepted Grant."""
        return user_id in self.db.accepted_grantees(doc_id)

    def _require_visible(self, doc_id: str, user_id: str) -> Document:
        """Require Visible."""
        doc = self.db.get_document(doc_id)
        if doc is None or not self._is_visible(doc, user_id):
            raise NotFoundError(f"document {doc_id} not found")
        return doc

    def _require_owner(self, doc_id: str, user_id: str) -> Document:
        """Require Owner."""
        doc = self.db.get_document(doc_id)
        if doc is None:
            raise NotFoundError(f"document {doc_id} not found")
        if not self.db.is_owner(doc_id, user_id):
            raise PermissionDeniedError("only an owner can do this")
        return doc

    # -- storage -------------------------------------------------------

    async def store(
        self,
        *,
        user: User,
        text: str,
        space: str,
        title: str | None = None,
        source: str | None = None,
        tags: list[str] | None = None,
    ) -> StoreResult:
        """Store a document, chunking and embedding it."""
        if not space.strip():
            raise ValidationError("space must not be empty")
        if not text.strip():
            raise ValidationError("text must not be empty")
        if len(text.encode("utf-8")) > self.settings.max_doc_bytes:
            raise ValidationError(f"document exceeds max_doc_bytes ({self.settings.max_doc_bytes})")
        if len(text) > self.settings.max_doc_chars:
            raise ValidationError(f"document exceeds max_doc_chars ({self.settings.max_doc_chars})")
        digest = content_hash(text)
        existing = self.db.find_by_hash(
            content_hash=digest, embedding_model=self.settings.embedding_model
        )
        if existing is not None:
            self.db.add_owner(existing.doc_id, user.id)
            self.qdrant.set_owners(existing.doc_id, self.db.owners_of(existing.doc_id))
            self._audit(user.id, "rag_store", {"doc_id": existing.doc_id, "deduplicated": True})
            return StoreResult(doc_id=existing.doc_id, deduplicated=True, chunks=0)

        doc_id = str(uuid4())
        self.db.insert_document_pending(
            doc_id=doc_id,
            content_hash=digest,
            embedding_model=self.settings.embedding_model,
            embedding_dim=self.settings.embedding_dim or 1024,
            space=space.strip(),
            title=title,
            source=source,
            tags=tags or [],
            text=normalize_text(text),
        )
        self.db.add_owner(doc_id, user.id)
        try:
            chunks = chunk_text(
                text,
                chunk_chars=self.settings.chunk_chars,
                overlap_chars=self.settings.overlap_chars,
            )
            await self._embed_and_index(
                doc_id,
                chunks,
                space=space.strip(),
                title=title,
                source=source,
                tags=tags or [],
                shared_with=[],
            )
        except Exception:
            # Leave the document pending so startup reconciliation retries it.
            raise
        self._audit(user.id, "rag_store", {"doc_id": doc_id, "chunks": len(chunks)})
        return StoreResult(doc_id=doc_id, deduplicated=False, chunks=len(chunks))

    async def _embed_and_index(
        self,
        doc_id: str,
        chunks: list,
        *,
        space: str,
        title: str | None,
        source: str | None,
        tags: list[str],
        shared_with: list[str],
    ) -> None:
        """Embed And Index."""
        vectors = await self.embedding.embed([c.embed_text for c in chunks])
        if len(vectors) != len(chunks):
            raise ValueError("embedding service returned the wrong number of vectors")
        self.db.replace_chunks(
            doc_id,
            [
                ChunkRow(
                    doc_id=doc_id,
                    chunk_index=i,
                    text=c.text,
                    heading_path=c.heading_path,
                    page=c.page,
                )
                for i, c in enumerate(chunks)
            ],
        )
        await asyncio.to_thread(
            self.qdrant.upsert_chunks,
            doc_id=doc_id,
            space=space,
            title=title,
            source=source,
            tags=tags,
            owners=self.db.owners_of(doc_id),
            shared_with=shared_with,
            chunks=[(c.text, vectors[i], c.heading_path, c.page) for i, c in enumerate(chunks)],
        )
        self.db.set_status(doc_id, "indexed")

    async def ingest_file(
        self,
        *,
        user: User,
        path: Path,
        space: str,
        title: str | None = None,
        source: str | None = None,
        tags: list[str] | None = None,
    ) -> StoreResult:
        """Ingest a file from disk (CLI). PDF chunks keep their page number."""
        return await self.ingest_bytes(
            user=user,
            filename=path.name,
            data=path.read_bytes(),
            space=space,
            title=title,
            source=source,
            tags=tags,
        )

    async def ingest_bytes(
        self,
        *,
        user: User,
        filename: str,
        data: bytes,
        space: str,
        title: str | None = None,
        source: str | None = None,
        tags: list[str] | None = None,
    ) -> StoreResult:
        """Ingest file bytes (MCP ``rag_upload_file`` and CLI). PDF chunks keep
        their page number."""
        from .parsing import parse_bytes

        if not space.strip():
            raise ValidationError("space must not be empty")
        pages = parse_bytes(filename, data, max_doc_bytes=self.settings.max_doc_bytes)
        full_text = "\n\n".join(text for _page, text in pages)
        if len(full_text) > self.settings.max_doc_chars:
            raise ValidationError(f"document exceeds max_doc_chars ({self.settings.max_doc_chars})")
        digest = content_hash(full_text)
        existing = self.db.find_by_hash(
            content_hash=digest, embedding_model=self.settings.embedding_model
        )
        if existing is not None:
            self.db.add_owner(existing.doc_id, user.id)
            self.qdrant.set_owners(existing.doc_id, self.db.owners_of(existing.doc_id))
            self._audit(user.id, "rag_ingest", {"doc_id": existing.doc_id, "deduplicated": True})
            return StoreResult(doc_id=existing.doc_id, deduplicated=True, chunks=0)
        doc_id = str(uuid4())
        stem = Path(filename).stem
        self.db.insert_document_pending(
            doc_id=doc_id,
            content_hash=digest,
            embedding_model=self.settings.embedding_model,
            embedding_dim=self.settings.embedding_dim or 1024,
            space=space.strip(),
            title=title or stem,
            source=source or filename,
            tags=tags or [],
            text=normalize_text(full_text),
        )
        self.db.add_owner(doc_id, user.id)
        if self.file_storage.enabled:
            self.file_storage.save(
                doc_id=doc_id,
                content_hash=raw_hash(data),
                data=data,
                suffix=Path(filename).suffix.lower(),
            )
        chunks = []
        for page, page_text in pages:
            for chunk in chunk_text(
                page_text,
                chunk_chars=self.settings.chunk_chars,
                overlap_chars=self.settings.overlap_chars,
            ):
                chunks.append(
                    type(chunk)(text=chunk.text, heading_path=chunk.heading_path, page=page)
                )
        await self._embed_and_index(
            doc_id,
            chunks,
            space=space.strip(),
            title=title or stem,
            source=source or filename,
            tags=tags or [],
            shared_with=[],
        )
        self._audit(user.id, "rag_ingest", {"doc_id": doc_id, "chunks": len(chunks)})
        return StoreResult(doc_id=doc_id, deduplicated=False, chunks=len(chunks))

    async def reconcile_pending(self) -> int:
        """Re-index documents left pending by a failed store."""
        recovered = 0
        for doc in self.db.pending_documents():
            try:
                chunks = chunk_text(
                    doc.text,
                    chunk_chars=self.settings.chunk_chars,
                    overlap_chars=self.settings.overlap_chars,
                )
                await self._embed_and_index(
                    doc.doc_id,
                    chunks,
                    space=doc.space,
                    title=doc.title,
                    source=doc.source,
                    tags=doc.tags,
                    shared_with=self.db.accepted_grantees(doc.doc_id),
                )
                recovered += 1
            except Exception:  # nosec B112 - best-effort reconciliation, retry next start
                continue
        return recovered

    # -- retrieval ----------------------------------------------------

    async def search(
        self,
        *,
        user: User,
        query: str,
        space: str | None = None,
        top_k: int = 10,
        mode: str = "hybrid",
        visibility: str = "all",
        spaces: list[str] | None = None,
    ) -> list[SearchHit]:
        """Search stored knowledge with the given visibility mode."""
        if not query.strip():
            raise ValidationError("query must not be empty")
        if mode not in {"hybrid", "dense", "keyword"}:
            raise ValidationError("mode must be one of: hybrid, dense, keyword")
        if visibility not in {"all", "mine", "shared"}:
            raise ValidationError("visibility must be one of: all, mine, shared")
        top_k = max(1, min(top_k, 20))
        flt = visibility_filter(user.id, space, visibility, spaces=spaces)
        if mode == "keyword":
            raw = await asyncio.to_thread(
                self.qdrant.search_text,
                query_text=query,
                flt=flt,
                limit=top_k,
            )
        elif mode == "dense":
            vector = await self.embedding.embed([query])
            raw = await asyncio.to_thread(
                self.qdrant.search_dense,
                query_vector=vector[0],
                flt=flt,
                limit=top_k,
            )
        else:
            vector = await self.embedding.embed([query])
            raw = await asyncio.to_thread(
                self.qdrant.search_hybrid,
                query_text=query,
                query_vector=vector[0],
                flt=flt,
                limit=top_k,
                prefetch_limit=self.settings.prefetch_limit,
            )
        self._audit(user.id, "rag_search", {"space": space, "top_k": top_k, "mode": mode})
        return [
            SearchHit(
                score=float(hit.get("score") or 0.0),
                doc_id=hit["doc_id"],
                chunk_index=hit["chunk_index"],
                text=hit["text"],
                heading_path=list(hit.get("heading_path") or []),
                space=hit.get("space"),
                title=hit.get("title"),
            )
            for hit in raw
        ]

    # -- listing / retrieval of whole documents -------------------------

    def list_spaces(self, *, user: User) -> list[str]:
        """List Spaces."""
        spaces = {doc.space for doc in self.db.visible_documents(user.id)}
        self._audit(user.id, "rag_list_spaces", {})
        return sorted(spaces)

    def list_documents(self, *, user: User, space: str | None = None) -> list[dict[str, Any]]:
        """List Documents."""
        docs = self.db.visible_documents(user.id, space)
        self._audit(user.id, "rag_list_documents", {"space": space, "count": len(docs)})
        return [
            {
                "doc_id": d.doc_id,
                "space": d.space,
                "title": d.title,
                "source": d.source,
                "tags": d.tags,
                "status": d.status,
                "created_at": d.created_at,
            }
            for d in docs
        ]

    def get_document(self, *, user: User, doc_id: str) -> dict[str, Any]:
        """Get Document."""
        doc = self._require_visible(doc_id, user.id)
        chunks = self.db.get_chunks(doc_id)
        self._audit(user.id, "rag_get_document", {"doc_id": doc_id})
        return {
            "doc_id": doc.doc_id,
            "space": doc.space,
            "title": doc.title,
            "source": doc.source,
            "tags": doc.tags,
            "text": doc.text,
            "chunks": [
                {
                    "chunk_index": c.chunk_index,
                    "text": c.text,
                    "heading_path": list(c.heading_path),
                    "page": c.page,
                }
                for c in chunks
            ],
        }

    def stats(self, *, user: User) -> dict[str, dict[str, int]]:
        """Stats."""
        result = self.db.stats_for(user.id)
        self._audit(user.id, "rag_stats", {})
        return result

    def delete(self, *, user: User, doc_id: str) -> None:
        """Delete."""
        self._require_owner(doc_id, user.id)
        self.db.remove_owner(doc_id, user.id)
        self._audit(user.id, "rag_delete", {"doc_id": doc_id})
        if self.db.owners_of(doc_id):
            self.qdrant.set_owners(doc_id, self.db.owners_of(doc_id))
            return
        self.qdrant.delete_by_doc(doc_id)
        self.file_storage.delete_doc(doc_id)
        self.db.cancel_grants_for_document(doc_id)
        self.db.delete_document_row(doc_id)

    def delete_user(self, *, user_id: str, delete_documents: bool = True) -> dict[str, Any]:
        """Delete a user, preserving documents shared with others.

        Co-owned documents stay (only this owner is removed). Documents
        shared via accepted grants are preserved by promoting the
        grantees to co-owners. With ``delete_documents=True``, documents
        where the user is the sole owner are deleted from Qdrant and
        SQLite instead of being preserved.
        """
        user = self.db.get_user(user_id)
        if user is None:
            raise NotFoundError(f"user {user_id} not found")
        deleted_docs: list[str] = []
        kept_docs: list[str] = []
        for doc_id in self.db.owned_document_ids(user_id):
            grantees = self.db.accepted_grantees(doc_id)
            if grantees:
                for grantee_id in grantees:
                    self.db.add_owner(doc_id, grantee_id)
                self.db.cancel_grants_for_document(doc_id)
            self.db.remove_owner(doc_id, user_id)
            if not self.db.owners_of(doc_id) and delete_documents:
                self.qdrant.delete_by_doc(doc_id)
                self.file_storage.delete_doc(doc_id)
                self.db.delete_document_row(doc_id)
                deleted_docs.append(doc_id)
                continue
            if self.db.owners_of(doc_id):
                self.qdrant.set_owners(doc_id, self.db.owners_of(doc_id))
            kept_docs.append(doc_id)
        self.db.delete_user(user_id)
        return {
            "deleted_user": user.username,
            "deleted_documents": deleted_docs,
            "kept_documents": kept_docs,
        }

    # -- sharing -------------------------------------------------------

    def share(self, *, user: User, doc_id: str, target_username: str) -> dict[str, Any]:
        """Share."""
        self._require_owner(doc_id, user.id)
        target = self.db.get_user_by_username(target_username)
        if target is None:
            raise NotFoundError(f"user {target_username} not found")
        if target.id == user.id:
            raise ValidationError("cannot share a document with yourself")
        if self.db.is_owner(doc_id, target.id):
            raise ConflictError("target user is already a co-owner")
        active = self.db.active_grant(doc_id, target.id)
        if active is not None and active.status == "accepted":
            raise ConflictError("document is already shared with this user")
        if active is not None and active.status == "pending":
            raise ConflictError("a pending share request already exists")
        grant = self.db.create_grant(doc_id=doc_id, owner_id=user.id, grantee_id=target.id)
        self._audit(user.id, "rag_share", {"doc_id": doc_id, "grant_id": grant.id})
        return {
            "grant_id": grant.id,
            "doc_id": doc_id,
            "grantee": target.username,
            "status": "pending",
        }

    def list_share_requests(self, *, user: User) -> list[dict[str, Any]]:
        """List Share Requests."""
        requests = []
        for grant in self.db.grants_for_grantee(user.id):
            doc = self.db.get_document(grant.doc_id)
            requests.append(
                {
                    "grant_id": grant.id,
                    "doc_id": grant.doc_id,
                    "space": doc.space if doc else None,
                    "title": doc.title if doc else None,
                    "owner_id": grant.owner_id,
                    "created_at": grant.created_at,
                }
            )
        self._audit(user.id, "rag_list_share_requests", {"count": len(requests)})
        return requests

    def _expire_if_needed(self, grant_id: int) -> None:
        """Expire If Needed."""
        grant = self.db.get_grant(grant_id)
        if grant and grant.status == "pending":
            created = datetime.fromisoformat(grant.created_at)
            if datetime.now(UTC) - created > timedelta(days=self.settings.share_request_ttl_days):
                self.db.set_grant_status(grant_id, "declined")

    def accept_share(self, *, user: User, grant_id: int) -> None:
        """Accept Share."""
        grant = self.db.get_grant(grant_id)
        if grant is None or grant.grantee_id != user.id:
            raise NotFoundError(f"share request {grant_id} not found")
        self._expire_if_needed(grant_id)
        grant = self.db.get_grant(grant_id)
        if grant is None or grant.status != "pending":
            raise ConflictError("share request is no longer pending")
        self.db.set_grant_status(grant_id, "accepted")
        self.qdrant.set_shared_with(grant.doc_id, self.db.accepted_grantees(grant.doc_id))
        self._audit(user.id, "rag_accept_share", {"grant_id": grant_id, "doc_id": grant.doc_id})

    def decline_share(self, *, user: User, grant_id: int) -> None:
        """Decline Share."""
        grant = self.db.get_grant(grant_id)
        if grant is None or grant.grantee_id != user.id:
            raise NotFoundError(f"share request {grant_id} not found")
        if grant.status != "pending":
            raise ConflictError("share request is no longer pending")
        self.db.set_grant_status(grant_id, "declined")
        self._audit(user.id, "rag_decline_share", {"grant_id": grant_id, "doc_id": grant.doc_id})

    def revoke_share(self, *, user: User, doc_id: str, target_username: str) -> None:
        """Revoke Share."""
        self._require_owner(doc_id, user.id)
        target = self.db.get_user_by_username(target_username)
        if target is None:
            raise NotFoundError(f"user {target_username} not found")
        grant = self.db.active_grant(doc_id, target.id)
        if grant is None or grant.status != "accepted":
            raise NotFoundError("no accepted share for this user")
        self.db.set_grant_status(grant.id, "revoked")
        self.qdrant.set_shared_with(doc_id, self.db.accepted_grantees(doc_id))
        self._audit(user.id, "rag_revoke_share", {"doc_id": doc_id, "grant_id": grant.id})

    def unshare(self, *, user: User, doc_id: str) -> None:
        """Unshare."""
        grant = self.db.active_grant(doc_id, user.id)
        if grant is None or grant.status != "accepted":
            raise NotFoundError("no accepted share to leave")
        self.db.set_grant_status(grant.id, "revoked")
        self.qdrant.set_shared_with(doc_id, self.db.accepted_grantees(doc_id))
        self._audit(user.id, "rag_unshare", {"doc_id": doc_id, "grant_id": grant.id})

    # -- tokens (admin, used by CLI) -----------------------------------

    @staticmethod
    def generate_token() -> str:
        """Generate a new user token (shown once, stored hashed)."""
        return "rag_" + secrets.token_urlsafe(32)
