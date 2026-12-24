# Architecture

```mermaid
flowchart LR
  PI["pi / agent"] -->|"Bearer token, MCP"| S["rag-mcp"]
  S -->|"embeddings (external)"| E["vLLM / TEI"]
  S -->|"vectors + BM25"| Q["Qdrant"]
  S -->|"users, tokens, documents, shares"| D["SQLite"]
```

- SQLite is the source of truth for documents, ownership, shares and
  audit. Qdrant holds vectors and a search projection (payload).
- Visibility is always built server-side from the token's `user_id`:
  `(owners contains me) OR (shared_with contains me)`.
- Ingestion is two-phase: SQLite `pending` → embed → Qdrant upsert
  → `indexed`, with reconciliation of pending documents at startup.
- Sharing is a state machine in SQLite (`pending`, `accepted`,
  `declined`, `revoked`); accepting or revoking updates `shared_with`
  in Qdrant without re-embedding.
- Deduplication is by SHA-256 of normalized text under the same
  embedding model. Identical text from two users becomes co-ownership.
