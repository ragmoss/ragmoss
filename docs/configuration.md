# Configuration

CLI flags override environment variables, which override defaults.
Secrets are environment-only and are never accepted as CLI flags.

## CLI flags (`ragmoss serve`)

| Flag | Type | Default | Meaning |
|---|---|---|---|
| `--host` | string | `127.0.0.1` | Bind address |
| `--port` | int | `8000` | Port |
| `--qdrant-url` | string | — | Qdrant URL (env: `QDRANT_URL`) |
| `--embedding-url` | string | — | Embedding service URL (env: `EMBEDDING_BASE_URL`) |
| `--embedding-model` | string | `Qwen/Qwen3-Embedding-0.6B` | Model id |
| `--embedding-provider` | string | `openai` | `openai`, `tei`, or `ollama` |
| `--collection` | string | `rag` | Qdrant collection |
| `--db-path` | path | `data/rag.db` | SQLite path (env: `RAG_DB_PATH`) |
| `--log-level` | string | `INFO` | Log level |
| `--tls-cert` / `--tls-key` | path | — | HTTPS certificates |
| `--chunk-chars` | int | `800` | Max chunk characters |
| `--overlap-chars` | int | `120` | Chunk overlap |
| `--max-doc-chars` | int | `1000000` | Max processed document size (characters) |
| `--max-doc-bytes` | int | `20971520` | Max raw file size (file import) |
| `--prefetch-limit` | int | `50` | Hybrid prefetch limit |

## Environment only

| Variable | Type | Meaning |
|---|---|---|
| `QDRANT_AUTH_MODE` | string | `none`, `api_key`, `jwt`, or `jwt_token`. Default `none`. |
| `QDRANT_API_KEY` | secret | Full admin key, used in `api_key` mode. Environment-only. |
| `QDRANT_JWT_SECRET` | secret | Signing secret for `jwt` mode (self-signed, collection-scoped, refreshed before expiry). |
| `QDRANT_JWT_TOKEN` | secret | Pre-signed long-lived token for `jwt_token` mode, used as-is as the API key. |
| `QDRANT_JWT_TTL_SECONDS` | int | Lifetime of self-signed JWTs (default `3600`). |
| `QDRANT_JWT_MARKER_COLLECTION` | string | Optional `value_exists` registry collection for revocable JWTs. |
| `EMBEDDING_API_KEY` | secret | Embedding service API key, if the service requires one. |
| `RAG_ADMIN_TOKEN` | secret | Startup admin token. Enables `admin_*` MCP tools; never stored in the database. |
| `QDRANT_TLS_CA` | path | Custom CA bundle for Qdrant TLS verification. |
| `QDRANT_VERIFY` | bool | Verify Qdrant TLS certificates (default `true`). |
| `EMBEDDING_BASE_URL` | string | Embedding service URL (same as `--embedding-url`). |
| `EMBEDDING_MODEL` | string | Embedding model id (same as `--embedding-model`). |
| `RAG_DB_PATH` | path | SQLite path (same as `--db-path`). |

## Subcommands

| Command | What it does |
|---|---|
| `ragmoss serve` | Start the MCP server (default when no subcommand is given). |
| `ragmoss users create <username>` | Create a user (trusted local admin path). |
| `ragmoss users list` | List users. |
| `ragmoss users delete <username> [--delete-documents]` | Delete a user; shared documents go to grantees as co-owners. With the flag, sole-owner documents are also deleted from Qdrant. |
| `ragmoss tokens issue <username> [--label] [--expires-days]` | Issue a token, shown once. |
| `ragmoss tokens revoke <id>` | Revoke a token by id. |
| `ragmoss tokens list` | List tokens (never the secret itself). |
| `ragmoss qdrant init` | Create/validate the Qdrant collection. |
| `ragmoss version` | Print the version. |
