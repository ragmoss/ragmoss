## Quick start

Everything runs from one `docker-compose.yml`: Ollama
(embedding model), Qdrant, and Ragmoss. Requirements: Docker
with the Compose plugin. No local Ollama or Qdrant install
needed — the compose file can start all three services.

Prebuilt images are published to GHCR on every release:
`ghcr.io/ragmoss/ragmoss:latest` (or a pinned version such as
`ghcr.io/ragmoss/ragmoss:0.1.0`). The compose file pulls the
image by default — no local build needed. It defaults to the Ollama
embedding provider with the `qwen3-embedding:0.6b` model
(the Ollama tag for the project's `Qwen/Qwen3-Embedding-0.6B`
default; 1024-dimensional vectors, matching the default
`EMBEDDING_DIM`).
No `.env` is needed for the defaults above. To override
them, copy [`.env.example`](.env.example) to `.env` and edit
the values first.

```bash
docker compose --profile ollama up -d ollama qdrant
docker compose --profile ollama exec ollama ollama pull qwen3-embedding:0.6b
docker compose --profile ollama up -d ragmoss
```

### Variant: host-installed Ollama

If Ollama is already installed on the host, skip the `ollama`
compose service and point Ragmoss at the host instead. Pull
the model and start Ollama on the host, bound to all
interfaces so the container can reach it:

```bash
ollama pull qwen3-embedding:0.6b
OLLAMA_HOST=0.0.0.0:11434 ollama serve   # leave running
```

Create `.env` (copy [`.env.example`](.env.example) and edit)
and set the Ollama values — the compose file resolves the
rest from its defaults:

```ini
QDRANT_URL=http://qdrant:6333
EMBEDDING_BASE_URL=http://host.docker.internal:11434
EMBEDDING_PROVIDER=ollama
EMBEDDING_MODEL=qwen3-embedding:0.6b
EMBEDDING_DIM=1024
```

Then start only Qdrant and Ragmoss (no `--profile ollama`,
so the containerized Ollama is not started):

```bash
docker compose up -d qdrant ragmoss
```

Then create a user and log in to get a token:

```bash
docker compose run --rm ragmoss users create alice --password-hash '<argon2-hash>'
docker compose run --rm ragmoss login alice '<password>' --label pi
```

Configure pi (`~/.pi/agent/mcp.json`) with the token from the
`login` command. The compose file publishes the server on host
port `8765`:

```json
{
  "mcpServers": {
    "rag": {
      "url": "http://127.0.0.1:8765/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

Then ask the agent to store a fact and search for it. For a
fresh install, an agent can also follow
[`AGENT_SETUP.md`](AGENT_SETUP.md). The web UIs live on the same
port: `/ui/` (user) and `/admin/` (admin).

On startup Ragmoss probes Ollama and creates/validates its
Qdrant collection, so a wrong `EMBEDDING_MODEL` or a stopped
Ollama fails fast instead of silently indexing nothing.

## Usage in pi: embed a PDF and ask about it

This example uses any PDF you have on disk — no sample PDF
ships with Ragmoss. Suppose it is `paper.pdf` in the current
directory. Upload it from the host terminal, then ask pi about
it; pi finds it through the MCP tools, not by reading the file
itself.

1. Upload the PDF with the token printed by `login` above. Do
   not paste the file into pi's chat: upload goes through the
   HTTP endpoint, so the file never passes through the agent's
   context.

   ```bash
   curl -X POST -H "Authorization: Bearer <token>" \
     -F "file=@paper.pdf" -F "space=research" -F "title=Paper" \
     http://127.0.0.1:8765/upload
   ```

   The response confirms the upload, e.g.
   `{"doc_id": "…", "deduplicated": false, "chunks": 12}`.
   PDF chunks keep their page number, so answers can cite the
   page. Re-uploading the same file returns
   `"deduplicated": true` instead of indexing it twice.

   **Variant: let pi run the upload.** If pi has shell access
   and can reach both the file and the token, you do not need
   to run the `curl` yourself — ask pi to do it:

   > Upload `paper.pdf` to the `research` space via
   > `POST /upload` with my token, then tell me the `doc_id`
   > and chunk count.

   Pi runs the same `curl` above and reports the response.
   Do not ask pi to paste the file into chat and store it with
   `rag_store` instead: `rag_store` takes plain text only, so
   that path loses PDF parsing and page numbers. If pi
   cannot reach the file or the token, run the `curl` above
   yourself.

2. In pi, ask a question about the paper, and tell the agent
   to answer from Ragmoss:

   > Search the `research` space with `rag_search` and summarize
   > what this paper says about its main result.

   Pi calls `rag_search` with the `research` space, gets back
   the matching chunks, and answers from them. To see the
   stored documents, ask pi to list the spaces with
   `rag_list_spaces` first.

3. To add more knowledge, either upload another file the same
   way (step 1), or ask pi to store a short fact directly:

   > Store this fact in the `research` space with `rag_store`:
   > "The paper's main result is …".

   Then ask pi to search for it — it should come back from
   `rag_search` even without the PDF.

