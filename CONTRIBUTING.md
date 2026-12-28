# Contributing

## Development

```bash
uv sync --locked
uv run pytest
uv run ruff check .
uv run mypy src
```

## Workflow (Git Flow)

Ragmoss uses Git Flow. `main` holds only released versions (tagged
`vX.Y.Z`); `develop` is the permanent integration branch that accumulates
the next release.

### Branches

| Branch | Purpose |
|---|---|
| `main` | Released code only. Receives merges from `release/*` and `hotfix/*` only. |
| `develop` | Integration branch for the next release. Never deleted. |
| `feature/*` | One task. Branched from `develop`, merged back into `develop` only. |
| `release/*` | Short-lived. Cut from `develop` when a release is ready. |
| `hotfix/*` | Urgent fix. Branched from `main`, merged into `main` and `develop`. |

### Everyday work

1. Branch from `develop`: `feature/<short-name>` (or `fix/<short-name>`).
2. Open a pull request into `develop`; CI must pass.
3. Merge with a merge commit (not squash), so the individual
   conventional commits (`fix:`, `feat:`) stay visible in history.

### Releasing

1. Cut `release/<version>` from `develop` when the next batch is ready.
   The version is decided at this point from the commits since the
   last tag: any `feat:` → minor bump, only `fix:` → patch bump,
   `!` / `BREAKING CHANGE` → major bump.
2. Freeze the branch: only bugfixes, documentation and the version
   bump (`pyproject.toml`, `uv.lock`). No new features.
3. When CI is green, merge `release/<version>` into `main` (merge
   commit), tag the merge commit `v<version>`, then merge the branch
   back into `develop` and delete it.
4. The `v*` tag triggers the Docker image build (GHCR) and the
   versioned docs deployment. Never publish `:latest` or a versioned
   tag from `develop` or a feature branch.

### Hotfixes

1. Branch `hotfix/<short-name>` from `main` (the last release tag).
2. Fix, then merge into `main` (merge commit), tag `v<version>`
   (patch bump), then merge into `develop` and delete the branch.

## Rules

- Keep public documentation in English and free of secrets.
- Do not commit `PLAN.md`, `.env`, or local skill files.
