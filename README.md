<p align="center">
  <img src="docs/assets/logo.svg" width="112" alt="agentic-rag logo">
</p>

<h1 align="center">agentic-rag</h1>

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

`agentic-rag` is a small RAG service that AI agents (pi, Claude
Code, Cursor, ...) talk to over **MCP**. You give it text — a
document, a note, an important fact — and the agent can later
retrieve it with semantic + keyword search.

It is built for people who run their own LLM locally and do not
want their knowledge in a cloud service. No registration, no agent
account, no SaaS: your data lives in your Qdrant and your SQLite
file, and every user gets their own token, so two people on one
server never see each other's documents unless one of them shares
them explicitly.

## How it works

```mermaid
flowchart LR
  PI["pi / agent"] -->|"Bearer token, MCP"| S["rag-mcp"]
  S -->|"embeddings (external)"| E["vLLM / TEI"]
  S -->|"vectors + BM25"| Q["Qdrant"]
  S -->|"users, tokens, documents, shares"| D["SQLite"]
```

- **SQLite** is the source of truth: users, tokens, documents,
  ownership, share grants, audit. **Qdrant** is only a search
  projection (vectors + payload). Ingestion is two-phase, so a
  failed Qdrant write leaves a pending document that is retried
  on restart.
- Visibility is built server-side from the token: `(owners contains
  me) OR (shared_with contains me)`. Agents never supply filters.
- The embedding service is external and configured by URL
  (`openai`, `tei`, or `ollama` provider). The service creates
  and validates its Qdrant collection itself, so you can point it
  at an existing cluster.

## Main functionality

| Capability | Example |
|---|---|
| Store knowledge | `rag_store(text, space="ai-articles", title="...")` — chunked, embedded, deduplicated by content hash |
| Search | `rag_search(query="...", space="ai-articles")` — hybrid (dense + BM25, RRF), `dense`, or `keyword` |
| Spaces | Scope a search to one category, or list all visible spaces |
| Sharing | `rag_share(doc_id, "bob")` → bob accepts → access is reversible |
| Co-ownership | Both users upload identical text → both become owners, no share request |
| Admin | `RAG_ADMIN_TOKEN` at startup: `admin_create_user`, `admin_issue_token`, `admin_delete_user` |

Full reference: [Tools](docs/tools.md) · [Configuration](docs/configuration.md).

## Quick start

Requirements: Docker, Qdrant ≥ 1.20, an embedding service
(vLLM or TEI).

```bash
cp .env.example .env   # set QDRANT_URL and EMBEDDING_BASE_URL
docker compose up -d
docker compose run --rm rag-mcp users create alice
docker compose run --rm rag-mcp tokens issue alice --label pi
```

Configure pi (`~/.pi/agent/mcp.json`):

```json
{
  "mcpServers": {
    "rag": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

Then ask the agent to store a fact and search for it. For a
fresh install, an agent can also follow
[`AGENT_SETUP.md`](AGENT_SETUP.md).

## Documentation

- [Architecture](docs/architecture.md) — data flow and isolation model
- [Deployment](docs/deployment.md) — local and BYO-Qdrant setups
- [Tools](docs/tools.md) — every MCP tool and its arguments
- [Configuration](docs/configuration.md) — CLI flags vs environment
- [Operations](docs/operations.md) — backups, monitoring, TLS
- [Troubleshooting](docs/troubleshooting.md)
- [News](docs/news.md) — releases, papers, announcements

## News

- **2026-12-24 — First release.** `agentic-rag 0.1.0`: MCP server,
  Qdrant + SQLite, spaces, sharing, per-user tokens. See
  [docs/news.md](docs/news.md).

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Issues and pull requests
are welcome; releases are automated from Conventional Commits.

## License

Apache-2.0 — see [`LICENSE`](LICENSE).
