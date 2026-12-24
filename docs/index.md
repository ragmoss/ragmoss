<p align="center"><img src="assets/logo.svg" width="112" alt="agentic-rag logo"></p>

# agentic-rag

**Current version: 0.1.0** — see [News](news.md) for what changed.

Self-hosted RAG for local AI agents: one MCP server, one Qdrant
collection, one SQLite database, per-user tokens, spaces, and
sharing with confirmation.

## What it does

You give the service text — a document, a note, an important fact —
and AI agents (pi, Claude Code, Cursor, ...) can later retrieve it
with semantic + keyword search. Your data lives in your own Qdrant
and SQLite file; there is no cloud service, no registration, and no
agent account. Every user gets their own token, so two people on
one server never see each other's documents unless one of them
shares them explicitly.

## How it works

- **SQLite** is the source of truth: users, tokens, documents,
  ownership, share grants, audit. **Qdrant** holds vectors and a
  search projection (payload). Ingestion is two-phase, so a failed
  Qdrant write leaves a pending document that is retried on restart.
- **Visibility** is built server-side from the token:
  `(owners contains me) OR (shared_with contains me)`. Agents never
  supply filters.
- The **embedding service** is external (vLLM, TEI, or Ollama),
  configured by URL. The service creates and validates its Qdrant
  collection itself, so you can point it at an existing cluster.

## Start here

1. [Deployment](deployment.md) — run it locally or against your
   own Qdrant.
2. [Tools](tools.md) — every MCP tool, with argument types.
3. [Configuration](configuration.md) — CLI flags vs environment.
4. [Operations](operations.md) — backups, monitoring, TLS.

## Main functionality

| Capability | How |
|---|---|
| Store knowledge | `rag_store(text, space="ai-articles", title="...")` — chunked, embedded, deduplicated by content hash |
| Search | `rag_search(query="...", space="ai-articles")` — hybrid (dense + BM25 via RRF), `dense`, or `keyword` |
| Spaces | Scope a search to one category, or list all visible spaces |
| Sharing | Alice stores a document and calls `rag_share(doc_id, "bob")`. Bob sees the request, accepts it, and can then search the document. Alice can revoke it at any time — access is fully reversible |
| Co-ownership | Both users upload identical text → both become owners, no share request |
| Admin | `RAG_ADMIN_TOKEN` at startup: `admin_create_user`, `admin_issue_token`, `admin_delete_user` |
