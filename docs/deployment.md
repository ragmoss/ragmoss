# Deployment

## Local

```bash
cp .env.example .env
docker compose up -d
```

The compose file contains only `rag-mcp`. Start Qdrant separately
(see `qdrant-example.yml`) and an embedding service (vLLM or TEI).

## Enterprise / BYO Qdrant

Point `QDRANT_URL` at an existing Qdrant cluster. On startup the
service creates and validates its collection (dense size, BM25 text
index, payload indexes). Use TLS (`https://` URLs) and an API key.

## TLS

Either pass `--tls-cert` / `--tls-key` to `rag-mcp serve`, or put a
reverse proxy (Caddy/Nginx) in front. See `operations.md` for a
sample Caddyfile.
