# Architecture

## Data flow

```mermaid
flowchart TB
    subgraph Clients["Clients"]
        PI["pi / agent<br/><i>Bearer token</i>"]
    end

    subgraph Service["rag-mcp"]
        Tools["MCP tools"]
        Svc["Service<br/><i>visibility filter · dedup · chunking</i>"]
        Q["QdrantStore<br/><i>collection provisioning</i>"]
    end

    subgraph External["External services"]
        Emb["Embedding service<br/><i>vLLM / TEI, by URL</i>"]
        Qdr["Qdrant<br/><i>one collection</i>"]
    end

    DB[("SQLite<br/><i>users · tokens · documents<br/>owners · grants · audit</i>")]

    PI -->|"rag_store / rag_search"| Tools
    Tools --> Svc
    Svc -->|"1. pending"| DB
    Svc -->|"2. embed chunks"| Emb
    Emb -->|"vectors"| Svc
    Svc -->|"3. upsert"| Q
    Q --> Qdr
    Svc -->|"4. indexed"| DB
    Svc -->|"search: dense + BM25, RRF"| Q
```

The two-phase write is deliberate: the document is recorded in
SQLite as `pending` before any embedding, and only becomes
`indexed` after the Qdrant upsert succeeds. Pending documents are
re-indexed on startup, so a failed write never leaves a
half-visible document.

## Isolation and sharing

- **SQLite** is the source of truth for documents, ownership,
  shares, and audit. **Qdrant** holds vectors and a search
  projection (payload). Visibility is always built server-side
  from the token's `user_id`:
  `(owners contains me) OR (shared_with contains me)`.
- Sharing is a state machine in SQLite (`pending`, `accepted`,
  `declined`, `revoked`); accepting or revoking updates
  `shared_with` in Qdrant without re-embedding.
- Deduplication is by SHA-256 of normalized text under the same
  embedding model. Identical text from two users becomes
  co-ownership, not a share request.

## Collection provisioning

On startup (and via `rag-mcp qdrant init`) the service creates the
collection if it is missing and validates the schema: dense vector
size, BM25 text index on `text`, and payload indexes on `owners`,
`shared_with`, `space`, `doc_id`, and `chunk_index`. Payload
indexes are created before the first upload, so filterable HNSW
exists from the start.
