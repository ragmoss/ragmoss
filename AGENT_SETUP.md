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
- Show a token exactly once, right after issuing it, and save it to the
  host-side header file `~/.config/ragmoss/token_header` (mode `600`,
  outside the repo) as a single line
  `Authorization: Bearer <your_token_here>`, replacing the placeholder
  with the printed token. Never put the token in `mcp.json` or a curl
  command.
- Stop if Qdrant or the embedding service is unreachable, or if
  Qdrant is older than 1.20: report what is wrong and what is needed.

## 3. Steps

1. Check Docker and the target host.
2. Start Qdrant (example in `docs/qdrant-example.yml`) if needed,
   and check the embedding service responds.
3. Configure `.env` from `.env.example` (locally only).
4. Start the service: `docker compose up -d` (or `docker run`).
5. Provision the collection: `docker compose run --rm ragmoss qdrant init`.
6. Create users with a password hash:
   `docker compose run --rm ragmoss users create <name> --password-hash '<hash>'`.
7. Log in and issue a token (password prompt on a TTY, or one line on
   stdin when piped):
   `docker compose run --rm ragmoss login <name> --label pi`.
   Save the printed token to `~/.config/ragmoss/token_header` as a
   single line `Authorization: Bearer <your_token_here>` (replace the
   placeholder with the printed token), and `chmod 600` the file.
8. Configure pi (`~/.pi/agent/mcp.json`) with the MCP URL and a
   `!sed 's/^Authorization: //' "$HOME/.config/ragmoss/token_header"`
   header so pi reads the header file at connect time. Reconnect pi
   after rotating the token.
9. Smoke test: store a document with `rag_store`, search it with
   `rag_search`, and confirm another user cannot see it.

## 3b. Uploading files (user only — not the agent)

Do not run `scripts/upload.sh` or any curl yourself, and never put
a token in a curl command or argv — tokens come from files, never
argv. Tell the user to upload from their own machine:

```bash
scripts/upload.sh paper.pdf ai_articles
```

The script reads the header from `~/.config/ragmoss/token_header`
(override with `RAGMOSS_TOKEN_HEADER_FILE`; base URL with
`RAGMOSS_URL`).

If the user uses raw curl instead, it must pass the header from a
file with `-H @`, not an inline header:

```bash
curl -H @$HOME/.config/ragmoss/token_header -X POST \
  -F "file=@paper.pdf" -F "space=ai_articles" \
  -F "title=..." -F "source=..." -F "tags=..." \
  "$RAGMOSS_URL/upload"
```

The user creates `~/.config/ragmoss/token_header` (outside the repo)
with a single line `Authorization: Bearer <your_token_here>`,
replaces the placeholder with the token printed by `ragmoss login`,
and `chmod 600`s the file.

It returns `{doc_id, deduplicated, chunks}`. There is no MCP
file-upload tool by design: files must not pass through the agent's
context.

## 4. Report back

Summarize what was configured (without secrets), which commands
ran, and what to verify manually. If any step was skipped, say why.
