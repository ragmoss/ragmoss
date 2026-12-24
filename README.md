# agentic-rag

Self-hosted RAG for local AI agents. One MCP server, one Qdrant
collection, one SQLite database — with per-user tokens, spaces,
sharing with confirmation, and deduplication by content hash.

Built for local developers and small teams. Bring your own Qdrant
(and embedding service) if you want: the service provisions its
collection itself.

## Features

- MCP server (FastMCP, streamable HTTP) with Bearer tokens per user
- Hybrid search: dense embeddings + Qdrant BM25 full-text index, fused
  with RRF
- Spaces: scope searches to a category (`ai-articles`, `notes`, ...)
- Sharing: a document owner asks, the other user accepts, access is
  reversible
- Content-hash dedup: identical text uploaded by two users becomes
  co-ownership, not a share request
- Recursive structural chunking with heading context
- SQLite control plane (users, tokens, documents, shares, audit),
  Qdrant as a search projection
- CLI in the style of `vllm serve`: flags override environment

## Quick start

Requirements: Docker, a Qdrant instance (version ≥ 1.20), and an
embedding service (vLLM or TEI, see below).

```bash
docker run --rm -p 8000:8000 \
  -v rag_data:/data \
  -e QDRANT_URL=http://qdrant:6333 \
  -e EMBEDDING_BASE_URL=http://embedding:8001 \
  -e EMBEDDING_MODEL=Qwen/Qwen3-Embedding-0.6B \
  agentic-rag:0.1.0
```

Or with the included compose file (only `rag-mcp`):

```bash
cp .env.example .env   # fill in QDRANT_URL and EMBEDDING_BASE_URL
docker compose up -d
```

Create a user and a token:

```bash
docker compose run --rm rag-mcp users create alice
docker compose run --rm rag-mcp tokens issue alice --label pi
```

Configure pi (`~/.pi/agent/mcp.json`):

```json
{
  "mcpServers": {
    "rag": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

Tools: `rag_store`, `rag_search`, `rag_list_spaces`,
`rag_list_documents`, `rag_get_document`, `rag_delete`, `rag_stats`,
plus sharing tools (`rag_share`, `rag_accept_share`, ...). Tell the
agent to search before answering and to store important facts.

## Qdrant

Qdrant is not part of this repository. See
[`docs/qdrant-example.yml`](docs/qdrant-example.yml) for a local
example. The service creates and validates its collection on
startup (`rag-mcp qdrant init` does the same on demand).

## Embedding service

The embedding service is external. vLLM example:

```bash
vllm serve Qwen/Qwen3-Embedding-0.6B --runner pooling --port 8001
```

TEI example:

```bash
docker run --gpus all -p 8001:80 \
  -v tei_data:/data \
  ghcr.io/huggingface/text-embeddings-inference:cuda-1.10 \
  --model-id Qwen/Qwen3-Embedding-0.6B
```

Set `EMBEDDING_BASE_URL` to the service URL and `EMBEDDING_MODEL`
to the model id. The default provider is OpenAI-compatible
(`/v1/embeddings`); `tei` and `ollama` providers are also supported.

## Configuration

CLI flags override environment variables, which override defaults.
Secrets (`QDRANT_API_KEY`, `EMBEDDING_API_KEY`) are environment-only.

| Flag | Env | Default | Meaning |
|---|---|---|---|
| `--host` | — | `127.0.0.1` | Bind address |
| `--port` | — | `8000` | Port |
| `--qdrant-url` | `QDRANT_URL` | — | Qdrant URL |
| `--embedding-url` | `EMBEDDING_BASE_URL` | — | Embedding service URL |
| `--embedding-model` | `EMBEDDING_MODEL` | `Qwen/Qwen3-Embedding-0.6B` | Model id |
| `--collection` | — | `rag` | Qdrant collection |
| `--db-path` | `RAG_DB_PATH` | `data/rag.db` | SQLite path |
| `--chunk-chars` | — | `800` | Max chunk characters |
| `--tls-cert` / `--tls-key` | `RAG_TLS_CERT` / `RAG_TLS_KEY` | — | HTTPS |

## Development

```bash
uv sync --locked
uv run pytest
uv run ruff check .
uv run mypy src
```

## Documentation

- [`AGENT_SETUP.md`](AGENT_SETUP.md) — instructions for an agent
  setting this up for a user
- [`docs/architecture.md`](docs/architecture.md)
- [`docs/deployment.md`](docs/deployment.md)
- [`docs/operations.md`](docs/operations.md)
- [`docs/troubleshooting.md`](docs/troubleshooting.md)

## License

Apache-2.0 — see [`LICENSE`](LICENSE).
