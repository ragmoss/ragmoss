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
  <img src="https://img.shields.io/badge/docker-hub-agentic--rag-lightgrey" alt="Docker Hub">
</p>

Per-user tokens, spaces, sharing with confirmation, and
content-hash deduplication — no cloud, no registration, no agent
account required. Bring your own Qdrant and embedding service.

## Quick start

```bash
cp .env.example .env   # set QDRANT_URL and EMBEDDING_BASE_URL
docker compose up -d
docker compose run --rm rag-mcp users create alice
docker compose run --rm rag-mcp tokens issue alice --label pi
```

Then point pi at the server (see [docs](docs/deployment.md)).

## Features

- **MCP server** (FastMCP, streamable HTTP) with a Bearer token per user
- **Hybrid search** — dense embeddings + Qdrant BM25, fused with RRF
- **Spaces** — scope searches to a category (`ai-articles`, `notes`, ...)
- **Sharing** — owner asks, the other user accepts, access is reversible
- **Dedup by content hash** — identical text from two users becomes
  co-ownership, not a share request
- **CLI like `vllm serve`** — flags override environment variables

## Tools

| Tool | What it does |
|---|---|
| `rag_store` | Store text in a space (chunking, embedding, dedup) |
| `rag_search` | Hybrid / dense / keyword search, optionally per space |
| `rag_list_spaces`, `rag_list_documents` | Visible spaces and documents |
| `rag_get_document`, `rag_delete`, `rag_stats` | Read, remove, count |
| `rag_share`, `rag_accept_share`, ... | Share with confirmation |

Full reference: [docs/tools.md](docs/tools.md). Configuration:
[docs/configuration.md](docs/configuration.md).

## Documentation

- [Documentation](docs/index.md) — architecture, deployment,
  operations, troubleshooting
- [`AGENT_SETUP.md`](AGENT_SETUP.md) — instructions for an agent
  setting this up for a user

## News

- **2026-12-24 — First release.** `agentic-rag 0.1.0`: MCP server,
  Qdrant + SQLite, spaces, sharing, per-user tokens. See
  [docs/news.md](docs/news.md).

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Issues and pull requests
are welcome; releases are automated from Conventional Commits.

## License

Apache-2.0 — see [`LICENSE`](LICENSE).
