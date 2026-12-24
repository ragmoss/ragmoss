# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 RAG_DB_PATH=/data/rag.db
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src
RUN useradd --system --uid 10001 --home-dir /app rag \
    && mkdir -p /data \
    && chown -R rag:rag /app /data
USER rag
ENV PATH="/app/.venv/bin:$PATH"
VOLUME ["/data"]
ENTRYPOINT ["rag-mcp"]
CMD ["serve"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"
LABEL org.opencontainers.image.title="agentic-rag" \
      org.opencontainers.image.description="Self-hosted RAG MCP service for local AI agents" \
      org.opencontainers.image.licenses="Apache-2.0"
