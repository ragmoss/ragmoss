"""SQLite control plane: users, tokens, documents, shares, audit.

Only parameterized queries, WAL, foreign keys on. The database file
is the source of truth for documents and sharing; Qdrant is a
search projection. SQLite and Qdrant are not transactional together,
so ingestion is two-phase (pending -> indexed) with reconciliation.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    label TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY,
    content_hash TEXT NOT NULL,
    embedding_model TEXT NOT NULL,
    embedding_dim INTEGER NOT NULL,
    space TEXT NOT NULL,
    title TEXT,
    source TEXT,
    tags_json TEXT NOT NULL DEFAULT '[]',
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_documents_hash_model
    ON documents(content_hash, embedding_model);
CREATE TABLE IF NOT EXISTS document_owners (
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (doc_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_document_owners_user ON document_owners(user_id);
CREATE TABLE IF NOT EXISTS chunks (
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    heading_path_json TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (doc_id, chunk_index)
);
CREATE TABLE IF NOT EXISTS share_grants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    grantee_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    decided_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_share_grants_grantee ON share_grants(grantee_id, status);
CREATE INDEX IF NOT EXISTS idx_share_grants_doc ON share_grants(doc_id);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    tool TEXT NOT NULL,
    created_at TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}'
);
"""


def _now() -> str:
    """Now."""
    return datetime.now(UTC).isoformat()


def hash_token(token: str) -> str:
    """SHA-256 hash of a token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class User:
    """User."""

    id: str
    username: str
    created_at: str
    password_hash: str | None = None
    status: str = "active"


@dataclass(frozen=True)
class TokenRecord:
    """Token Record."""

    id: int
    user_id: str
    label: str | None
    created_at: str
    expires_at: str | None
    revoked_at: str | None
    scopes: list[str] | None = None
    prefix: str | None = None


@dataclass(frozen=True)
class Document:
    """Document."""

    doc_id: str
    content_hash: str
    embedding_model: str
    embedding_dim: int
    space: str
    title: str | None
    source: str | None
    tags: list[str] = field(default_factory=list)
    text: str = ""
    status: str = "pending"
    created_at: str = ""
    updated_at: str = ""


@dataclass(frozen=True)
class ChunkRow:
    """Chunk Row."""

    doc_id: str
    chunk_index: int
    text: str
    heading_path: tuple[str, ...] = field(default_factory=tuple)
    page: int | None = None


@dataclass(frozen=True)
class ShareGrant:
    """Share Grant."""

    id: int
    doc_id: str
    owner_id: str
    grantee_id: str
    status: str
    created_at: str
    decided_at: str | None = None


class Database:
    """Database."""

    def __init__(self, path: Path | str) -> None:
        """Initialize the object."""
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA synchronous = NORMAL")
        self._conn.execute("PRAGMA busy_timeout = 5000")
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        self._migrate()

    def _migrate(self) -> None:
        """Migrate."""
        version = self._conn.execute("PRAGMA user_version").fetchone()[0]
        if version < 1:
            with self._lock:
                self._conn.executescript(_SCHEMA)
                self._conn.execute("PRAGMA user_version = 1")
                self._conn.commit()
                version = 1
        if version < 2:
            with self._lock:
                self._conn.execute("ALTER TABLE chunks ADD COLUMN page INTEGER")
                self._conn.execute("PRAGMA user_version = 2")
                self._conn.commit()
                version = 2
        if version < 3:
            with self._lock:
                self._conn.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
                self._conn.execute(
                    "ALTER TABLE users ADD COLUMN status TEXT NOT NULL DEFAULT 'active'"
                )
                self._conn.execute("ALTER TABLE tokens ADD COLUMN scopes_json TEXT")
                self._conn.execute("ALTER TABLE tokens ADD COLUMN prefix TEXT")
                self._conn.execute(
                    """CREATE TABLE IF NOT EXISTS sessions (
                        id TEXT PRIMARY KEY,
                        user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
                        is_admin INTEGER NOT NULL DEFAULT 0,
                        csrf_token TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL
                    )"""
                )
                self._conn.execute("PRAGMA user_version = 3")
                self._conn.commit()
                version = 3
        if version < 4:
            with self._lock:
                cols = {r[1] for r in self._conn.execute("PRAGMA table_info(tokens)")}
                if "prefix" not in cols:
                    self._conn.execute("ALTER TABLE tokens ADD COLUMN prefix TEXT")
                self._conn.execute("PRAGMA user_version = 4")
                self._conn.commit()

    def close(self) -> None:
        """Close."""
        with self._lock:
            self._conn.close()

    # -- users / tokens -------------------------------------------------

    def create_user(self, username: str, password_hash: str | None = None) -> User:
        """Create User."""
        user_id = str(uuid4())
        with self._lock:
            self._conn.execute(
                "INSERT INTO users (id, username, created_at, password_hash, status)"
                " VALUES (?, ?, ?, ?, 'active')",
                (user_id, username, _now(), password_hash),
            )
            self._conn.commit()
        return User(id=user_id, username=username, created_at=_now(), password_hash=password_hash)

    def get_user(self, user_id: str) -> User | None:
        """Get User."""
        row = self._conn.execute(
            "SELECT id, username, created_at, password_hash, status FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return User(**dict(row)) if row else None

    def get_user_by_username(self, username: str) -> User | None:
        """Get User By Username."""
        row = self._conn.execute(
            "SELECT id, username, created_at, password_hash, status FROM users WHERE username = ?",
            (username,),
        ).fetchone()
        return User(**dict(row)) if row else None

    def set_user_status(self, user_id: str, status: str) -> None:
        """Set User Status."""
        with self._lock:
            self._conn.execute("UPDATE users SET status = ? WHERE id = ?", (status, user_id))
            self._conn.commit()

    def set_password_hash(self, user_id: str, password_hash: str) -> None:
        """Set Password Hash."""
        with self._lock:
            self._conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (password_hash, user_id),
            )
            self._conn.commit()

    def delete_user(self, user_id: str) -> None:
        """Delete the user row; tokens/ownership/grants cascade."""
        with self._lock:
            self._conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            self._conn.commit()

    def owned_document_ids(self, user_id: str) -> list[str]:
        """Owned Document Ids."""
        rows = self._conn.execute(
            "SELECT doc_id FROM document_owners WHERE user_id = ? ORDER BY doc_id",
            (user_id,),
        ).fetchall()
        return [r["doc_id"] for r in rows]

    def list_users(self) -> list[User]:
        """List Users."""
        rows = self._conn.execute(
            "SELECT id, username, created_at, password_hash, status FROM users ORDER BY username"
        ).fetchall()
        return [User(**dict(r)) for r in rows]

    def create_token(
        self,
        *,
        user_id: str,
        token: str,
        label: str | None = None,
        expires_days: int | None = None,
        scopes: list[str] | None = None,
    ) -> TokenRecord:
        """Create Token."""
        expires_at = None
        if expires_days is not None:
            expires_at = (datetime.now(UTC) + timedelta(days=expires_days)).isoformat()
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO tokens (user_id, token_hash, label, "
                "created_at, expires_at, scopes_json, prefix)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    user_id,
                    hash_token(token),
                    label,
                    _now(),
                    expires_at,
                    json.dumps(scopes) if scopes is not None else None,
                    token[:12],
                ),
            )
            self._conn.commit()
        return TokenRecord(
            id=int(cur.lastrowid or 0),
            user_id=user_id,
            label=label,
            created_at=_now(),
            expires_at=expires_at,
            revoked_at=None,
            scopes=scopes,
            prefix=token[:12],
        )

    def verify_token(self, token: str) -> User | None:
        """Verify a bearer token."""
        row = self._conn.execute(
            """SELECT u.id, u.username, u.created_at, u.password_hash, u.status
               FROM tokens t JOIN users u ON u.id = t.user_id
               WHERE t.token_hash = ? AND t.revoked_at IS NULL AND u.status = 'active'
                 AND (t.expires_at IS NULL OR t.expires_at > ?)""",
            (hash_token(token), _now()),
        ).fetchone()
        return User(**dict(row)) if row else None

    def scopes_for_token(self, token: str) -> list[str] | None:
        """Scopes for a token; None means legacy token (all scopes)."""
        row = self._conn.execute(
            "SELECT scopes_json FROM tokens WHERE token_hash = ? AND revoked_at IS NULL",
            (hash_token(token),),
        ).fetchone()
        if row is None or row["scopes_json"] is None:
            return None
        return json.loads(row["scopes_json"])

    def revoke_token(self, token_id: int) -> bool:
        """Revoke Token."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE tokens SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
                (_now(), token_id),
            )
            self._conn.commit()
        return cur.rowcount == 1

    def list_tokens(self, user_id: str | None = None) -> list[TokenRecord]:
        """List Tokens."""
        query = (
            "SELECT id, user_id, label, created_at, expires_at, revoked_at, scopes_json, prefix"
            " FROM tokens WHERE user_id = ? ORDER BY id"
        )
        params: tuple[Any, ...] = (user_id,) if user_id else ()
        if not user_id:
            query = query.replace("WHERE user_id = ?", "")
        rows = self._conn.execute(query, params).fetchall()
        records = []
        for r in rows:
            data = dict(r)
            data["scopes"] = (
                json.loads(data.pop("scopes_json")) if data.get("scopes_json") else None
            )
            records.append(TokenRecord(**data))
        return records

    # -- web sessions ---------------------------------------------------

    def create_session(
        self, *, user_id: str | None, is_admin: bool, ttl_minutes: int = 30
    ) -> tuple[str, str]:
        """Create a web session and return its id and CSRF token."""
        session_id = str(uuid4())
        csrf = str(uuid4())
        expires = (datetime.now(UTC) + timedelta(minutes=ttl_minutes)).isoformat()
        with self._lock:
            self._conn.execute(
                "INSERT INTO sessions (id, user_id, is_admin, csrf_token, created_at, expires_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (session_id, user_id, 1 if is_admin else 0, csrf, _now(), expires),
            )
            self._conn.commit()
        return session_id, csrf

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        """Get Session."""
        row = self._conn.execute(
            "SELECT * FROM sessions WHERE id = ? AND expires_at > ?", (session_id, _now())
        ).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["is_admin"] = bool(data["is_admin"])
        return data

    def delete_session(self, session_id: str) -> None:
        """Delete Session."""
        with self._lock:
            self._conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            self._conn.commit()

    # -- documents -----------------------------------------------------

    def find_by_hash(self, *, content_hash: str, embedding_model: str) -> Document | None:
        """Find By Hash."""
        row = self._conn.execute(
            """SELECT * FROM documents
               WHERE content_hash = ? AND embedding_model = ? AND status = 'indexed'
               ORDER BY created_at DESC LIMIT 1""",
            (content_hash, embedding_model),
        ).fetchone()
        return self._to_document(row) if row else None

    def insert_document_pending(
        self,
        *,
        doc_id: str,
        content_hash: str,
        embedding_model: str,
        embedding_dim: int,
        space: str,
        title: str | None,
        source: str | None,
        tags: list[str],
        text: str,
    ) -> None:
        """Insert Document Pending."""
        with self._lock:
            self._conn.execute(
                """INSERT INTO documents
                   (doc_id, content_hash, embedding_model, embedding_dim, space,
                    title, source, tags_json, text, status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
                (
                    doc_id,
                    content_hash,
                    embedding_model,
                    embedding_dim,
                    space,
                    title,
                    source,
                    json.dumps(tags),
                    text,
                    _now(),
                    _now(),
                ),
            )
            self._conn.commit()

    def replace_chunks(self, doc_id: str, chunks: list[ChunkRow]) -> None:
        """Replace Chunks."""
        with self._lock:
            self._conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
            self._conn.executemany(
                "INSERT INTO chunks (doc_id, chunk_index, text, heading_path_json, page)"
                " VALUES (?, ?, ?, ?, ?)",
                [
                    (
                        c.doc_id,
                        c.chunk_index,
                        c.text,
                        json.dumps(list(c.heading_path)),
                        c.page,
                    )
                    for c in chunks
                ],
            )
            self._conn.commit()

    def set_status(self, doc_id: str, status: str) -> None:
        """Set Status."""
        with self._lock:
            self._conn.execute(
                "UPDATE documents SET status = ?, updated_at = ? WHERE doc_id = ?",
                (status, _now(), doc_id),
            )
            self._conn.commit()

    def get_document(self, doc_id: str) -> Document | None:
        """Get Document."""
        row = self._conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        return self._to_document(row) if row else None

    def get_chunks(self, doc_id: str) -> list[ChunkRow]:
        """Get Chunks."""
        rows = self._conn.execute(
            "SELECT doc_id, chunk_index, text, heading_path_json, page FROM chunks"
            " WHERE doc_id = ? ORDER BY chunk_index",
            (doc_id,),
        ).fetchall()
        return [
            ChunkRow(
                doc_id=r["doc_id"],
                chunk_index=r["chunk_index"],
                text=r["text"],
                heading_path=tuple(json.loads(r["heading_path_json"])),
                page=r["page"],
            )
            for r in rows
        ]

    def add_owner(self, doc_id: str, user_id: str) -> None:
        """Add Owner."""
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO document_owners (doc_id, user_id) VALUES (?, ?)",
                (doc_id, user_id),
            )
            self._conn.commit()

    def remove_owner(self, doc_id: str, user_id: str) -> None:
        """Remove Owner."""
        with self._lock:
            self._conn.execute(
                "DELETE FROM document_owners WHERE doc_id = ? AND user_id = ?",
                (doc_id, user_id),
            )
            self._conn.commit()

    def owners_of(self, doc_id: str) -> list[str]:
        """Owners Of."""
        rows = self._conn.execute(
            "SELECT user_id FROM document_owners WHERE doc_id = ? ORDER BY user_id",
            (doc_id,),
        ).fetchall()
        return [r["user_id"] for r in rows]

    def is_owner(self, doc_id: str, user_id: str) -> bool:
        """Is Owner."""
        return (
            self._conn.execute(
                "SELECT 1 FROM document_owners WHERE doc_id = ? AND user_id = ?",
                (doc_id, user_id),
            ).fetchone()
            is not None
        )

    def pending_documents(self) -> list[Document]:
        """Pending Documents."""
        rows = self._conn.execute(
            "SELECT * FROM documents WHERE status = 'pending' ORDER BY created_at"
        ).fetchall()
        return [self._to_document(r) for r in rows]

    def visible_documents(self, user_id: str, space: str | None = None) -> list[Document]:
        """Visible Documents."""
        params: list[Any] = []
        query = """SELECT d.* FROM documents d WHERE d.status = 'indexed' AND (
                    EXISTS (SELECT 1 FROM document_owners o
                            WHERE o.doc_id = d.doc_id AND o.user_id = ?)
                    OR EXISTS (SELECT 1 FROM share_grants g
                                WHERE g.doc_id = d.doc_id AND g.grantee_id = ?
                                  AND g.status = 'accepted'))"""
        params.extend([user_id, user_id])
        if space:
            query += " AND d.space = ?"
            params.append(space)
        query += " ORDER BY d.created_at DESC"
        rows = self._conn.execute(query, params).fetchall()
        return [self._to_document(r) for r in rows]

    def delete_document_row(self, doc_id: str) -> None:
        """Delete Document Row."""
        with self._lock:
            self._conn.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))
            self._conn.commit()

    def stats_for(self, user_id: str) -> dict[str, dict[str, int]]:
        """Stats For."""
        docs = self.visible_documents(user_id)
        stats: dict[str, dict[str, int]] = {}
        for doc in docs:
            entry = stats.setdefault(doc.space, {"documents": 0, "chunks": 0})
            entry["documents"] += 1
            entry["chunks"] += len(self.get_chunks(doc.doc_id))
        return stats

    @staticmethod
    def _to_document(row: sqlite3.Row) -> Document:
        """To Document."""
        data = dict(row)
        return Document(
            doc_id=data["doc_id"],
            content_hash=data["content_hash"],
            embedding_model=data["embedding_model"],
            embedding_dim=data["embedding_dim"],
            space=data["space"],
            title=data["title"],
            source=data["source"],
            tags=json.loads(data["tags_json"]),
            text=data["text"],
            status=data["status"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
        )

    # -- sharing -------------------------------------------------------

    def create_grant(self, *, doc_id: str, owner_id: str, grantee_id: str) -> ShareGrant:
        """Create Grant."""
        with self._lock:
            cur = self._conn.execute(
                """INSERT INTO share_grants (doc_id, owner_id, grantee_id, status, created_at)
                   VALUES (?, ?, ?, 'pending', ?)""",
                (doc_id, owner_id, grantee_id, _now()),
            )
            self._conn.commit()
        return ShareGrant(
            id=int(cur.lastrowid or 0),
            doc_id=doc_id,
            owner_id=owner_id,
            grantee_id=grantee_id,
            status="pending",
            created_at=_now(),
        )

    def get_grant(self, grant_id: int) -> ShareGrant | None:
        """Get Grant."""
        row = self._conn.execute("SELECT * FROM share_grants WHERE id = ?", (grant_id,)).fetchone()
        return ShareGrant(**dict(row)) if row else None

    def active_grant(self, doc_id: str, grantee_id: str) -> ShareGrant | None:
        """Active Grant."""
        row = self._conn.execute(
            """SELECT * FROM share_grants WHERE doc_id = ? AND grantee_id = ?
               AND status IN ('pending', 'accepted')
               ORDER BY id DESC LIMIT 1""",
            (doc_id, grantee_id),
        ).fetchone()
        return ShareGrant(**dict(row)) if row else None

    def set_grant_status(self, grant_id: int, status: str) -> None:
        """Set Grant Status."""
        with self._lock:
            self._conn.execute(
                "UPDATE share_grants SET status = ?, decided_at = ? WHERE id = ?",
                (status, _now(), grant_id),
            )
            self._conn.commit()

    def grants_for_grantee(self, user_id: str) -> list[ShareGrant]:
        """Grants For Grantee."""
        rows = self._conn.execute(
            "SELECT * FROM share_grants WHERE grantee_id = ? AND status = 'pending'"
            " ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
        return [ShareGrant(**dict(r)) for r in rows]

    def accepted_grantees(self, doc_id: str) -> list[str]:
        """Accepted Grantees."""
        rows = self._conn.execute(
            "SELECT DISTINCT grantee_id FROM share_grants WHERE doc_id = ? AND status = 'accepted'",
            (doc_id,),
        ).fetchall()
        return [r["grantee_id"] for r in rows]

    def cancel_grants_for_document(self, doc_id: str) -> None:
        """Cancel Grants For Document."""
        with self._lock:
            self._conn.execute(
                "UPDATE share_grants SET status = 'revoked', decided_at = ?"
                " WHERE doc_id = ? AND status IN ('pending', 'accepted')",
                (_now(), doc_id),
            )
            self._conn.commit()

    # -- audit ---------------------------------------------------------

    def audit(self, *, user_id: str | None, tool: str, details: dict[str, Any]) -> None:
        """Audit."""
        with self._lock:
            self._conn.execute(
                "INSERT INTO audit (user_id, tool, created_at, details_json) VALUES (?, ?, ?, ?)",
                (user_id, tool, _now(), json.dumps(details)),
            )
            self._conn.commit()
