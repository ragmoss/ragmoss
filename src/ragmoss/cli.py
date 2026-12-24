"""Command line interface, in the style of ``vllm serve``.

``ragmoss serve`` is the default. Secrets come only from the
environment; CLI flags override env values.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Any

from .config import Settings, build_settings
from .db import Database
from .embeddings import build_embedding_client
from .errors import RagError
from .qdrant_store import QdrantStore
from .server import create_app
from .service import RagService

logger = logging.getLogger("ragmoss")


def _add_serve_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--host", help="Bind address")
    parser.add_argument("--port", type=int, help="Port")
    parser.add_argument("--qdrant-url", dest="qdrant_url", help="Qdrant URL")
    parser.add_argument("--embedding-url", dest="embedding_url", help="Embedding service URL")
    parser.add_argument("--embedding-model", dest="embedding_model", help="Embedding model id")
    parser.add_argument("--embedding-provider", dest="embedding_provider", help="openai|tei|ollama")
    parser.add_argument("--collection", help="Qdrant collection name")
    parser.add_argument("--db-path", dest="db_path", help="SQLite database path")
    parser.add_argument("--log-level", dest="log_level", help="Log level")
    parser.add_argument("--tls-cert", dest="tls_cert", help="TLS certificate file")
    parser.add_argument("--tls-key", dest="tls_key", help="TLS key file")
    parser.add_argument("--chunk-chars", dest="chunk_chars", type=int, help="Max chunk characters")
    parser.add_argument("--overlap-chars", dest="overlap_chars", type=int, help="Chunk overlap")
    parser.add_argument(
        "--max-doc-chars", dest="max_doc_chars", type=int, help="Max document characters"
    )
    parser.add_argument(
        "--max-doc-bytes", dest="max_doc_bytes", type=int, help="Max raw document bytes"
    )
    parser.add_argument("--prefetch-limit", dest="prefetch_limit", type=int, help="Prefetch limit")


def _settings_from_args(args: argparse.Namespace) -> Settings:
    overrides: dict[str, Any] = {}
    for name in (
        "host", "port", "qdrant_url", "embedding_url", "embedding_model",
        "embedding_provider", "collection", "db_path", "log_level",
        "tls_cert", "tls_key", "chunk_chars", "overlap_chars",
        "max_doc_chars", "max_doc_bytes", "prefetch_limit",
    ):
        value = getattr(args, name, None)
        if value is not None:
            overrides[name] = Path(value) if name in {"db_path", "tls_cert", "tls_key"} else value
    return build_settings(overrides)


def _open_db(settings: Settings) -> Database:
    return Database(settings.db_path)


async def _serve(args: argparse.Namespace) -> int:
    settings = _settings_from_args(args)
    settings.require_serving()
    logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
    db = _open_db(settings)
    try:
        embedding = build_embedding_client(settings)
        try:
            dim = await embedding.probe()
        except Exception as exc:  # noqa: BLE001 - clear startup failure
            print(f"Embedding probe failed: {exc}", file=sys.stderr)
            return 1
        if settings.embedding_dim and dim != settings.embedding_dim:
            print(
                f"Embedding dimension mismatch: probe returned {dim},"
                f" configured {settings.embedding_dim}",
                file=sys.stderr,
            )
            return 1
        qdrant = QdrantStore(settings)
        qdrant.ensure_collection(dim)
        service = RagService(settings, db, qdrant, embedding)
        recovered = await service.reconcile_pending()
        if recovered:
            logger.info("Re-indexed %s pending document(s)", recovered)
        app = create_app(settings, db, qdrant, embedding)
        run_kwargs: dict[str, Any] = {
            "transport": "http", "host": settings.host, "port": settings.port
        }
        if settings.tls_cert and settings.tls_key:
            run_kwargs["uvicorn_config"] = {
                "ssl_certfile": str(settings.tls_cert),
                "ssl_keyfile": str(settings.tls_key),
            }
        app.run(**run_kwargs)
        return 0
    finally:
        db.close()


def _cmd_users(args: argparse.Namespace) -> int:
    db = _open_db(build_settings())
    try:
        if args.action == "create":
            user = db.create_user(args.username)
            print(f"Created user {user.username} (id={user.id})")
        elif args.action == "delete":
            target = db.get_user_by_username(args.username)
            if target is None:
                print(f"User {args.username} not found", file=sys.stderr)
                return 1
            # CLI runs on the host: it is the trusted admin path.
            # The service handles document transfer/deletion rules.
            from ragmoss.embeddings import build_embedding_client
            from ragmoss.qdrant_store import QdrantStore

            settings = build_settings()
            result = RagService(
                settings, db, QdrantStore(settings), build_embedding_client(settings)
            ).delete_user(user_id=target.id, delete_documents=args.delete_documents)
            print(f"Deleted user {result['deleted_user']}")
            print(f"  deleted documents: {result['deleted_documents']}")
            print(f"  kept documents: {result['kept_documents']}")
        else:
            for user in db.list_users():
                print(f"{user.username}\t{user.id}")
        return 0
    finally:
        db.close()


def _cmd_tokens(args: argparse.Namespace) -> int:
    db = _open_db(build_settings())
    try:
        if args.action == "issue":
            user = db.get_user_by_username(args.username)
            if user is None:
                print(f"User {args.username} not found", file=sys.stderr)
                return 1
            token = RagService.generate_token()
            db.create_token(user_id=user.id, token=token, label=args.label,
                            expires_days=args.expires_days)
            print(f"Token for {args.username} (shown once):")
            print(token)
        elif args.action == "revoke":
            if not db.revoke_token(args.token_id):
                print(f"Token {args.token_id} not found or already revoked", file=sys.stderr)
                return 1
            print(f"Revoked token {args.token_id}")
        else:
            for record in db.list_tokens():
                print(f"{record.id}\t{record.user_id}\t{record.label or ''}"
                      f"\tcreated={record.created_at}\texpires={record.expires_at}"
                      f"\trevoked={record.revoked_at}")
        return 0
    finally:
        db.close()


def _cmd_ingest(args: argparse.Namespace) -> int:
    settings = build_settings()
    db = _open_db(settings)
    try:
        user = db.get_user_by_username(args.user)
        if user is None:
            print(f"User {args.user} not found", file=sys.stderr)
            return 1
        tags = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else None
        result = asyncio.run(
            RagService(settings, db, QdrantStore(settings), build_embedding_client(settings))
            .ingest_file(
                user=user, path=Path(args.path), space=args.space,
                title=args.title, source=args.source, tags=tags,
            )
        )
        print(
            f"Ingested {args.path}: doc_id={result.doc_id} "
            f"chunks={result.chunks} dedup={result.deduplicated}"
        )
        return 0
    finally:
        db.close()


def _cmd_qdrant_init(args: argparse.Namespace) -> int:
    settings = build_settings()
    settings.require_serving()
    qdrant = QdrantStore(settings)
    dim = settings.embedding_dim or 1024
    qdrant.ensure_collection(dim)
    print(f"Collection {settings.collection!r} is ready (dense dim {dim})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ragmoss", description="Self-hosted RAG MCP service")
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="Start the MCP server (default)")
    _add_serve_args(serve)
    serve.set_defaults(func=lambda args: asyncio.run(_serve(args)))

    users = sub.add_parser("users")
    user_sub = users.add_subparsers(dest="action", required=True)
    create = user_sub.add_parser("create")
    create.add_argument("username")
    create.set_defaults(func=_cmd_users)
    delete = user_sub.add_parser("delete")
    delete.add_argument("username")
    delete.add_argument(
        "--delete-documents", action="store_true",
        help="Also delete sole-owner documents from Qdrant and SQLite",
    )
    delete.set_defaults(func=_cmd_users)
    listing = user_sub.add_parser("list")
    listing.set_defaults(func=_cmd_users)

    tokens = sub.add_parser("tokens")
    token_sub = tokens.add_subparsers(dest="action", required=True)
    issue = token_sub.add_parser("issue")
    issue.add_argument("username")
    issue.add_argument("--label", default=None)
    issue.add_argument("--expires-days", type=int, default=None)
    issue.set_defaults(func=_cmd_tokens)
    revoke = token_sub.add_parser("revoke")
    revoke.add_argument("token_id", type=int)
    revoke.set_defaults(func=_cmd_tokens)
    tlist = token_sub.add_parser("list")
    tlist.set_defaults(func=_cmd_tokens)

    ingest = sub.add_parser(
        "ingest", help="Ingest a file (.txt, .md, .pdf, .docx, .odt, .html, .epub)"
    )
    ingest.add_argument("path")
    ingest.add_argument("--space", required=True)
    ingest.add_argument("--user", required=True, help="Username the file is ingested as")
    ingest.add_argument("--title", default=None)
    ingest.add_argument("--source", default=None)
    ingest.add_argument("--tags", default=None, help="Comma-separated tags")
    ingest.set_defaults(func=_cmd_ingest)

    qdrant = sub.add_parser("qdrant")
    qdrant_sub = qdrant.add_subparsers(dest="action", required=True)
    init_cmd = qdrant_sub.add_parser("init")
    init_cmd.set_defaults(func=_cmd_qdrant_init)

    version = sub.add_parser("version")
    version.set_defaults(func=lambda _args: print("ragmoss 0.1.0") or 0)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        # No subcommand: behave like `ragmoss serve`.
        serve_parser = argparse.ArgumentParser(add_help=False)
        _add_serve_args(serve_parser)
        known, _unknown = serve_parser.parse_known_args(argv or [])
        try:
            return asyncio.run(_serve(known))
        except RagError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    try:
        return args.func(args)
    except RagError as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
