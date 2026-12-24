# Configuration

CLI flags override environment variables, which override defaults.
Secrets are environment-only and are never accepted as CLI flags.

## CLI flags (`rag-mcp serve`)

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
| `QDRANT_API_KEY` | secret | Qdrant API key. Environment-only: never pass it as a flag. |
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
| `rag-mcp serve` | Start the MCP server (default when no subcommand is given). |
| `rag-mcp users create <username>` | Create a user (trusted local admin path). |
| `rag-mcp users list` | List users. |
| `rag-mcp users delete <username> [--delete-documents]` | Delete a user; shared documents go to grantees as co-owners. With the flag, sole-owner documents are also deleted from Qdrant. |
| `rag-mcp tokens issue <username> [--label] [--expires-days]` | Issue a token, shown once. |
| `rag-mcp tokens revoke <id>` | Revoke a token by id. |
| `rag-mcp tokens list` | List tokens (never the secret itself). |
| `rag-mcp qdrant init` | Create/validate the Qdrant collection. |
| `rag-mcp version` | Print the version. |
