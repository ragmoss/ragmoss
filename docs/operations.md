# Operations

## Backups

- SQLite: stop the service and copy the `rag_data` volume, or use
  `VACUUM INTO` for a consistent snapshot.
- Qdrant: use its snapshot API; keep snapshots alongside the SQLite
  backup so both restore to the same point in time.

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
