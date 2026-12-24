# Configuration

CLI flags override environment variables, which override defaults.
Secrets are environment-only and are never accepted as CLI flags.

## CLI flags (`rag-mcp serve`)

| Flag | Default | Meaning |
|---|---|---|
| `--host` | `127.0.0.1` | Bind address |
| `--port` | `8000` | Port |
| `--qdrant-url` | — | Qdrant URL (`QDRANT_URL`) |
| `--embedding-url` | — | Embedding service URL (`EMBEDDING_BASE_URL`) |
| `--embedding-model` | `Qwen/Qwen3-Embedding-0.6B` | Model id |
| `--embedding-provider` | `openai` | `openai`, `tei`, or `ollama` |
| `--collection` | `rag` | Qdrant collection |
| `--db-path` | `data/rag.db` | SQLite path (`RAG_DB_PATH`) |
| `--log-level` | `INFO` | Log level |
| `--tls-cert` / `--tls-key` | — | HTTPS certificates |
| `--chunk-chars` | `800` | Max chunk characters |
| `--overlap-chars` | `120` | Chunk overlap |
| `--max-doc-chars` | `1000000` | Max processed document size |
| `--max-doc-bytes` | `20971520` | Max raw file size (file import) |
| `--prefetch-limit` | `50` | Hybrid prefetch limit |

## Environment only

`QDRANT_API_KEY`, `EMBEDDING_API_KEY`, `RAG_ADMIN_TOKEN`
(startup admin token), `QDRANT_TLS_CA`, `QDRANT_VERIFY`.

## Subcommands

`rag-mcp serve` (default), `rag-mcp users create|list|delete`,
`rag-mcp tokens issue|revoke|list`, `rag-mcp qdrant init`,
`rag-mcp version`.
