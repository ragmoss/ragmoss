"""Bearer-token verification for FastMCP."""

from __future__ import annotations

import secrets

from fastmcp.server.auth import AccessToken, TokenVerifier

from .db import Database


class RagTokenVerifier(TokenVerifier):
    """Verifies ``rag_...`` tokens against the hashed SQLite store.

    The startup admin token is accepted as a special identity
    (``claims={"admin": True}``) so admin tools can run through the
    same middleware; it is never a user token.
    """

    def __init__(self, db: Database, admin_token: str | None = None) -> None:
        """Initialize the object."""
        super().__init__()
        self._db = db
        self._admin_token = admin_token

    async def verify_token(self, token: str) -> AccessToken | None:
        """Verify a bearer token."""
        if self._admin_token and secrets.compare_digest(token, self._admin_token):
            return AccessToken(
                token=token,
                client_id="ragmoss",
                scopes=[],
                subject="admin",
                claims={"admin": True},
            )
        user = self._db.verify_token(token)
        if user is None:
            return None
        scopes = self._db.scopes_for_token(token)
        return AccessToken(
            token=token,
            client_id="ragmoss",
            scopes=scopes or [],
            subject=user.id,
            claims={
                "user_id": user.id,
                "username": user.username,
                "scopes": scopes,
            },
        )
