import httpx
import pytest
from conftest import FakeEmbedding
from pydantic import SecretStr

from ragmoss.config import Settings
from ragmoss.passwords import hash_password, verify_password
from ragmoss.server import create_app


@pytest.fixture()
def app_with_admin(settings, db, fake_qdrant, service, tmp_path):
    settings = Settings(
        qdrant_url="http://qdrant:6333",
        embedding_url="http://embedding:8001",
        embedding_model="m",
        embedding_dim=8,
        db_path=tmp_path / "rag.db",
        admin_token=SecretStr("admin-secret"),
    )
    return create_app(settings, db, fake_qdrant, FakeEmbedding(dim=8))  # type: ignore[arg-type]


@pytest.fixture()
def alice_with_password(db):
    return db.create_user("alice", password_hash=hash_password("secret123"))


async def _login(client, username="alice", password="secret123"):
    resp = await client.post("/ui/api/login", json={"username": username, "password": password})
    return resp.json()["csrf"]


async def test_password_change_flow(app_with_admin, db, alice_with_password):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_with_admin.http_app(path="/mcp")),
        base_url="http://test",
    ) as client:
        csrf = await _login(client)
        bad = await client.post(
            "/ui/api/password",
            headers={"x-csrf-token": csrf},
            json={"old_password": "wrong", "new_password": "newpass123"},
        )
        assert bad.status_code == 401
        ok = await client.post(
            "/ui/api/password",
            headers={"x-csrf-token": csrf},
            json={"old_password": "secret123", "new_password": "newpass123"},
        )
        assert ok.status_code == 200
        assert verify_password("newpass123", db.get_user(alice_with_password.id).password_hash)


async def test_delete_account_requires_phrase(app_with_admin, db, alice_with_password):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_with_admin.http_app(path="/mcp")),
        base_url="http://test",
    ) as client:
        csrf = await _login(client)
        bad = await client.post(
            "/ui/api/delete-account",
            headers={"x-csrf-token": csrf},
            json={"password": "secret123", "confirm": "nope"},
        )
        assert bad.status_code == 400
        ok = await client.post(
            "/ui/api/delete-account",
            headers={"x-csrf-token": csrf},
            json={
                "password": "secret123",
                "confirm": "Yes, i want to delete the account alice",
            },
        )
        assert ok.status_code == 200
        assert db.get_user(alice_with_password.id) is None


async def test_admin_create_disable_enable_delete(app_with_admin, db):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_with_admin.http_app(path="/mcp")),
        base_url="http://test",
    ) as client:
        login = await client.post("/admin/api/login", json={"token": "admin-secret"})
        assert login.status_code == 200
        csrf = login.json()["csrf"]
        created = await client.post(
            "/admin/api/users",
            headers={"x-csrf-token": csrf},
            json={"username": "bob", "password": "pw123456"},
        )
        assert created.status_code == 201
        user_id = created.json()["user_id"]
        assert (await client.post(
            f"/admin/api/users/{user_id}/disable", headers={"x-csrf-token": csrf}
        )).json()["status"] == "disabled"
        assert (await client.post(
            f"/admin/api/users/{user_id}/enable", headers={"x-csrf-token": csrf}
        )).json()["status"] == "active"
        deleted = await client.request(
            "DELETE",
            f"/admin/api/users/{user_id}",
            headers={"x-csrf-token": csrf},
            json={"confirm": "Yes, i want to delete the account bob"},
        )
        assert deleted.status_code == 200
        assert db.get_user(user_id) is None
