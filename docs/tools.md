# Tools

All tools take the authenticated user from the Bearer token — never
from arguments. Admin tools require the startup admin token
(`RAG_ADMIN_TOKEN`).

## Storage and retrieval

### `rag_store`

Store text in a space. The text is chunked (recursive structural
chunking, ~800 characters), embedded, and indexed. Identical text
is deduplicated; a second uploader becomes a co-owner.

| Argument | Type | Required | Description |
|---|---|---|---|
| `text` | string | yes | Text to store. Limited by `max_doc_chars`. |
| `space` | string | yes | Category, e.g. `ai-articles`. |
| `title` | string | no | Display title. |
| `source` | string | no | Where the text came from (URL, file name). |
| `tags` | list[string] | no | Free-form tags. |

Returns `doc_id`, `deduplicated`, `chunks`.

### `rag_search`

Search stored knowledge.

| Argument | Type | Required | Description |
|---|---|---|---|
| `query` | string | yes | Search query. |
| `space` | string | no | Restrict to one space. |
| `top_k` | int | no (default `10`) | Results to return, clamped to 1–20. |
| `mode` | string | no (default `hybrid`) | `hybrid` (dense + BM25 via RRF), `dense`, or `keyword`. |
| `visibility` | string | no (default `all`) | `all` (own + shared-in), `mine` (own only), or `shared` (shared-in only). |

### `rag_list_spaces`

List spaces visible to the caller. No arguments.

### `rag_list_documents`

| Argument | Type | Required | Description |
|---|---|---|---|
| `space` | string | no | Only documents in this space. |

### `rag_get_document`

| Argument | Type | Required | Description |
|---|---|---|---|
| `doc_id` | string | yes | Document id. Visible documents only. |

### `rag_delete`

| Argument | Type | Required | Description |
|---|---|---|---|
| `doc_id` | string | yes | Document id. Owner only. Removes the caller's ownership; the last owner deletes the document. |

### `rag_stats`

Counts of visible documents and chunks per space. No arguments.

## Sharing

### `rag_share`

| Argument | Type | Required | Description |
|---|---|---|---|
| `doc_id` | string | yes | Document id. Owner only. |
| `target_username` | string | yes | User to ask for access. Status becomes `pending`. |

### `rag_list_share_requests`

Pending requests addressed to the caller. No arguments.

### `rag_accept_share` / `rag_decline_share`

| Argument | Type | Required | Description |
|---|---|---|---|
| `grant_id` | int | yes | Grant id from `rag_list_share_requests`. |

### `rag_revoke_share`

| Argument | Type | Required | Description |
|---|---|---|---|
| `doc_id` | string | yes | Document id. Owner only. |
| `target_username` | string | yes | User whose access to revoke. |

### `rag_unshare`

| Argument | Type | Required | Description |
|---|---|---|---|
| `doc_id` | string | yes | Leave a shared document (grantee only). |

## Admin (startup admin token only)

### `admin_create_user`

| Argument | Type | Required | Description |
|---|---|---|---|
| `username` | string | yes | New username. |

### `admin_issue_token`

| Argument | Type | Required | Description |
|---|---|---|---|
| `username` | string | yes | Token owner. |
| `label` | string | no | Human-readable label. |
| `expires_days` | int | no | Expiry in days; omit for no expiry. |

Returns the token, shown once.

### `admin_list_users`

List users. No arguments.

### `admin_delete_user`

| Argument | Type | Required | Description |
|---|---|---|---|
| `username` | string | yes | User to delete. |
| `delete_documents` | bool | no (default `false`) | Also delete sole-owner documents from Qdrant and SQLite. By default, shared documents are transferred to grantees as co-owners. |
