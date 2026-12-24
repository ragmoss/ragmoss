# ruff: noqa: E501  (embedded HTML/JS strings)
"""Minimal web UIs on the same port as MCP.

User UI: password login, own tokens, password change, account
deletion. Admin UI: account management only (create, disable,
enable, delete) — never data, tokens, or passwords of others.
"""

from __future__ import annotations

import secrets
from typing import Any

from fastmcp import FastMCP
from starlette.responses import HTMLResponse, JSONResponse, Response

from .config import Settings
from .db import Database
from .errors import RagError
from .passwords import ALL_SCOPES, hash_password, verify_password
from .service import RagService

_USER_HTML = """
<!doctype html><meta charset="utf-8"><title>Ragmoss</title>
<h1>Ragmoss</h1>
<section id="login"><h2>Login</h2>
<form id="loginForm"><label>Username <input name="username"></label>
<label>Password <input name="password" type="password"></label>
<button>Login</button></form></section>
<section id="app" hidden>
<h2>Your tokens</h2>
<ul id="tokens"></ul>
<form id="issueForm"><fieldset><legend>Scopes</legend>
</fieldset>
"""
_ADMIN_HTML = """
<!doctype html><meta charset="utf-8"><title>Ragmoss admin</title>
<h1>Ragmoss admin</h1>
<section id="login"><h2>Admin login</h2>
<form id="loginForm"><label>Admin token <input name="token" type="password"></label>
<button>Login</button></form></section>
<section id="app" hidden>
<h2>Users</h2><ul id="users"></ul>
<form id="createForm"><label>Username <input name="username"></label>
<label>Password hash <input name="password_hash"></label>
<label>Password (bootstrap only) <input name="password" type="password"></label>
<button>Create user</button></form>
</section>
<script>
async function api(path, opts={}) {
  const r = await fetch(path, {credentials:'same-origin', headers:{'Content-Type':'application/json', ...(opts.headers||{})}, ...opts});
  const data = await r.json().catch(()=>({}));
  if (!r.ok) throw new Error(data.detail || r.statusText);
  return data;
}
</script>
"""


def _user_html() -> str:
    """User Html."""
    checkboxes = "".join(
        f'<label><input type="checkbox" name="scopes" value="{s}"> {s}</label><br>'
        for s in ALL_SCOPES
    )
    return (
        _USER_HTML.replace(
            "</fieldset>",
            checkboxes
            + '</fieldset><label>Label <input name="label"></label><button>Issue token</button></form>',
        )
        + """
<h2>Change password</h2>
<form id="pwForm"><label>Old password <input name="old" type="password"></label>
<label>New password <input name="new" type="password"></label><button>Change</button></form>
<h2>Delete account</h2>
<form id="delForm"><label>Password <input name="password" type="password"></label>
<label>Confirmation <input name="confirm"></label><button>Delete my account</button></form>
<script>
async function api(path, opts={}) {
  const r = await fetch(path, {credentials:'same-origin', headers:{'Content-Type':'application/json', ...(opts.headers||{})}, ...opts});
  const data = await r.json().catch(()=>({}));
  if (!r.ok) throw new Error(data.detail || r.statusText);
  return data;
}
let csrf = '';
async function login(e){ e.preventDefault(); const f = new FormData(e.target);
  const d = await api('/ui/api/login', {method:'POST', body: JSON.stringify({username: f.get('username'), password: f.get('password')})});
  csrf = d.csrf; document.getElementById('login').hidden = true; document.getElementById('app').hidden = false; loadTokens(); }
async function loadTokens(){ const ts = await api('/ui/api/tokens');
  document.getElementById('tokens').innerHTML = ts.map(t => `<li>#${t.id} ${t.label||''} ${t.scopes||'all'} ${t.revoked_at?'revoked':''} <button onclick="revoke(${t.id})">Revoke</button></li>`).join(''); }
async function revoke(id){ await api(`/ui/api/tokens/${id}`, {method:'DELETE', headers:{'X-CSRF-Token': csrf}}); loadTokens(); }
document.getElementById('loginForm').addEventListener('submit', login);
document.getElementById('issueForm').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  const d = await api('/ui/api/tokens', {method:'POST', headers:{'X-CSRF-Token': csrf}, body: JSON.stringify({label: f.get('label'), scopes: [...f.getAll('scopes')]})});
  alert('Token (shown once): ' + d.token); loadTokens(); });
document.getElementById('pwForm').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  await api('/ui/api/password', {method:'POST', headers:{'X-CSRF-Token': csrf}, body: JSON.stringify({old_password: f.get('old'), new_password: f.get('new')})}); alert('Password changed'); });
document.getElementById('delForm').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  await api('/ui/api/delete-account', {method:'POST', headers:{'X-CSRF-Token': csrf}, body: JSON.stringify({password: f.get('password'), confirm: f.get('confirm')})}); location.reload(); });
</script></body></html>
"""
    )


def _admin_html() -> str:
    """Admin Html."""
    return (
        _ADMIN_HTML
        + """
<script>
let csrf = '';
async function api(path, opts={}) {
  const r = await fetch(path, {credentials:'same-origin', headers:{'Content-Type':'application/json', ...(opts.headers||{})}, ...opts});
  const data = await r.json().catch(()=>({}));
  if (!r.ok) throw new Error(data.detail || r.statusText);
  return data;
}
async function loadUsers(){ const us = await api('/admin/api/users');
  document.getElementById('users').innerHTML = us.map(u => `<li>${u.username} (${u.status}) <button onclick="toggle('${u.id}', '${u.status}')">Toggle</button> <button onclick="del('${u.id}', '${u.username}')">Delete</button></li>`).join(''); }
async function toggle(id, status){ await api(`/admin/api/users/${id}/${status === 'active' ? 'disable' : 'enable'}`, {method:'POST', headers:{'X-CSRF-Token': csrf}}); loadUsers(); }
async function del(id, username){ const confirm = prompt('Type: Yes, i want to delete my account ' + username);
  await api(`/admin/api/users/${id}`, {method:'DELETE', headers:{'X-CSRF-Token': csrf}, body: JSON.stringify({confirm})}); loadUsers(); }
document.getElementById('loginForm').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  const d = await api('/admin/api/login', {method:'POST', body: JSON.stringify({token: f.get('token')})});
  csrf = d.csrf; document.getElementById('login').hidden = true; document.getElementById('app').hidden = false; loadUsers(); });
document.getElementById('createForm').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  await api('/admin/api/users', {method:'POST', headers:{'X-CSRF-Token': csrf}, body: JSON.stringify({username: f.get('username'), password_hash: f.get('password_hash') || null, password: f.get('password') || null})}); loadUsers(); });
</script></body></html>
"""
    )


def register_web_routes(
    app: FastMCP, settings: Settings, db: Database, service: RagService
) -> None:
    """Register user and admin web UIs on the MCP server."""

    def _json(body: Any, status: int = 200) -> JSONResponse:
        """Json."""
        return JSONResponse(body, status_code=status)

    def _error(exc: Exception, status: int = 400) -> JSONResponse:
        """Error."""
        return _json({"detail": str(exc)}, status=status)

    def _session(request: Any) -> dict[str, Any] | None:
        """Session."""
        session_id = request.cookies.get("ragmoss_session")
        if not session_id:
            return None
        return db.get_session(session_id)

    def _require_csrf(request: Any, session: dict[str, Any]) -> bool:
        """Require Csrf."""
        return request.headers.get("x-csrf-token") == session.get("csrf_token")

    def _set_cookie(response: Response, session_id: str) -> None:
        """Set Cookie."""
        response.set_cookie("ragmoss_session", session_id, httponly=True, samesite="lax", path="/")

    @app.custom_route("/ui/", methods=["GET"])
    async def ui_home(_request: Any) -> HTMLResponse:
        """Ui Home."""
        return HTMLResponse(_user_html())

    @app.custom_route("/admin/", methods=["GET"])
    async def admin_home(_request: Any) -> HTMLResponse:
        """Admin Home."""
        return HTMLResponse(_admin_html())

    @app.custom_route("/ui/api/login", methods=["POST"])
    async def ui_login(request: Any) -> JSONResponse:
        """Ui Login."""
        payload = await request.json()
        user = db.get_user_by_username(payload.get("username", ""))
        if (
            user is None
            or user.status != "active"
            or not user.password_hash
            or not verify_password(payload.get("password", ""), user.password_hash)
        ):
            return _error(RagError("invalid credentials"), status=401)
        session_id, csrf = db.create_session(
            user_id=user.id, is_admin=False, ttl_minutes=settings.session_ttl_minutes
        )
        response = _json({"csrf": csrf, "username": user.username})
        _set_cookie(response, session_id)
        return response

    @app.custom_route("/ui/api/tokens", methods=["GET"])
    async def ui_tokens_list(request: Any) -> JSONResponse:
        """Ui Tokens List."""
        session = _session(request)
        if session is None or session.get("is_admin") or not session.get("user_id"):
            return _error(RagError("login required"), status=401)
        return _json(
            [
                {
                    "id": t.id,
                    "label": t.label,
                    "scopes": t.scopes,
                    "created_at": t.created_at,
                    "expires_at": t.expires_at,
                    "revoked_at": t.revoked_at,
                }
                for t in db.list_tokens(session["user_id"])
            ]
        )

    @app.custom_route("/ui/api/tokens", methods=["POST"])
    async def ui_tokens_create(request: Any) -> JSONResponse:
        """Ui Tokens Create."""
        session = _session(request)
        if (
            session is None
            or session.get("is_admin")
            or not session.get("user_id")
            or not _require_csrf(request, session)
        ):
            return _error(RagError("login required"), status=401)
        payload = await request.json()
        scopes = payload.get("scopes") or list(ALL_SCOPES)
        if not set(scopes) <= set(ALL_SCOPES):
            return _error(RagError("unknown scope"), status=400)
        token = RagService.generate_token()
        db.create_token(
            user_id=session["user_id"], token=token, label=payload.get("label"), scopes=scopes
        )
        return _json({"token": token}, status=201)

    @app.custom_route("/ui/api/tokens/{token_id}", methods=["DELETE"])
    async def ui_tokens_revoke(request: Any) -> JSONResponse:
        """Ui Tokens Revoke."""
        session = _session(request)
        if (
            session is None
            or session.get("is_admin")
            or not session.get("user_id")
            or not _require_csrf(request, session)
        ):
            return _error(RagError("login required"), status=401)
        token_id = int(request.path_params["token_id"])
        record = next((t for t in db.list_tokens(session["user_id"]) if t.id == token_id), None)
        if record is None:
            return _error(RagError("token not found"), status=404)
        db.revoke_token(token_id)
        return _json({"status": "revoked"})

    @app.custom_route("/ui/api/password", methods=["POST"])
    async def ui_password(request: Any) -> JSONResponse:
        """Ui Password."""
        session = _session(request)
        if (
            session is None
            or session.get("is_admin")
            or not session.get("user_id")
            or not _require_csrf(request, session)
        ):
            return _error(RagError("login required"), status=401)
        payload = await request.json()
        user = db.get_user(session["user_id"])
        if (
            user is None
            or not user.password_hash
            or not verify_password(payload.get("old_password", ""), user.password_hash)
        ):
            return _error(RagError("old password is wrong"), status=401)
        db.set_password_hash(user.id, hash_password(payload.get("new_password", "")))
        return _json({"status": "password changed"})

    @app.custom_route("/ui/api/delete-account", methods=["POST"])
    async def ui_delete_account(request: Any) -> JSONResponse:
        """Ui Delete Account."""
        session = _session(request)
        if (
            session is None
            or session.get("is_admin")
            or not session.get("user_id")
            or not _require_csrf(request, session)
        ):
            return _error(RagError("login required"), status=401)
        payload = await request.json()
        user = db.get_user(session["user_id"])
        if (
            user is None
            or not user.password_hash
            or not verify_password(payload.get("password", ""), user.password_hash)
        ):
            return _error(RagError("password is wrong"), status=401)
        if payload.get("confirm") != f"Yes, i want to delete my account {user.username}":
            return _error(RagError("confirmation phrase does not match"), status=400)
        service.delete_user(user_id=user.id, delete_documents=True)
        db.delete_session(session["id"])
        return _json({"status": "deleted"})

    @app.custom_route("/admin/api/login", methods=["POST"])
    async def admin_login(request: Any) -> JSONResponse:
        """Admin Login."""
        payload = await request.json()
        if not settings.admin_token or not secrets.compare_digest(
            payload.get("token", ""), settings.admin_token.get_secret_value()
        ):
            return _error(RagError("invalid admin token"), status=401)
        session_id, csrf = db.create_session(
            user_id=None, is_admin=True, ttl_minutes=settings.admin_session_ttl_minutes
        )
        response = _json({"csrf": csrf})
        _set_cookie(response, session_id)
        return response

    def _admin_session(request: Any) -> dict[str, Any] | None:
        """Admin Session."""
        session = _session(request)
        if session is None or not session.get("is_admin"):
            return None
        return session

    @app.custom_route("/admin/api/users", methods=["GET"])
    async def admin_users_list(request: Any) -> JSONResponse:
        """Admin Users List."""
        if _admin_session(request) is None:
            return _error(RagError("admin login required"), status=401)
        return _json(
            [{"id": u.id, "username": u.username, "status": u.status} for u in db.list_users()]
        )

    @app.custom_route("/admin/api/users", methods=["POST"])
    async def admin_users_create(request: Any) -> JSONResponse:
        """Admin Users Create."""
        session = _admin_session(request)
        if session is None or not _require_csrf(request, session):
            return _error(RagError("admin login required"), status=401)
        payload = await request.json()
        if db.get_user_by_username(payload.get("username", "")) is not None:
            return _error(RagError("user already exists"), status=409)
        password_hash = payload.get("password_hash") or (
            hash_password(payload["password"]) if payload.get("password") else None
        )
        user = db.create_user(payload.get("username", ""), password_hash=password_hash)
        return _json({"user_id": user.id, "username": user.username}, status=201)

    @app.custom_route("/admin/api/users/{user_id}/disable", methods=["POST"])
    async def admin_disable(request: Any) -> JSONResponse:
        """Admin Disable."""
        session = _admin_session(request)
        if session is None or not _require_csrf(request, session):
            return _error(RagError("admin login required"), status=401)
        db.set_user_status(request.path_params["user_id"], "disabled")
        return _json({"status": "disabled"})

    @app.custom_route("/admin/api/users/{user_id}/enable", methods=["POST"])
    async def admin_enable(request: Any) -> JSONResponse:
        """Admin Enable."""
        session = _admin_session(request)
        if session is None or not _require_csrf(request, session):
            return _error(RagError("admin login required"), status=401)
        db.set_user_status(request.path_params["user_id"], "active")
        return _json({"status": "active"})

    @app.custom_route("/admin/api/users/{user_id}", methods=["DELETE"])
    async def admin_delete(request: Any) -> JSONResponse:
        """Admin Delete."""
        session = _admin_session(request)
        if session is None or not _require_csrf(request, session):
            return _error(RagError("admin login required"), status=401)
        payload = await request.json()
        user = db.get_user(request.path_params["user_id"])
        if user is None:
            return _error(RagError("user not found"), status=404)
        if payload.get("confirm") != f"Yes, i want to delete my account {user.username}":
            return _error(RagError("confirmation phrase does not match"), status=400)
        return _json(service.delete_user(user_id=user.id, delete_documents=True))
