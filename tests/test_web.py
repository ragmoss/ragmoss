import httpx
import pytest
from conftest import FakeEmbedding

from ragmoss.passwords import hash_password
from ragmoss.server import create_app


@pytest.fixture()
def app(settings, db, fake_qdrant, service):
    return create_app(settings, db, fake_qdrant, FakeEmbedding(dim=8))  # type: ignore[arg-type]


@pytest.fixture()
def alice_with_password(db):
    user = db.create_user("alice", password_hash=hash_password("secret123"))
    return user


async def _login(client, username="alice", password="secret123"):
    return await client.post("/ui/api/login", json={"username": username, "password": password})


async def test_ui_login_and_token_flow(app, db, alice_with_password):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app.http_app(path="/mcp")), base_url="http://test"
    ) as client:
        resp = await _login(client)
        assert resp.status_code == 200, resp.text
        csrf = resp.json()["csrf"]
        listing = await client.get("/ui/api/tokens")
        assert listing.status_code == 200
        created = await client.post(
            "/ui/api/tokens",
            headers={"x-csrf-token": csrf},
            json={"label": "ui-test", "scopes": ["read", "upload"]},
        )
        assert created.status_code == 201, created.text
        assert created.json()["token"].startswith("rag_")
        listing = await client.get("/ui/api/tokens")
        assert any(t["label"] == "ui-test" for t in listing.json())


async def test_ui_login_rejects_bad_password(app, db, alice_with_password):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app.http_app(path="/mcp")), base_url="http://test"
    ) as client:
        resp = await _login(client, password="wrong")
        assert resp.status_code == 401


async def test_admin_users_flow(app, db, alice_with_password):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app.http_app(path="/mcp")), base_url="http://test"
    ) as client:
        resp = await client.post(
            "/admin/api/login", json={"token": "not-the-admin-token"}
        )
        assert resp.status_code in (401, 403, 400)
        listing = await client.get("/admin/api/users")
        assert listing.status_code in (401, 403, 400)


async def test_ui_pages_render(app):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app.http_app(path="/mcp")), base_url="http://test"
    ) as client:
        assert (await client.get("/ui/")).status_code == 200
        assert (await client.get("/admin/")).status_code == 200
        assert (await client.get("/health")).json() == {"status": "ok"}
