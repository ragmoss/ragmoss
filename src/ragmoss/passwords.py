"""Password hashing (argon2) and token scope definitions."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_HASHER = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a password with argon2."""
    return _HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against an argon2 hash."""
    try:
        return _HASHER.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


# Token capability scopes. ``None`` in the database means legacy
# token with all scopes (created before scoping existed).
ALL_SCOPES = (
    "create_spaces",
    "upload",
    "read",
    "delete",
    "share",
    "accept",
)
DEFAULT_SCOPES = ALL_SCOPES
