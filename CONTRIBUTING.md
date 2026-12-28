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
4. No direct pushes anywhere: every change, however small, goes
   through a pull request. `main` receives only merges from
   `release/*`/`hotfix/*` and the release-please PR.

### Releasing

1. Cut `release/<next>` from `develop` when the next batch is ready.
   The name is only a placeholder (e.g. `release/next` or
   `release/0.4.0`): the final version is decided by release-please
   after the merge into `main`, not when the branch is cut.
2. Freeze the branch: only bugfixes, documentation and tests.
   No new features, and no version bump — release-please does it.
3. When CI is green, merge `release/<next>` into `main` (merge
   commit, never squash), then merge the branch back into `develop`
   and delete it.
4. release-please runs on `main`: it computes the next version
   from the conventional commits since the last tag (`feat:` →
   minor, only `fix:` → patch, `!` / `BREAKING CHANGE` → major),
   opens a release PR bumping `pyproject.toml` and `uv.lock` and
   updating `CHANGELOG.md`, auto-merges it and creates the GitHub
   Release and the `vX.Y.Z` tag. The tag then triggers the Docker
   image build (GHCR) and the versioned docs deployment. Never
   publish `:latest` or a versioned tag from `develop` or a feature
   branch.

### Hotfixes

1. Branch `hotfix/<short-name>` from `main` (the last release tag).
2. Fix, then merge into `main` (merge commit). release-please bumps
   the patch version and creates the tag; GHCR and docs fire on the
   tag.
3. Merge `main` back into `develop` to sync the fix and the bumped
   version, then delete the hotfix branch.

### CI/CD

| Workflow | Trigger | What it does |
|---|---|---|
| `ci.yml` | push to `main`, `develop`, `release/*`, `hotfix/*`; all pull requests | ruff, mypy, pytest, bandit |
| `commitlint.yml` | all pull requests | Enforces Conventional Commits on every commit in the PR (merge commits exempt) |
| `release-please.yml` | push to `main` only | Computes the next version from conventional commits since the last tag, opens a release PR (version bump in `pyproject.toml`/`uv.lock`, `CHANGELOG.md`), auto-merges it and creates the GitHub Release + `vX.Y.Z` tag |
| `docker.yml` | `v*` tags only | Builds and pushes `ghcr.io/ragmoss/ragmoss:<tag>` and `:latest` |
| `docs.yml` | `v*` tags only | Deploys the versioned docs with `mike` |

Nothing is published from `develop` or feature branches: only a
`v*` tag, created by release-please on `main`, releases anything.
Release-PR auto-merge requires "Allow auto-merge" enabled in the
repository settings.

The tag appears only when the release-please PR merges into `main`.
If CI is red, auto-merge simply waits — no tag, no GHCR publish.
Fix the cause (in `develop` or via a hotfix), let CI go green, and
the auto-merge finishes the release. Never merge a red release PR
by hand. If the commits since the last tag are only `ci:`/`docs:`/`chore:`,
release-please opens no release PR and creates no tag — that is
normal, there is no version bump to make. The `release/*` branch
still merges into `main` as usual; nothing is published, because
there is no `feat:`/`fix:` to release.

## Commit messages

Commit messages follow Conventional Commits: `type(scope): description`
(lowercase type, imperative description). This is enforced in CI
(`commitlint.yml`, config in `.commitlintrc.json`) on every pull
request, so a non-conventional commit blocks the merge. Valid types:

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
