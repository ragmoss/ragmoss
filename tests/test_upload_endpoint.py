import httpx
import pytest

from ragmoss.server import create_app


@pytest.fixture()
def app(settings, db, fake_qdrant, service):
    from ragmoss.embeddings import EmbeddingClient  # noqa: F401 - placeholder import guard

    return create_app(settings, db, fake_qdrant, _FakeEmbedding())


class _FakeEmbedding:
    async def embed(self, texts):
        import hashlib

        out = []
        for text in texts:
            digest = hashlib.sha256(text.encode()).digest()
            out.append([(digest[i % len(digest)] - 127.5) / 127.5 for i in range(8)])
        return out

    async def probe(self):
        return 8


async def test_upload_endpoint_stores_file(app, db, alice):
    import secrets

    token = "rag_" + secrets.token_urlsafe(24)
    db.create_token(user_id=alice.id, token=token, label="test")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app.http_app(path="/mcp")), base_url="http://test"
    ) as client:
        resp = await client.post(
            "/upload",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("notes.md", b"# Heading\n\nUpload via HTTP works.", "text/markdown")},
            data={"space": "notes"},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["chunks"] >= 1
    assert body["deduplicated"] is False


async def test_upload_endpoint_requires_token(app):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app.http_app(path="/mcp")), base_url="http://test"
    ) as client:
        resp = await client.post(
            "/upload",
            files={"file": ("notes.md", b"hi", "text/markdown")},
            data={"space": "notes"},
        )
    assert resp.status_code == 401
