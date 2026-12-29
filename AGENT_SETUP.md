# Agent setup guide

You are an agent setting up Ragmoss for a user. Follow this
file strictly. Do not invent URLs, ports, keys, or users.

## 1. Ask first, do not guess

If anything is unclear from the context, ask the user:

- Is Docker available? Where should `rag_data` live?
- Is there already a Qdrant instance (URL and API key), or
  should one be started from `docs/qdrant-example.yml`? Qdrant
  must be ≥ 1.20. Which access mode: `none`, `api_key`, `jwt`,
  or `jwt_token`?
- Embedding service: URL, model id, provider (`openai`, `tei`,
  `ollama`)? Is vLLM/TEI already running?
- Host/port and TLS: direct certificates or a reverse proxy?
- Usernames to create (with password hashes) and initial spaces?
- Where does pi run, and which token should be used there?

## 2. Safety

- Never commit `.env` or print API keys / tokens in chat or logs.
- Show a token exactly once, right after issuing it.
- Stop if Qdrant or the embedding service is unreachable, or if
  Qdrant is older than 1.20: report what is wrong and what is needed.

## 3. Steps

1. Check Docker and the target host.
2. Start Qdrant (example in `docs/qdrant-example.yml`) if needed,
   and check the embedding service responds.
3. Configure `.env` from `.env.example` (locally only).
4. Start the service: `docker compose up -d` (or `docker run`).
5. Provision the collection: `docker compose run --rm ragmoss qdrant init`.
6. Create a user. With a terminal, prompt for the password twice
   (hidden): `docker compose run --rm ragmoss users create <name>`.
   Non-interactively, read the password from stdin instead of prompting:
   `printf '%s\n' "$PASSWORD" | docker compose run --rm -T ragmoss users create <name> --password-stdin`
   (or a precomputed Argon2 hash with `--password-hash-stdin`).
7. Log in and issue a token. With a terminal, prompt for the password
   (hidden): `docker compose run --rm ragmoss login <name> --label pi`.
   Non-interactively: `printf '%s\n' "$PASSWORD" | docker compose run --rm -T ragmoss login <name> --password-stdin --label pi`.
8. Configure pi (`~/.pi/agent/mcp.json`) with the MCP URL, using the
   `!command` form that reads `$HOME/.config/ragmoss/auth_header` as
   the single source of truth — see
   [`docs/authentication.md`](docs/authentication.md).
9. Smoke test: store a document with `rag_store`, search it with
   `rag_search`, and confirm another user cannot see it.

## 3b. Uploading files (daily use)

Upload files with the HTTP endpoint, not through the MCP tools:

```bash
scripts/upload.sh paper.pdf ai_articles
```

`scripts/upload.sh` is a human-only convenience wrapper (not for MCP):
it takes the file and space as arguments (plus an optional third
argument, the title) and reads the header from
`$HOME/.config/ragmoss/auth_header`. How to set that file up is
described in [`docs/authentication.md`](docs/authentication.md).

It returns `{doc_id, deduplicated, chunks}`. There is no MCP
file-upload tool by design: files must not pass through the agent's
context.

## 4. Report back

Summarize what was configured (without secrets), which commands
ran, and what to verify manually. If any step was skipped, say why.
