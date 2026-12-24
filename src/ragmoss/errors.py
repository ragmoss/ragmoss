"""Domain errors. Kept free of framework imports."""


class RagError(Exception):
    """Base class for all expected, user-visible errors."""


class ValidationError(RagError):
    """Input is invalid (size, empty query, bad parameters)."""


class NotFoundError(RagError):
    """Document or user does not exist (or is not visible to the caller)."""


class PermissionDeniedError(RagError):
    """The caller is not allowed to perform this action."""


class ConflictError(RagError):
    """The requested state already exists or is in a conflicting state."""


class EmbeddingError(RagError):
    """The embedding service is unreachable or returned a bad response."""


class QdrantError(RagError):
    """Qdrant is unreachable or the collection schema does not match."""
