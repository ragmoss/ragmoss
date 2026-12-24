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

_CSS = """
<style>
:root{--bg:#eef3e6;--card:#ffffff;--line:#dfe8d3;--text:#233026;--muted:#6f7d6a;--accent:#2f6f5e;--accent2:#5b8c6a;--danger:#b3402e}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;background:linear-gradient(160deg,#f3f7ec,#e4ecda);color:var(--text);min-height:100vh}
.wrap{max-width:1120px;margin:0 auto;padding:32px 20px 60px}
.brand{display:flex;align-items:center;gap:12px;margin-bottom:28px;animation:fade .4s ease}
.brand svg{width:40px;height:40px}.brand h1{font-size:22px;margin:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:20px;margin-bottom:16px;animation:fade .35s ease}
@keyframes fade{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
h2{font-size:15px;margin:0 0 14px;color:var(--muted);text-transform:uppercase;letter-spacing:.08em}
button{cursor:pointer;border:1px solid var(--line);background:var(--accent);color:#fff;font-weight:600;padding:10px 16px;border-radius:10px;transition:transform .15s,box-shadow .15s}
button:hover{transform:translateY(-1px);box-shadow:0 6px 18px rgba(47,111,94,.25);background:#285f50}
button.ghost{background:transparent;color:var(--text)}
button.danger{background:var(--danger);color:#fff}
input{width:100%;padding:10px 12px;margin:6px 0 12px;border-radius:10px;border:1px solid var(--line);background:#fff;color:var(--text)}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:14px 12px;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-size:12px;text-transform:uppercase}
code{font-family:ui-monospace,monospace;background:#f1ead9;padding:2px 6px;border-radius:6px}
dialog{border:1px solid var(--line);border-radius:16px;background:var(--card);color:var(--text);padding:24px;max-width:460px;width:92%}
dialog::backdrop{background:rgba(2,6,23,.7);backdrop-filter:blur(2px)}
dialog{animation:pop .18s ease}@keyframes pop{from{opacity:0;transform:scale(.96)}to{opacity:1;transform:scale(1)}}
.checks label{display:flex;align-items:center;gap:10px;margin:8px 0;cursor:pointer}
.checks input{width:auto;margin:0}
.row{display:flex;gap:10px;flex-wrap:wrap}
.card>button{margin-top:16px}
.card>.row{margin-top:16px}
.muted{color:var(--muted)}
.tokenbox{display:flex;gap:8px;align-items:center;margin:10px 0}
.tokenbox input{margin:0;flex:1;font-family:ui-monospace,monospace}
.field-label{display:block;margin:14px 0 4px;font-size:14px;color:var(--muted)}
#toast{position:fixed;left:50%;top:50%;transform:translate(-50%,-8px);background:var(--accent);color:#fff;padding:12px 22px;border-radius:999px;font-weight:600;opacity:0;pointer-events:none;transition:opacity .2s,transform .2s;z-index:50}
#toast.show{opacity:1;transform:translate(-50%,-50%)}
#toast.error{background:var(--danger)}
</style>
"""

_LOGO = '<svg viewBox="0 0 64 64" width="40" height="40"><rect width="64" height="64" rx="14" fill="#2f6f5e"/><rect x="12" y="14" width="30" height="6" rx="3" fill="#faf6ef"/><rect x="12" y="25" width="22" height="6" rx="3" fill="#d9e8dd"/><rect x="12" y="36" width="14" height="6" rx="3" fill="#faf6ef"/><circle cx="44" cy="42" r="9" fill="none" stroke="#faf6ef" stroke-width="4"/><line x1="51" y1="49" x2="58" y2="56" stroke="#faf6ef" stroke-width="4" stroke-linecap="round"/></svg>'

_USER_HTML = """
<!doctype html><meta charset="utf-8"><link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%232f6f5e'/%3E%3Crect x='12' y='14' width='30' height='6' rx='3' fill='%23faf6ef'/%3E%3Crect x='12' y='25' width='22' height='6' rx='3' fill='%23d9e8dd'/%3E%3Crect x='12' y='36' width='14' height='6' rx='3' fill='%23faf6ef'/%3E%3Ccircle cx='44' cy='42' r='9' fill='none' stroke='%23faf6ef' stroke-width='4'/%3E%3Cline x1='51' y1='49' x2='58' y2='56' stroke='%23faf6ef' stroke-width='4' stroke-linecap='round'/%3E%3C/svg%3E"><title>Ragmoss</title>
""" + _CSS + """
<div class="wrap">
<div class="brand">""" + _LOGO + """<h1>Ragmoss</h1></div>
<section id="login" class="card"><h2>Login</h2>
<form id="loginForm"><label>Username <input name="username"></label>
<label>Password <input name="password" type="password"></label>
<button type="submit">Login</button></form></section>
<section id="app" hidden>
<div class="card"><h2>My tokens</h2><div id="tokens"></div>
<button id="issueBtn">Create new token</button></div>
<div class="card row">
<button id="pwBtn" class="ghost">Change password</button>
<button id="delBtn" class="danger">Delete account</button>
</div></section>
<dialog id="issueDialog"><h2>Create new token</h2>
<form id="issueForm"><div class="checks">
""" + "".join(
    f'<label><input type="checkbox" name="scopes" value="{s}"> {s}</label>' for s in __import__("ragmoss.passwords", fromlist=["ALL_SCOPES"]).ALL_SCOPES
) + """
</div><label>Label <input name="label"></label>
<button type="submit">Issue</button> <button type="button" onclick="closeDialog('issueDialog')">Cancel</button></form></dialog>
<dialog id="tokenDialog"><h2>New token</h2>
<p class="muted">Shown once. Copy it now — it cannot be viewed again.</p>
<div class="tokenbox"><input id="tokenValue" readonly><button type="button" id="eyeBtn">Show</button><button type="button" id="copyBtn">Copy</button></div>
<div id="toast" role="status">Copied!</div>
<button onclick="closeDialog('tokenDialog')">Done</button></dialog>
<dialog id="pwDialog"><h2>Change password</h2>
<form id="pwForm"><label>Old password <input name="old" type="password"></label>
<label>New password <input name="new" type="password"></label>
<label>Confirm new password <input name="confirm" type="password"></label>
<button type="submit">Change</button> <button type="button" onclick="closeDialog('pwDialog')">Cancel</button></form></dialog>
<dialog id="delDialog"><h2>Delete account</h2>
<p class="muted">First confirm your password. Then you will be asked to type the confirmation phrase.</p>
<form id="delForm1"><label>Password <input name="password" type="password"></label>
<button type="submit">Continue</button> <button type="button" onclick="closeDialog('delDialog')">Cancel</button></form></dialog>
<dialog id="delConfirmDialog"><h2>Confirm deletion</h2>
<p class="field-label">Type exactly:</p>
<p><code id="delPhrase"></code></p>
<form id="delForm2"><label>Confirmation <input name="confirm"></label>
<button type="submit" class="danger">Delete account</button> <button type="button" onclick="closeDialog('delConfirmDialog')">Cancel</button></form></dialog>
<dialog id="revokeDialog"><h2>Revoke token?</h2>
<p class="muted">This token will stop working immediately and be deleted.</p>
<button class="danger" onclick="doRevoke()">Revoke</button> <button class="ghost" onclick="closeDialog('revokeDialog')">Cancel</button></dialog>
<script>
function showToast(msg, isError=false) {
  const toast = document.getElementById('toast');
  if (!toast) return;
  const openDialog = document.querySelector('dialog[open]');
  if (openDialog && toast.parentElement !== openDialog) openDialog.appendChild(toast);
  toast.textContent = msg; toast.classList.toggle('error', isError); toast.classList.add('show');
  clearTimeout(window.__toastTimer); window.__toastTimer = setTimeout(() => toast.classList.remove('show'), isError ? 2500 : 1000);
}
async function api(path, opts={}) {
  const r = await fetch(path, {credentials:'same-origin', headers:{'Content-Type':'application/json', ...(opts.headers||{})}, ...opts});
  const data = await r.json().catch(()=>({}));
  if (!r.ok) { showToast(data.detail || r.statusText, true); throw new Error(data.detail || r.statusText); }
  return data;
}
let csrf = '';
let currentToken = '';
let currentUsername = '';
function closeDialog(id){ document.getElementById(id).close(); }
async function login(e){ e.preventDefault(); const f = new FormData(e.target);
  const d = await api('/ui/api/login', {method:'POST', body: JSON.stringify({username: f.get('username'), password: f.get('password')})});
  csrf = d.csrf; currentUsername = d.username; document.getElementById('login').hidden = true; document.getElementById('app').hidden = false; loadTokens(); }
async function loadTokens(){ const ts = await api('/ui/api/tokens');
  document.getElementById('tokens').innerHTML = '<table><thead><tr><th>Prefix</th><th>Label</th><th>Scopes</th><th>Created</th><th>Status</th><th></th></tr></thead><tbody>' +
    ts.map(t => `<tr><td><code>${t.prefix||'—'}</code></td><td>${t.label||'—'}</td><td>${(t.scopes||['all']).join(', ')}</td><td>${t.created_at||''}</td><td>${t.revoked_at?'revoked':'active'}</td><td><button class="ghost" onclick="askRevoke(${t.id})">Revoke</button></td></tr>`).join('') + '</tbody></table>'; }
let pendingRevokeId = null;
function askRevoke(id){ pendingRevokeId = id; document.getElementById('revokeDialog').showModal(); }
async function doRevoke(){ await api(`/ui/api/tokens/${pendingRevokeId}`, {method:'DELETE', headers:{'X-CSRF-Token': csrf}}); closeDialog('revokeDialog'); showToast('Token revoked'); loadTokens(); }
document.getElementById('loginForm').addEventListener('submit', login);
document.getElementById('issueBtn').addEventListener('click', () => document.getElementById('issueDialog').showModal());
document.getElementById('pwBtn').addEventListener('click', () => document.getElementById('pwDialog').showModal());
document.getElementById('delBtn').addEventListener('click', () => document.getElementById('delDialog').showModal());
document.getElementById('issueForm').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  if ([...f.getAll('scopes')].length === 0) { showToast('Select at least one scope', true); return; }
  const d = await api('/ui/api/tokens', {method:'POST', headers:{'X-CSRF-Token': csrf}, body: JSON.stringify({label: f.get('label'), scopes: [...f.getAll('scopes')]})});
  closeDialog('issueDialog'); currentToken = d.token;
  const el = document.getElementById('tokenValue'); el.type = 'password'; el.value = d.token;
  document.getElementById('tokenDialog').showModal(); loadTokens(); });
document.getElementById('eyeBtn').addEventListener('click', () => {
  const el = document.getElementById('tokenValue'); el.type = el.type === 'password' ? 'text' : 'password';
  document.getElementById('eyeBtn').textContent = el.type === 'password' ? 'Show' : 'Hide'; });
document.getElementById('copyBtn').addEventListener('click', async () => { await navigator.clipboard.writeText(currentToken);
  showToast('Copied!'); });
document.getElementById('pwForm').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  if (f.get('new') !== f.get('confirm')) { showToast('New passwords do not match', true); return; }
  await api('/ui/api/password', {method:'POST', headers:{'X-CSRF-Token': csrf}, body: JSON.stringify({old_password: f.get('old'), new_password: f.get('new')})});
  closeDialog('pwDialog'); showToast('Password changed'); });
let delPassword = '';
document.getElementById('delForm1').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  await api('/ui/api/delete-account/check-password', {method:'POST', headers:{'X-CSRF-Token': csrf}, body: JSON.stringify({password: f.get('password')})});
  delPassword = f.get('password'); closeDialog('delDialog'); document.getElementById('delPhrase').textContent = 'Yes, i want to delete my account ' + currentUsername;
  document.getElementById('delConfirmDialog').showModal(); });
document.getElementById('delForm2').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  await api('/ui/api/delete-account', {method:'POST', headers:{'X-CSRF-Token': csrf}, body: JSON.stringify({password: delPassword, confirm: f.get('confirm')})});
  location.reload(); });
</script></body></html>
"""

_ADMIN_HTML = """
<!doctype html><meta charset="utf-8"><link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%232f6f5e'/%3E%3Crect x='12' y='14' width='30' height='6' rx='3' fill='%23faf6ef'/%3E%3Crect x='12' y='25' width='22' height='6' rx='3' fill='%23d9e8dd'/%3E%3Crect x='12' y='36' width='14' height='6' rx='3' fill='%23faf6ef'/%3E%3Ccircle cx='44' cy='42' r='9' fill='none' stroke='%23faf6ef' stroke-width='4'/%3E%3Cline x1='51' y1='49' x2='58' y2='56' stroke='%23faf6ef' stroke-width='4' stroke-linecap='round'/%3E%3C/svg%3E"><title>Ragmoss admin</title>
""" + _CSS + """
<div class="wrap">
<div class="brand">""" + _LOGO + """<h1>Ragmoss admin</h1></div>
<section id="login" class="card"><h2>Admin login</h2>
<form id="loginForm"><label>Admin token <input name="token" type="password"></label>
<button type="submit">Login</button></form></section>
<section id="app" hidden>
<div class="card"><h2>Users</h2><div id="users"></div>
<button id="createBtn">Create user</button></div>
</section>
<dialog id="createDialog"><h2>Create user</h2>
<form id="createForm"><label>Username <input name="username"></label>
<div class="row" role="radiogroup" aria-label="Credential mode">
<button type="button" id="modeHash" class="ghost">By hash</button>
<button type="button" id="modePassword" class="ghost">By password</button></div>
<div id="hashFields"><label>Password hash <input name="password_hash"></label></div>
<div id="passwordFields" hidden><label>Password <input name="password" type="password"></label>
<label>Confirm password <input name="password_confirm" type="password"></label></div>
<button type="submit">Create</button> <button type="button" onclick="closeDialog('createDialog')">Cancel</button></form></dialog>
<dialog id="delDialog"><h2>Delete user</h2>
<p class="field-label">Type exactly:</p>
<p><code id="delPhrase"></code></p>
<form id="delForm"><label>Confirmation <input name="confirm"></label>
<button type="submit" class="danger">Delete</button> <button type="button" onclick="closeDialog('delDialog')">Cancel</button></form></dialog>
<script>
function showToast(msg, isError=false) {
  const toast = document.getElementById('toast');
  if (!toast) return;
  const openDialog = document.querySelector('dialog[open]');
  if (openDialog && toast.parentElement !== openDialog) openDialog.appendChild(toast);
  toast.textContent = msg; toast.classList.toggle('error', isError); toast.classList.add('show');
  clearTimeout(window.__toastTimer); window.__toastTimer = setTimeout(() => toast.classList.remove('show'), isError ? 2500 : 1000);
}
async function api(path, opts={}) {
  const r = await fetch(path, {credentials:'same-origin', headers:{'Content-Type':'application/json', ...(opts.headers||{})}, ...opts});
  const data = await r.json().catch(()=>({}));
  if (!r.ok) { showToast(data.detail || r.statusText, true); throw new Error(data.detail || r.statusText); }
  return data;
}
let csrf = '';
function closeDialog(id){ document.getElementById(id).close(); }
async function loadUsers(){ const us = await api('/admin/api/users');
  document.getElementById('users').innerHTML = '<table><thead><tr><th>Username</th><th>Status</th><th></th></tr></thead><tbody>' +
    us.map(u => `<tr><td>${u.username}</td><td>${u.status}</td><td><button class="ghost" onclick="toggle('${u.id}', '${u.status}')">${u.status === 'active' ? 'Disable' : 'Enable'}</button> <button class="danger" onclick="askDel('${u.id}', '${u.username}')">Delete</button></td></tr>`).join('') + '</tbody></table>'; }
async function toggle(id, status){ await api(`/admin/api/users/${id}/${status === 'active' ? 'disable' : 'enable'}`, {method:'POST', headers:{'X-CSRF-Token': csrf}}); showToast(status === 'active' ? 'User disabled' : 'User enabled'); loadUsers(); }
function askDel(id, username){ document.getElementById('delPhrase').textContent = 'Yes, i want to delete the account ' + username;
  document.getElementById('delForm').dataset.id = id; document.getElementById('delDialog').showModal(); }
document.getElementById('loginForm').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  const d = await api('/admin/api/login', {method:'POST', body: JSON.stringify({token: f.get('token')})});
  csrf = d.csrf; document.getElementById('login').hidden = true; document.getElementById('app').hidden = false; loadUsers(); });
document.getElementById('createBtn').addEventListener('click', () => document.getElementById('createDialog').showModal());
function setCreateMode(mode) {
  document.getElementById('hashFields').hidden = mode !== 'hash';
  document.getElementById('passwordFields').hidden = mode !== 'password';
  document.getElementById('modeHash').style.outline = mode === 'hash' ? '2px solid var(--accent)' : '';
  document.getElementById('modePassword').style.outline = mode === 'password' ? '2px solid var(--accent)' : '';
}
document.getElementById('modeHash').addEventListener('click', () => setCreateMode('hash'));
document.getElementById('modePassword').addEventListener('click', () => setCreateMode('password'));
setCreateMode('hash');
document.getElementById('createForm').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  const byHash = !document.getElementById('hashFields').hidden;
  if (!byHash && f.get('password') !== f.get('password_confirm')) { showToast('Passwords do not match', true); return; }
  await api('/admin/api/users', {method:'POST', headers:{'X-CSRF-Token': csrf}, body: JSON.stringify({username: f.get('username'), password_hash: byHash ? (f.get('password_hash') || null) : null, password: byHash ? null : (f.get('password') || null)})});
  closeDialog('createDialog'); loadUsers(); });
document.getElementById('delForm').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target);
  await api(`/admin/api/users/${e.target.dataset.id}`, {method:'DELETE', headers:{'X-CSRF-Token': csrf}, body: JSON.stringify({confirm: f.get('confirm')})});
  closeDialog('delDialog'); loadUsers(); });
</script></body></html>
"""

def _user_html() -> str:
    """User Html."""
    return _USER_HTML


def _admin_html() -> str:
    """Admin Html."""
    return _ADMIN_HTML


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
                    "prefix": t.prefix,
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
        scopes = payload["scopes"] if "scopes" in payload else list(ALL_SCOPES)
        if not scopes:
            return _error(RagError("select at least one scope"), status=400)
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

    @app.custom_route("/ui/api/delete-account/check-password", methods=["POST"])
    async def ui_delete_account_check_password(request: Any) -> JSONResponse:
        """Ui Delete Account Check Password."""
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
        return _json({"status": "ok"})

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
        if payload.get("confirm") != f"Yes, i want to delete the account {user.username}":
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
        if payload.get("confirm") != f"Yes, i want to delete the account {user.username}":
            return _error(RagError("confirmation phrase does not match"), status=400)
        return _json(service.delete_user(user_id=user.id, delete_documents=True))
