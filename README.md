<p align="center">
  <img src="docs/assets/logo.svg" width="112" alt="ragmoss logo">
</p>

<h1 align="center">Ragmoss</h1>

<p align="center">
  Self-hosted RAG for local AI agents.<br>
  One MCP server, one Qdrant collection, one SQLite database.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License: Apache-2.0">
  <img src="https://img.shields.io/badge/python-3.12%2B-blue" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/MCP-FastMCP-0ea5a4" alt="FastMCP">
  <img src="https://img.shields.io/badge/Qdrant-%3E%3D1.20-orange" alt="Qdrant 1.20+">
</p>

## What is it?

`Ragmoss` is a small RAG service that AI agents (pi, Claude Code,
Cursor, ...) talk to over **MCP**. You give it text — a document, a
note, an important fact — and the agent can later retrieve it with
semantic + keyword search.

It is built for people who run their own LLM locally and do not
want their knowledge in a cloud service. No registration, no agent
account, no SaaS: your data lives in your Qdrant and your SQLite
file, and every user gets their own token, so two people on one
server never see each other's documents unless one of them shares
them explicitly.

## How it works

- **SQLite** is the source of truth: users, passwords, tokens,
  documents, ownership, share grants, audit. **Qdrant** holds
  vectors and a search projection (payload). Ingestion is
  two-phase, so a failed Qdrant write leaves a pending document
  that is retried on restart.
- Visibility is built server-side from the token:
  `(owners contains me) OR (shared_with contains me)`.
- The **embedding service** is external (vLLM, TEI, or Ollama),
  configured by URL. The service creates and validates its Qdrant
  collection itself, so you can point it at an existing cluster.
- **Access to Qdrant** is configurable: `none` (local only),
  `api_key` (full admin key), `jwt` (self-signed, collection-scoped,
  refreshed), `jwt_token` (pre-signed, e.g. long-lived with
  `value_exists` revocation). See
  [Configuration](docs/configuration.md).

## Main functionality

| Capability | How |
|---|---|
| Store knowledge | `rag_store(text, space="ai-articles", title="...")` — chunked, embedded, deduplicated by content hash |
| Search | `rag_search(query="...", space="ai-articles", visibility="all")` — hybrid (dense + BM25 via RRF), `dense`, or `keyword` |
| Spaces | Scope a search to one category, or list all visible spaces |
| Sharing | Alice stores a document and calls `rag_share(doc_id, "bob")`. Bob sees the request, accepts it, and can then search the document. Alice can revoke it at any time |
| Co-ownership | Both users upload identical text → both become owners, no share request |
| Files | `ragmoss ingest paper.pdf --space research --user alice` — PDF chunks keep their page number |
| Tokens & scopes | `ragmoss login` by password; token capabilities are checkboxes: create spaces, upload, read, delete, share, accept |
| Admin | `RAG_ADMIN_TOKEN` at startup: account management only, no data access |

## Quick start

Requirements: Docker, Qdrant ≥ 1.20, an embedding service
(vLLM or TEI).

Prebuilt images are published to GHCR on every release:
`ghcr.io/ragmoss/ragmoss:latest` (or a pinned version such as
`ghcr.io/ragmoss/ragmoss:0.1.0`). The compose file pulls the
image by default — no local build needed:

```bash
cp .env.example .env   # set QDRANT_URL and EMBEDDING_BASE_URL
docker compose up -d
docker compose run --rm ragmoss users create alice --password-hash '<argon2-hash>'
docker compose run --rm ragmoss login alice --label pi
```

`login` prompts for the password (no echo) on a TTY, or reads one line
from stdin when piped. It prints the token once; save it to a host-side
header file (not in the repo) with a single line:

```bash
mkdir -p ~/.config/ragmoss
printf 'Authorization: Bearer <your_token_here>\n' > ~/.config/ragmoss/token_header
# replace the placeholder line with the token printed by 'ragmoss login', then:
chmod 600 ~/.config/ragmoss/token_header
```

Configure pi (`~/.pi/agent/mcp.json`) to read that file at connect
time instead of pasting the token into the config:

```json
{
  "mcpServers": {
    "rag": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "!sed 's/^Authorization: //' \"$HOME/.config/ragmoss/token_header\"" }
    }
  }
}
```

After rotating the token, reconnect pi (`/mcp reconnect rag`) so it
re-reads the header file.

To upload files, use `scripts/upload.sh <file> <space> [title]` — it
reads the header from `~/.config/ragmoss/token_header` (override with
`RAGMOSS_TOKEN_HEADER_FILE` / `RAGMOSS_URL`).

Then ask the agent to store a fact and search for it. For a
fresh install, an agent can also follow
[`AGENT_SETUP.md`](AGENT_SETUP.md). The web UIs live on the same
port: `/ui/` (user) and `/admin/` (admin).

## Documentation

Full documentation is published at
[ragmoss.github.io/ragmoss](https://ragmoss.github.io/ragmoss/) —
with a version selector, so you can read the docs for any release:

- [Architecture](https://ragmoss.github.io/ragmoss/latest/architecture/) — data flow and isolation model
- [Deployment](https://ragmoss.github.io/ragmoss/latest/deployment/) — local and BYO-Qdrant setups
- [Tools](https://ragmoss.github.io/ragmoss/latest/tools/) — every MCP tool and its arguments
- [Configuration](https://ragmoss.github.io/ragmoss/latest/configuration/) — CLI flags vs environment
- [Operations](https://ragmoss.github.io/ragmoss/latest/operations/) — backups, monitoring, TLS
- [Troubleshooting](https://ragmoss.github.io/ragmoss/latest/troubleshooting/)
- [News](https://ragmoss.github.io/ragmoss/latest/news/) — releases, papers, announcements

## What's new in 0.1.0

First public release of Ragmoss:

- MCP server (FastMCP, streamable HTTP) with per-user Bearer tokens
- Hybrid search: dense embeddings + Qdrant BM25, fused with RRF
- Spaces, sharing with confirmation, and content-hash deduplication
- Password-based login, token scopes, and a web UI (user + admin)
- File ingestion: `.txt`, `.md`, `.pdf` (with page numbers),
  `.docx`, `.odt`, `.html`, `.epub` via pandoc
- Qdrant access modes: `none`, `api_key`, `jwt`, `jwt_token`
- Docker image on GHCR, versioned documentation via mike

## News

- **2026-12-24 — File upload endpoint.** `ragmoss 0.3.0`: files
  (PDF, txt, md, docx, odt, html, epub) upload through
  `POST /upload` (multipart, one request, no base64 through the
  agent's context). See [docs/news.md](docs/news.md).

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Issues and pull requests
are welcome; releases are automated from Conventional Commits.

## License

Apache-2.0 — see [`LICENSE`](LICENSE).
