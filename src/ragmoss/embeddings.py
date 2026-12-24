"""Embedding clients for external services (vLLM, TEI, Ollama).

The embedding service is always external, configured by URL. The
default provider is OpenAI-compatible (``/v1/embeddings``), which
both vLLM and TEI expose.
"""

from __future__ import annotations

from typing import Protocol

import httpx

from .config import Settings
from .errors import EmbeddingError


class EmbeddingClient(Protocol):
    """Embedding Client."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts into vectors."""

    async def probe(self) -> int:
        """Probe the service and return the vector dimension."""


def _check_response(response: httpx.Response, what: str) -> httpx.Response:
    """Check Response."""
    if response.status_code >= 400:
        raise EmbeddingError(f"{what} failed: HTTP {response.status_code}: {response.text[:200]}")
    return response


class _BaseClient:
    """Base Client."""

    def __init__(self, settings: Settings) -> None:
        """Initialize the object."""
        if not settings.embedding_url:
            raise EmbeddingError("EMBEDDING_BASE_URL is not set")
        self._url = settings.embedding_url.rstrip("/")
        self._model = settings.embedding_model
        self._timeout = settings.embedding_timeout
        self._api_key = (
            settings.embedding_api_key.get_secret_value() if settings.embedding_api_key else None
        )

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts into vectors."""
        raise NotImplementedError

    def _client(self) -> httpx.AsyncClient:
        """Client."""
        # TLS is enabled by using an https:// URL; custom CA bundles
        # are supported for Qdrant only in v1.
        return httpx.AsyncClient(timeout=self._timeout, verify=True)

    def _headers(self) -> dict[str, str]:
        """Headers."""
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    async def probe(self) -> int:
        """Probe the service and return the vector dimension."""
        vectors = await self.embed(["probe"])
        if not vectors or not vectors[0]:
            raise EmbeddingError("embedding service returned an empty vector for the probe")
        return len(vectors[0])


class OpenAIEmbeddingClient(_BaseClient):
    """Open Aiembedding Client."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts into vectors."""
        if not texts:
            return []
        async with self._client() as client:
            response = _check_response(
                await client.post(
                    f"{self._url}/v1/embeddings",
                    headers=self._headers(),
                    json={"model": self._model, "input": texts},
                ),
                "embedding request",
            )
        data = response.json().get("data", [])
        ordered = sorted(data, key=lambda item: item.get("index", 0))
        vectors = [item["embedding"] for item in ordered]
        if len(vectors) != len(texts):
            raise EmbeddingError("embedding service returned the wrong number of vectors")
        return vectors


class TEIEmbeddingClient(_BaseClient):
    """Teiembedding Client."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts into vectors."""
        if not texts:
            return []
        async with self._client() as client:
            response = _check_response(
                await client.post(
                    f"{self._url}/embed",
                    headers=self._headers(),
                    json={"inputs": texts},
                ),
                "embedding request",
            )
        payload = response.json()
        if isinstance(payload, dict) and "embeddings" in payload:
            return payload["embeddings"]
        if isinstance(payload, list):
            return payload
        raise EmbeddingError("unexpected TEI response format")


class OllamaEmbeddingClient(_BaseClient):
    """Ollama Embedding Client."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts into vectors."""
        if not texts:
            return []
        async with self._client() as client:
            response = _check_response(
                await client.post(
                    f"{self._url}/api/embed",
                    headers=self._headers(),
                    json={"model": self._model, "input": texts},
                ),
                "embedding request",
            )
        embeddings = response.json().get("embeddings")
        if embeddings is None:
            raise EmbeddingError("unexpected Ollama response format")
        return embeddings


def build_embedding_client(settings: Settings) -> EmbeddingClient:
    """Build Embedding Client."""
    if settings.embedding_provider == "openai":
        return OpenAIEmbeddingClient(settings)
    if settings.embedding_provider == "tei":
        return TEIEmbeddingClient(settings)
    if settings.embedding_provider == "ollama":
        return OllamaEmbeddingClient(settings)
    raise EmbeddingError(f"unsupported embedding_provider: {settings.embedding_provider}")
