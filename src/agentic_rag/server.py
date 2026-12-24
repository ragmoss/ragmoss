"""FastMCP server: tools, authentication, health endpoint.

Tools are thin wrappers over RagService. The authenticated user is
always taken from the verified token, never from tool arguments.
"""

from __future__ import annotations

import logging
from functools import wraps
from typing import Any

from fastmcp import FastMCP
from fastmcp.server.dependencies import get_access_token
from starlette.responses import JSONResponse

from .auth import RagTokenVerifier
from .config import Settings
from .db import Database, User
from .embeddings import EmbeddingClient
from .errors import RagError
from .qdrant_store import QdrantStore
from .service import RagService

logger = logging.getLogger(__name__)

INSTRUCTIONS = (
    "Self-hosted RAG memory for local AI agents. "
    "Search with rag_search before answering questions that may depend on "
    "stored knowledge, and save important facts with rag_store. "
    "Use the space argument to scope searches to a category."
)


def _current_user() -> User:
    token = get_access_token()
    if token is None or not token.claims:
        raise RuntimeError("authentication required")
    return User(
        id=token.claims["user_id"],
        username=token.claims.get("username", ""),
        created_at="",
    )


def create_app(
    settings: Settings,
    db: Database,
    qdrant: QdrantStore,
    embedding: EmbeddingClient,
) -> FastMCP:
    service = RagService(settings, db, qdrant, embedding)
    app = FastMCP("rag-mcp", instructions=INSTRUCTIONS, auth=RagTokenVerifier(db))

    @app.custom_route("/health", methods=["GET"])
    async def health(_request: Any) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    def _guard(fn):
        """Convert domain errors into MCP tool errors with clear text."""

        @wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return await fn(*args, **kwargs)
            except RagError as exc:
                raise RuntimeError(str(exc)) from exc

        return wrapper

    @app.tool(
        "rag_store",
        description=(
            "Store a document or text snippet in a space. The text is chunked, "
            "embedded and indexed. Re-uploading identical text is deduplicated."
        ),
    )
    @_guard
    async def rag_store(
        text: str,
        space: str,
        title: str | None = None,
        source: str | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        result = await service.store(
            user=_current_user(), text=text, space=space,
            title=title, source=source, tags=tags,
        )
        return {
            "doc_id": result.doc_id,
            "deduplicated": result.deduplicated,
            "chunks": result.chunks,
        }

    @app.tool(
        "rag_search",
        description=(
            "Search stored knowledge. Use space to restrict to one category. "
            "mode: hybrid (dense + BM25, default), dense, or keyword."
        ),
    )
    @_guard
    async def rag_search(
        query: str, space: str | None = None, top_k: int = 10, mode: str = "hybrid"
    ) -> list[dict[str, Any]]:
        hits = await service.search(
            user=_current_user(), query=query, space=space, top_k=top_k, mode=mode
        )
        return [
            {
                "score": hit.score, "doc_id": hit.doc_id,
                "chunk_index": hit.chunk_index, "text": hit.text,
                "heading_path": hit.heading_path, "space": hit.space,
                "title": hit.title,
            }
            for hit in hits
        ]

    @app.tool("rag_list_spaces", description="List spaces visible to the current user.")
    @_guard
    async def rag_list_spaces() -> list[str]:
        return service.list_spaces(user=_current_user())

    @app.tool(
        "rag_list_documents",
        description="List documents visible to the current user, optionally per space.",
    )
    @_guard
    async def rag_list_documents(space: str | None = None) -> list[dict[str, Any]]:
        return service.list_documents(user=_current_user(), space=space)

    @app.tool("rag_get_document", description="Fetch a full document by id, if visible.")
    @_guard
    async def rag_get_document(doc_id: str) -> dict[str, Any]:
        return service.get_document(user=_current_user(), doc_id=doc_id)

    @app.tool("rag_delete", description="Remove the current user's ownership of a document.")
    @_guard
    async def rag_delete(doc_id: str) -> dict[str, str]:
        service.delete(user=_current_user(), doc_id=doc_id)
        return {"status": "deleted", "doc_id": doc_id}

    @app.tool("rag_stats", description="Counts of visible documents and chunks per space.")
    @_guard
    async def rag_stats() -> dict[str, dict[str, int]]:
        return service.stats(user=_current_user())

    @app.tool(
        "rag_share",
        description="Ask another user to accept access to a document you own.",
    )
    @_guard
    async def rag_share(doc_id: str, target_username: str) -> dict[str, Any]:
        return service.share(user=_current_user(), doc_id=doc_id, target_username=target_username)

    @app.tool(
        "rag_list_share_requests",
        description="List pending share requests addressed to the current user.",
    )
    @_guard
    async def rag_list_share_requests() -> list[dict[str, Any]]:
        return service.list_share_requests(user=_current_user())

    @app.tool("rag_accept_share", description="Accept a pending share request.")
    @_guard
    async def rag_accept_share(grant_id: int) -> dict[str, str]:
        service.accept_share(user=_current_user(), grant_id=grant_id)
        return {"status": "accepted", "grant_id": str(grant_id)}

    @app.tool("rag_decline_share", description="Decline a pending share request.")
    @_guard
    async def rag_decline_share(grant_id: int) -> dict[str, str]:
        service.decline_share(user=_current_user(), grant_id=grant_id)
        return {"status": "declined", "grant_id": str(grant_id)}

    @app.tool(
        "rag_revoke_share",
        description="Revoke an accepted share (owner only).",
    )
    @_guard
    async def rag_revoke_share(doc_id: str, target_username: str) -> dict[str, str]:
        service.revoke_share(
            user=_current_user(), doc_id=doc_id, target_username=target_username
        )
        return {"status": "revoked", "doc_id": doc_id}

    @app.tool("rag_unshare", description="Leave a shared document (grantee only).")
    @_guard
    async def rag_unshare(doc_id: str) -> dict[str, str]:
        service.unshare(user=_current_user(), doc_id=doc_id)
        return {"status": "unshared", "doc_id": doc_id}

    return app
