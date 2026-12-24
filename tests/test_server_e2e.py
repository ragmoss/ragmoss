import secrets
import threading

import httpx
import pytest
import uvicorn
from conftest import FakeEmbedding, FakeQdrant

from ragmoss.config import Settings
from ragmoss.db import Database
from ragmoss.server import create_app


@pytest.fixture()
def server(tmp_path):
    settings = Settings(
        qdrant_url="http://qdrant:6333",
        embedding_url="http://embedding:8001",
        embedding_model="test-model",
        embedding_dim=8,
        db_path=tmp_path / "rag.db",
        collection="rag_test",
        host="127.0.0.1",
        port=18765,
    )
    db = Database(settings.db_path)
    app = create_app(settings, db, FakeQdrant(), FakeEmbedding(dim=8))  # type: ignore[arg-type]
    http_app = app.http_app(path="/mcp")
    config = uvicorn.Config(http_app, host="127.0.0.1", port=18765, log_level="debug")
    srv = uvicorn.Server(config)
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    import socket

    for _ in range(100):
        try:
            with socket.create_connection(("127.0.0.1", 18765), timeout=0.2):
                break
        except OSError:
            thread.join(0.1)
    yield 18765, db, settings
    srv.should_exit = True
    thread.join(timeout=5)
    db.close()


def _token(db, user_id, scopes=None):
    token = "rag_" + secrets.token_urlsafe(24)
    db.create_token(user_id=user_id, token=token, label="e2e", scopes=scopes)
    return token


@pytest.fixture()
def admin_server(tmp_path):
    from pydantic import SecretStr

    settings = Settings(
        qdrant_url="http://qdrant:6333",
        embedding_url="http://embedding:8001",
        embedding_model="test-model",
        embedding_dim=8,
        db_path=tmp_path / "rag.db",
        collection="rag_test",
        host="127.0.0.1",
        port=18766,
        admin_token=SecretStr("admin-secret"),
    )
    db = Database(settings.db_path)
    app = create_app(settings, db, FakeQdrant(), FakeEmbedding(dim=8))  # type: ignore[arg-type]
    config = uvicorn.Config(
        app.http_app(path="/mcp"), host="127.0.0.1", port=18766, log_level="error"
    )
    srv = uvicorn.Server(config)
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    import socket

    for _ in range(100):
        try:
            with socket.create_connection(("127.0.0.1", 18766), timeout=0.2):
                break
        except OSError:
            thread.join(0.1)
    yield 18766, db
    srv.should_exit = True
    thread.join(timeout=5)
    db.close()


async def test_e2e_admin_tools(admin_server):
    from fastmcp import Client
    from fastmcp.client.auth.bearer import BearerAuth

    port, db = admin_server
    async with Client(f"http://127.0.0.1:{port}/mcp", auth=BearerAuth("admin-secret")) as client:
        await client.call_tool(
            "admin_create_user", {"username": "carol", "password": "pw123456"}
        )
        await client.call_tool("admin_list_users", {})
        await client.call_tool("admin_disable_user", {"username": "carol"})
        assert db.get_user_by_username("carol").status == "disabled"
        await client.call_tool("admin_enable_user", {"username": "carol"})
        assert db.get_user_by_username("carol").status == "active"


async def test_e2e_health_and_upload(server):
    port, db, _ = server
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        user = db.create_user("alice")
        token = _token(db, user.id)
        resp = await client.post(
            "/upload",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("a.md", b"# Hi\n\nHello upload.", "text/markdown")},
            data={"space": "notes"},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["chunks"] >= 1


async def test_e2e_mcp_store_search_and_scopes(server):
    from fastmcp import Client
    from fastmcp.client.auth.bearer import BearerAuth

    port, db, _ = server
    user = db.create_user("alice")
    token = _token(db, user.id, scopes=["upload", "read", "create_spaces"])
    async with Client(f"http://127.0.0.1:{port}/mcp", auth=BearerAuth(token)) as client:
        stored = await client.call_tool(
            "rag_store", {"text": "Quantum entanglement basics", "space": "physics"}
        )
        assert stored
        hits = await client.call_tool(
            "rag_search", {"query": "quantum", "space": "physics"}
        )
        assert hits
    # A read-only token must not store.
    token2 = _token(db, user.id, scopes=["read"])
    async with Client(f"http://127.0.0.1:{port}/mcp", auth=BearerAuth(token2)) as client:
        from fastmcp.exceptions import ToolError

        with pytest.raises(ToolError):
            await client.call_tool("rag_store", {"text": "x", "space": "physics"})
