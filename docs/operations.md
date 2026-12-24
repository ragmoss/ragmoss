# Operations

## Example Deployment topology

```mermaid
flowchart TB
    subgraph Host["Host"]
        Compose["docker compose<br/><i>ragmoss only</i>"]
        Vol[("Volume: rag_data<br/><i>SQLite</i>")]
        Compose --> Vol
    end

    PI["pi / agent"] -->|"MCP, Bearer token"| Proxy["Reverse proxy (TLS)<br/><i>or direct :8000</i>"]
    Proxy --> Compose
    Compose -->|"QDRANT_URL"| Qdr["Qdrant<br/><i>separate, ≥ 1.20</i>"]
    Compose -->|"EMBEDDING_BASE_URL"| Emb["Embedding service<br/><i>vLLM / TEI, GPU</i>"]
    Qdr --> QVol[("Volume: qdrant_storage")]
    Mon["Monitoring<br/><i>/health · /metrics</i>"] -.-> Compose
    Mon -.-> Qdr
    Backup["Backup<br/><i>SQLite snapshot + Qdrant snapshot</i>"] -.-> Vol
    Backup -.-> Qdr
```

The compose file ships only `ragmoss`. Qdrant and the embedding
service are external by design, so an enterprise deployment can
point `QDRANT_URL` at an existing cluster. The `rag_data` volume
holds the only state the service owns.

## Backups

- SQLite: stop the service and copy the `rag_data` volume, or use
  `VACUUM INTO` for a consistent snapshot.
- Qdrant: use its snapshot API; keep snapshots alongside the SQLite
  backup so both restore to the same point in time.
- Original files (if file storage is enabled): back up the
  `RAG_FILE_STORAGE_DIR` volume together with the database. Files
  are encrypted at rest with `RAG_STORAGE_KEY`; keep the key with
  the backups.

## Monitoring

Qdrant exposes `/metrics`; the service exposes `/health`.
Alert on optimizer errors, disk usage above 80%, and resident
memory above 80% of RAM (page cache filling RAM is normal).

## TLS (Caddy example)

```caddyfile
rag.example.local {
    reverse_proxy 127.0.0.1:8000
}
```

## Upgrading the embedding model

Changing the model invalidates hash dedup: documents are re-indexed
under a new collection version. Do it during a maintenance window.
