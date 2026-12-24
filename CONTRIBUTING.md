# Contributing

## Development

```bash
uv sync --locked
uv run pytest
uv run ruff check .
uv run mypy src
```

## Workflow

- Branch from `main`: `feature/*` or `fix/*`.
- Open a pull request; CI must pass.
- Keep public documentation in English and free of secrets.
- Do not commit `PLAN.md`, `.env`, or local skill files.
