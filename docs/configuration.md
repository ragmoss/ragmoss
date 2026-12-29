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
| `--qdrant-auth-mode` | string | `none` | `none`, `api_key`, `jwt`, or `jwt_token` |
| `--qdrant-jwt-ttl-seconds` | int | `3600` | Lifetime of self-signed JWTs |
| `--file-storage-dir` | path | — | Encrypted original-file storage (env: `RAG_FILE_STORAGE_DIR`) |
| `--session-ttl-minutes` | int | `30` | Web UI user session TTL |
| `--admin-session-ttl-minutes` | int | `15` | Web UI admin session TTL |

## Environment only

| Variable | Type | Meaning |
|---|---|---|
| `QDRANT_API_KEY` | secret | Full admin key, used in `api_key` mode. Environment-only. |
| `QDRANT_JWT_SECRET` | secret | Signing secret for `jwt` mode (self-signed, collection-scoped, refreshed). |
| `QDRANT_JWT_TOKEN` | secret | Pre-signed long-lived token for `jwt_token` mode, used as-is. |
| `QDRANT_JWT_MARKER_COLLECTION` | string | Optional `value_exists` registry collection for revocable JWTs. |
| `EMBEDDING_API_KEY` | secret | Embedding service API key, if the service requires one. |
| `RAG_ADMIN_TOKEN` | secret | Startup admin token. Enables `admin_*` tools and `/admin/`; never stored in the database. |
| `RAG_STORAGE_KEY` | secret | Fernet key for encrypted file storage. Required when file storage is enabled. |
| `QDRANT_TLS_CA` | path | Custom CA bundle for Qdrant TLS verification. |
| `QDRANT_VERIFY` | bool | Verify Qdrant TLS certificates (default `true`). |

## Subcommands

| Command | What it does |
|---|---|
| `ragmoss serve` | Start the MCP server (default when no subcommand is given). |
| `ragmoss users create <username> [--password-stdin \| --password-hash-stdin]` | Create a user. Prompts for the password twice (hidden) by default; `--password-stdin` reads a plaintext password from stdin, `--password-hash-stdin` reads a precomputed Argon2 hash from stdin. Passwords are never accepted as command-line arguments. |
| `ragmoss users list` | List users. |
| `ragmoss users disable <username>` / `enable` | Block or unblock a user (all tokens stop working while disabled). |
| `ragmoss users delete <username> [--keep-documents]` | Delete a user; by default sole-owner documents are deleted. |
| `ragmoss login <username> [--password-stdin] [--label] [--scopes]` | Log in by password and print a token once. Prompts for the password (hidden) by default; `--password-stdin` reads it from stdin. Passwords are never accepted as command-line arguments. |
| `ragmoss tokens issue <username> [--label] [--expires-days] [--scopes]` | Issue a token, shown once. |
| `ragmoss tokens revoke <id>` | Revoke a token by id. |
| `ragmoss tokens list` | List tokens (never the secret itself). |
| `ragmoss ingest <path> --space --user` | Ingest a file (`.txt`, `.md`, `.pdf`, `.docx`, `.odt`, `.html`, `.epub`). |
| `ragmoss qdrant init` | Create/validate the Qdrant collection. |
| `ragmoss version` | Print the version. |
