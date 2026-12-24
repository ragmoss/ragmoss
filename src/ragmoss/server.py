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
from .web import register_web_routes

logger = logging.getLogger(__name__)

INSTRUCTIONS = (
    "Self-hosted RAG memory for local AI agents. "
    "Search with rag_search before answering questions that may depend on "
    "stored knowledge, and save important facts with rag_store. "
    "Use the space argument to scope searches to a category."
)


def _current_user() -> User:
    """Return the authenticated user from the current token."""
    token = get_access_token()
    if token is None or not token.claims:
        raise RuntimeError("authentication required")
    if token.claims.get("admin"):
        raise RuntimeError("admin token is not a user token")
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
    """Build the FastMCP application with all tools and web routes."""
    service = RagService(settings, db, qdrant, embedding)
    app = FastMCP(
        "ragmoss",
        instructions=INSTRUCTIONS,
        auth=RagTokenVerifier(
            db,
            admin_token=settings.admin_token.get_secret_value() if settings.admin_token else None,
        ),
    )

    @app.custom_route("/health", methods=["GET"])
    async def health(_request: Any) -> JSONResponse:
        """Health."""
        return JSONResponse({"status": "ok"})

    def _guard(fn):
        """Convert domain errors into MCP tool errors with clear text."""

        @wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            """Wrapper."""
            try:
                return await fn(*args, **kwargs)
            except RagError as exc:
                raise RuntimeError(str(exc)) from exc

        return wrapper

    @app.tool(
        "rag_upload_file",
        description=(
            "Upload a FILE (not text) into a space: PDF, .txt, .md, .docx, "
            ".odt, .html, .epub. Pass the raw file bytes as base64 plus the "
            "original filename (the extension decides the parser). The file is "
            "parsed (PDF keeps page numbers), chunked, embedded and indexed. "
            "Uploading identical content is deduplicated. Use this instead of "
            "rag_store for any file."
        ),
    )
    @_guard
    async def rag_upload_file(
        filename: str,
        content_base64: str,
        space: str,
        title: str | None = None,
        source: str | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        """Rag Upload File."""
        import base64 as _base64
        import binascii

        _require_scope("upload")
        if space not in service.list_spaces(user=_current_user()):
            _require_scope("create_spaces")
        try:
            data = _base64.b64decode(content_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise RuntimeError("content_base64 is not valid base64") from exc
        result = await service.ingest_bytes(
            user=_current_user(),
            filename=filename,
            data=data,
            space=space,
            title=title,
            source=source,
            tags=tags,
        )
        return {
            "doc_id": result.doc_id,
            "deduplicated": result.deduplicated,
            "chunks": result.chunks,
        }

    @app.tool(
        "rag_store",
        description=(
            "Store PLAIN TEXT (no files) into a space: chunked, embedded and "
            "indexed. Re-uploading identical text is deduplicated. For PDF or "
            "any file use rag_upload_file instead."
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
        """Rag Store."""
        _require_scope("upload")
        if space not in service.list_spaces(user=_current_user()):
            _require_scope("create_spaces")
        result = await service.store(
            user=_current_user(),
            text=text,
            space=space,
            title=title,
            source=source,
            tags=tags,
        )
        return {
            "doc_id": result.doc_id,
            "deduplicated": result.deduplicated,
            "chunks": result.chunks,
        }

    @app.tool(
        "rag_search",
        description=(
            "Search already-stored knowledge (not upload). "
            "Use space to restrict to one category. "
            "mode: hybrid (dense + BM25, default), dense, or keyword. "
            "visibility: all (default), mine (own only), or shared (shared-in only). "
            "spaces: search several spaces at once (overrides space)."
        ),
    )
    @_guard
    async def rag_search(
        query: str,
        space: str | None = None,
        top_k: int = 10,
        mode: str = "hybrid",
        visibility: str = "all",
        spaces: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Rag Search."""
        _require_scope("read")
        hits = await service.search(
            user=_current_user(),
            query=query,
            space=space,
            top_k=top_k,
            mode=mode,
            visibility=visibility,
            spaces=spaces,
        )
        return [
            {
                "score": hit.score,
                "doc_id": hit.doc_id,
                "chunk_index": hit.chunk_index,
                "text": hit.text,
                "heading_path": hit.heading_path,
                "space": hit.space,
                "title": hit.title,
            }
            for hit in hits
        ]

    @app.tool(
        "rag_list_spaces",
        description=(
            "List the spaces visible to the current user "
            "(pick a space before storing/searching)."
        ),
    )
    @_guard
    async def rag_list_spaces() -> list[str]:
        """Rag List Spaces."""
        _require_scope("read")
        return service.list_spaces(user=_current_user())

    @app.tool(
        "rag_list_documents",
        description=(
            "List document metadata (id, title, space, chunk count) visible to "
            "the current user, optionally filtered per space. Use "
            "rag_get_document for the full text."
        ),
    )
    @_guard
    async def rag_list_documents(space: str | None = None) -> list[dict[str, Any]]:
        """Rag List Documents."""
        _require_scope("read")
        return service.list_documents(user=_current_user(), space=space)

    @app.tool(
        "rag_get_document",
        description="Fetch the full text of one document by id, if visible to the current user.",
    )
    @_guard
    async def rag_get_document(doc_id: str) -> dict[str, Any]:
        """Rag Get Document."""
        _require_scope("read")
        return service.get_document(user=_current_user(), doc_id=doc_id)

    @app.tool(
        "rag_delete",
        description=(
            "Remove the current user's ownership of a document. If you are the "
            "only owner, the document is deleted for everyone; if others own "
            "it, it stays for them."
        ),
    )
    @_guard
    async def rag_delete(doc_id: str) -> dict[str, str]:
        """Rag Delete."""
        _require_scope("delete")
        service.delete(user=_current_user(), doc_id=doc_id)
        return {"status": "deleted", "doc_id": doc_id}

    @app.tool(
        "rag_stats",
        description=(
            "Counts of visible documents and chunks per space "
            "(storage overview only, no content)."
        ),
    )
    @_guard
    async def rag_stats() -> dict[str, dict[str, int]]:
        """Rag Stats."""
        _require_scope("read")
        return service.stats(user=_current_user())

    @app.tool(
        "rag_share",
        description=(
            "Ask another user (by username) to accept access to a document you "
            "own. The document appears to them only after they accept with "
            "rag_accept_share."
        ),
    )
    @_guard
    async def rag_share(doc_id: str, target_username: str) -> dict[str, Any]:
        """Rag Share."""
        _require_scope("share")
        return service.share(user=_current_user(), doc_id=doc_id, target_username=target_username)

    @app.tool(
        "rag_list_share_requests",
        description=(
            "List pending share requests addressed to the current user "
            "(documents others shared with you, awaiting accept/decline)."
        ),
    )
    @_guard
    async def rag_list_share_requests() -> list[dict[str, Any]]:
        """Rag List Share Requests."""
        _require_scope("accept")
        return service.list_share_requests(user=_current_user())

    @app.tool(
        "rag_accept_share",
        description="Accept a pending share request by grant_id (from rag_list_share_requests).",
    )
    @_guard
    async def rag_accept_share(grant_id: int) -> dict[str, str]:
        """Rag Accept Share."""
        _require_scope("accept")
        service.accept_share(user=_current_user(), grant_id=grant_id)
        return {"status": "accepted", "grant_id": str(grant_id)}

    @app.tool(
        "rag_decline_share",
        description="Decline a pending share request by grant_id.",
    )
    @_guard
    async def rag_decline_share(grant_id: int) -> dict[str, str]:
        """Rag Decline Share."""
        _require_scope("accept")
        service.decline_share(user=_current_user(), grant_id=grant_id)
        return {"status": "declined", "grant_id": str(grant_id)}

    @app.tool(
        "rag_revoke_share",
        description=(
            "Revoke an accepted share (owner only): the target user loses "
            "read access to the document."
        ),
    )
    @_guard
    async def rag_revoke_share(doc_id: str, target_username: str) -> dict[str, str]:
        """Rag Revoke Share."""
        _require_scope("share")
        service.revoke_share(user=_current_user(), doc_id=doc_id, target_username=target_username)
        return {"status": "revoked", "doc_id": doc_id}

    def _require_admin() -> None:
        """Admin tools are authorized by the startup admin token only."""
        token = get_access_token()
        if token is None or not token.claims.get("admin"):
            raise RuntimeError("admin token required")

    def _require_scope(scope: str) -> None:
        """Enforce a token capability scope. Legacy tokens (scopes=None) pass."""
        token = get_access_token()
        if token is None or not token.claims:
            raise RuntimeError("authentication required")
        scopes = token.claims.get("scopes")
        if scopes is not None and scope not in scopes:
            raise RuntimeError(f"token lacks scope: {scope}")

    @app.tool(
        "admin_create_user",
        description=(
            "Admin only: create a user. The password hash is set only here, once, at creation."
        ),
    )
    @_guard
    async def admin_create_user(
        username: str, password_hash: str | None = None, password: str | None = None
    ) -> dict[str, str]:
        """Admin Create User."""
        _require_admin()
        if db.get_user_by_username(username) is not None:
            raise RuntimeError(f"user {username} already exists")
        if password_hash and password:
            raise RuntimeError("pass either password_hash or password, not both")
        if password:
            from .passwords import hash_password

            password_hash = hash_password(password)
        user = db.create_user(username, password_hash=password_hash)
        db.audit(user_id=None, tool="admin_create_user", details={"username": username})
        return {"user_id": user.id, "username": user.username}

    @app.tool(
        "admin_disable_user", description="Admin only: disable a user (all tokens stop working)."
    )
    @_guard
    async def admin_disable_user(username: str) -> dict[str, str]:
        """Admin Disable User."""
        _require_admin()
        user = db.get_user_by_username(username)
        if user is None:
            raise RuntimeError(f"user {username} not found")
        db.set_user_status(user.id, "disabled")
        db.audit(user_id=None, tool="admin_disable_user", details={"username": username})
        return {"status": "disabled", "username": username}

    @app.tool("admin_enable_user", description="Admin only: re-enable a user.")
    @_guard
    async def admin_enable_user(username: str) -> dict[str, str]:
        """Admin Enable User."""
        _require_admin()
        user = db.get_user_by_username(username)
        if user is None:
            raise RuntimeError(f"user {username} not found")
        db.set_user_status(user.id, "active")
        db.audit(user_id=None, tool="admin_enable_user", details={"username": username})
        return {"status": "active", "username": username}

    @app.tool(
        "admin_list_users",
        description="Admin only (startup admin token): list users.",
    )
    @_guard
    async def admin_list_users() -> list[dict[str, str]]:
        """Admin List Users."""
        _require_admin()
        return [{"user_id": u.id, "username": u.username} for u in db.list_users()]

    @app.tool(
        "rag_unshare",
        description=(
            "Leave a shared document (grantee only): drop read access you "
            "were granted, without deleting anything."
        ),
    )
    @_guard
    async def rag_unshare(doc_id: str) -> dict[str, str]:
        """Rag Unshare."""
        _require_scope("accept")
        service.unshare(user=_current_user(), doc_id=doc_id)
        return {"status": "unshared", "doc_id": doc_id}

    register_web_routes(app, settings, db, service)
    return app
