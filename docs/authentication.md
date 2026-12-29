# Authentication

This page is the single place describing how tokens are obtained
and where they are stored. The other docs only point here.

## The shared model

Ragmoss only accepts an `Authorization: Bearer <token>` header. There
is no other way in: no agent account, no session cookie, no OAuth.
Every request — MCP tool calls and `POST /upload` — is authenticated
by that one header, and the server builds the caller's visibility from
the token it carries.

Tokens are obtained with:

```bash
ragmoss login <username> '<password>' --label <label>
```

`login` prints the token once. `ragmoss tokens issue <username>
--label <label>` issues a token without a password prompt (shown
once). `ragmoss tokens list` never shows the secret itself, and
`ragmoss tokens revoke <id>` revokes a token by id.

Where the token lives after that depends on who uses it: humans use
a header file, pi reads that same file, and other agents get a
static token in their MCP config.

## Humans: the `auth_header` file

For shell use — `curl` and `scripts/upload.sh` — keep the token in
a header file outside the repo:

```text
$HOME/.config/ragmoss/auth_header
```

Create it with mode `600`. It must contain the complete header line,
not the bare token:

```text
Authorization: Bearer <token>
```

`curl` reads it with `-H @file` (as `scripts/upload.sh` does), so
the token never appears in the shell command, shell history, or a
shell variable. `RAGMOSS_AUTH_HEADER_FILE` overrides the default
path, and `RAGMOSS_UPLOAD_URL` overrides the upload URL used by
`scripts/upload.sh` (default `http://127.0.0.1:8765/upload`).

## Pi: single source of truth

Pi can read the same `auth_header` file, so it stays the only place
the token lives. In `~/.pi/agent/mcp.json`, use the `!command`
form:

```json
{
  "mcpServers": {
    "rag": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": {
        "Authorization": "!sed -n 's/^Authorization: //p' ${RAGMOSS_AUTH_HEADER_FILE:-$HOME/.config/ragmoss/auth_header}"
      }
    }
  }
}
```

Pi strips nothing itself: it sets the `Authorization` header name
and uses the command's output as the value verbatim. That is why
the command must strip the `Authorization: ` prefix with `sed` —
a plain `!cat` of the file would send
`Authorization: Authorization: Bearer …` and ragmoss would reject
it.

The header is resolved when a transport is created, so a rotated
`auth_header` only takes effect on a reconnect or a pi restart
(`/mcp reconnect rag`).

## Other agents: static token in the MCP config

Agents without a `!command` or file form put the token directly in
their MCP config:

```json
{
  "mcpServers": {
    "rag": {
      "url": "http://<host>:<port>/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

Issue a separate, labelled token per agent so a leaked config
exposes only that agent:

```bash
ragmoss tokens issue <username> --label <agent>
# or: ragmoss login <username> '<password>' --label <agent>
```

Keep the config file mode `600` and never commit it. When rotating,
revoke the old token by id (`ragmoss tokens revoke <id>`) and
update the config with the new one.
