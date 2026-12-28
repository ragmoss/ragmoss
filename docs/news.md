# News

Reverse-chronological project news. Releases are generated from
Conventional Commits; this page is for announcements, papers, and
highlights that do not fit a changelog entry.

## 2026-12-24 — File uploads via HTTP endpoint

`ragmoss 0.2.0`: files (PDF, txt, md, docx, odt, html, epub) can be
uploaded directly through the `POST /upload` HTTP endpoint — no
CLI needed, no base64 through the agent's context. Images are
published to GHCR (`ghcr.io/ragmoss/ragmoss`) on every release.

## 2026-12-24 — First release

`ragmoss 0.1.0`: MCP server, Qdrant + SQLite, spaces, sharing
with confirmation, per-user tokens, and a GHCR image.

## Template for future entries

Add one entry per announcement, newest first:

```markdown
## YYYY-MM-DD — Title

One or two sentences. Link to the paper, post, or release.
```
