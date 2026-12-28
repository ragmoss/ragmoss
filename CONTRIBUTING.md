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

There is no release-please: version bumps are manual commits in the
`release/*` branch, and the GitHub Release page is created manually
for the new tag. The Docker image to GHCR and the docs deployment are
still automatic — they are triggered by the `v*` tag itself, not by
any versioning tool.

### Hotfixes

1. Branch `hotfix/<short-name>` from `main` (the last release tag).
2. Fix, then merge into `main` (merge commit), tag `v<version>`
   (patch bump), then merge into `develop` and delete the branch.

## Commit messages

Commit messages follow Conventional Commits: `type(scope): description`
(lowercase type, imperative description). Valid types:

| Type | Meaning | Version bump |
|---|---|---|
| `feat:` | New user-facing functionality | minor |
| `fix:` | Bug fix | patch |
| `build:` | Build system / external dependencies (e.g. `docker-compose`) | — |
| `ci:` | CI configuration (GitHub Actions) | — |
| `docs:` | Documentation only | — |
| `style:` | Formatting, no behaviour change | — |
| `refactor:` | Refactoring, no feature or fix | — |
| `perf:` | Performance improvement | — |
| `test:` | Tests | — |
| `chore:` | Routine changes not covered above | — |
| `revert:` | Reverts a previous commit | — |

Rules:

- The scope is a noun naming the affected area, in parentheses:
  `feat(docker): ...`, `fix(serve): ...`. A scope is never an issue
  number or a bare word used as a type.
- Breaking changes are marked with `!` after the type or scope
  (`feat!: ...`) or with `BREAKING CHANGE:` in the footer → major bump.
- Reference an issue at the end, in parentheses:
  `fix: drop max_request_body_size from serve run_kwargs (#40)`.
  Never put the issue number in the type position: `fix(#44): ...`
  is not valid.
- Only changes to the package itself (`src/`, `pyproject.toml`)
  count as `feat:`/`fix:` for versioning. Deployment examples such
  as `docker-compose.yml` are `build(docker-compose): ...` or
  `chore(docker): ...`, not features.
- Invalid prefixes: `docker:`, `bug-44`, `update:`, `misc:`.

## Rules

- Keep public documentation in English and free of secrets.
- Do not commit `PLAN.md`, `.env`, or local skill files.
