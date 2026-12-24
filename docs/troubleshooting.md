# Troubleshooting

- **Embedding probe failed at startup**: check `EMBEDDING_BASE_URL`
  and that the service returns vectors for a probe input.
- **Collection dimension mismatch**: the configured embedding model
  differs from the one used to create the collection. Start fresh
  with a new collection name, or re-index.
- **Search returns nothing after a bulk upload**: Qdrant segments
  below the indexing threshold are searched by brute force until
  the optimizer finishes. Wait for the collection status to turn green.
- **401 on every tool**: the token is missing, revoked, or expired.
  Log in and issue a new one with `ragmoss login`, or check the
  Qdrant service token (`QDRANT_JWT_TOKEN` / `QDRANT_JWT_SECRET`)
  — a 401/403 from Qdrant means it was revoked or expired.
- **Qdrant older than 1.20**: the BM25 text index is unavailable.
  Upgrade Qdrant; there is no fallback in v1.
