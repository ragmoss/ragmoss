# Tools

All tools take the authenticated user from the Bearer token — never
from arguments. Admin tools require the startup admin token
(`RAG_ADMIN_TOKEN`).

## Storage and retrieval

| Tool | Arguments | Behaviour |
|---|---|---|
| `rag_store` | `text`, `space`, `title?`, `source?`, `tags?` | Chunk, embed, index. Identical text is deduplicated; a second uploader becomes a co-owner. |
| `rag_search` | `query`, `space?`, `top_k=10`, `mode=hybrid` | `hybrid` (dense + BM25 via RRF), `dense`, or `keyword`. `top_k` is clamped to 20. |
| `rag_list_spaces` | — | Spaces visible to the caller. |
| `rag_list_documents` | `space?` | Documents visible to the caller. |
| `rag_get_document` | `doc_id` | Full document, if visible. |
| `rag_delete` | `doc_id` | Owner only. Removes the caller's ownership; the last owner deletes the document. |
| `rag_stats` | — | Document/chunk counts per visible space. |

## Sharing

| Tool | Behaviour |
|---|---|
| `rag_share` | Owner asks another user for access (status `pending`). |
| `rag_list_share_requests` | Pending requests addressed to the caller. |
| `rag_accept_share` / `rag_decline_share` | Confirm or refuse a request. |
| `rag_revoke_share` | Owner revokes an accepted share. |
| `rag_unshare` | Grantee leaves a shared document. |

## Admin (startup admin token only)

| Tool | Behaviour |
|---|---|
| `admin_create_user` | Create a user. |
| `admin_issue_token` | Issue a token, shown once. |
| `admin_list_users` | List users. |
| `admin_delete_user` | Delete a user; shared documents are transferred to grantees as co-owners. With `delete_documents=true`, sole-owner documents are also deleted from Qdrant. |
