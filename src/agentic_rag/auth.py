"""Bearer-token verification for FastMCP."""

from __future__ import annotations

from fastmcp.server.auth import AccessToken, TokenVerifier

from .db import Database


class RagTokenVerifier(TokenVerifier):
    """Verifies ``rag_...`` tokens against the hashed SQLite store."""

    def __init__(self, db: Database) -> None:
        super().__init__()
        self._db = db

    async def verify_token(self, token: str) -> AccessToken | None:
        user = self._db.verify_token(token)
        if user is None:
            return None
        return AccessToken(
            token=token,
            client_id="rag-mcp",
            scopes=[],
            subject=user.id,
            claims={"user_id": user.id, "username": user.username},
        )
