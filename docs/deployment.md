# Deployment

## Local

```bash
cp .env.example .env   # set QDRANT_URL and EMBEDDING_BASE_URL
docker compose up -d
```

The compose file contains only `ragmoss`. Start Qdrant separately
and an embedding service (vLLM or TEI).

### Qdrant (local example)

The full example is in
[`qdrant-example.yml`](qdrant-example.yml). The essentials:

```yaml
services:
  qdrant:
    image: qdrant/qdrant:v1.21.0
    environment:
      QDRANT__SERVICE__API_KEY: "${QDRANT_API_KEY:-change-me}"
    ports:
      - "127.0.0.1:6333:6333"
    volumes:
      - qdrant_storage:/qdrant/storage
    restart: unless-stopped
```

Qdrant must be version **1.20 or newer** (BM25 text index).
On startup the service creates and validates its collection
(dense size, BM25 text index, payload indexes).

### Embedding service

```bash
# vLLM
vllm serve Qwen/Qwen3-Embedding-0.6B --runner pooling --port 8001
```

Set `EMBEDDING_BASE_URL` to the service URL and
`EMBEDDING_MODEL` to the model id. TEI works the same way via
its OpenAI-compatible endpoint.

## File ingestion (CLI)

```bash
ragmoss ingest paper.pdf --space research --user alice
ragmoss ingest notes.docx --space notes --user alice --title "Notes"
```

Supported: `.txt`, `.md` (direct), `.pdf` (PyMuPDF, chunks keep
their page number), `.docx`, `.odt`, `.html`, `.epub` (via
pandoc). Ingestion is deduplicated by content hash like
`rag_store`. Pandoc must be installed for office formats.

## Enterprise / BYO Qdrant

Point `QDRANT_URL` at an existing Qdrant cluster. Use TLS
(`https://` URLs) and an API key. The service provisions only
its own collection; it never touches other collections.

Access modes (`QDRANT_AUTH_MODE`): `none` (local only), `api_key`
(full admin key), `jwt` (self-signed, collection-scoped,
refreshed), `jwt_token` (pre-signed long-lived token, e.g. with
`value_exists` revocation). In `jwt` mode the collection must
be created once with an admin key.

## Web UIs

On the same port: `/ui/` (user: tokens, password change, account
deletion) and `/admin/` (admin token only: account management).
Sessions are server-side cookies with a short TTL (30 minutes
user, 15 minutes admin by default).

## TLS

Either pass `--tls-cert` / `--tls-key` to `ragmoss serve`, or put
a reverse proxy (Caddy/Nginx) in front. See
[Operations](operations.md) for a sample Caddyfile.
