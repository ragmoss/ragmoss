import getpass
import io
import sys

import pytest

import ragmoss.cli as cli
from ragmoss.db import Database
from ragmoss.passwords import hash_password


def _patch_db(monkeypatch, settings):
    monkeypatch.setattr(cli, "build_settings", lambda *args, **kwargs: settings)


def _create_alice(db: Database) -> None:
    db.create_user("alice", password_hash=hash_password("secret123"))


def _token_count(db: Database) -> int:
    return db._conn.execute("SELECT COUNT(*) FROM tokens").fetchone()[0]


def test_login_prompts_for_password(settings, db, monkeypatch, capsys):
    _patch_db(monkeypatch, settings)
    _create_alice(db)
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": "secret123")

    assert cli.main(["login", "alice"]) == 0
    assert "Token for alice" in capsys.readouterr().out
    assert _token_count(db) == 1


def test_login_wrong_password_via_prompt(settings, db, monkeypatch, capsys):
    _patch_db(monkeypatch, settings)
    _create_alice(db)
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": "wrong")

    assert cli.main(["login", "alice"]) == 1
    assert "Invalid credentials" in capsys.readouterr().err
    assert _token_count(db) == 0


def test_login_password_stdin(settings, db, monkeypatch, capsys):
    _patch_db(monkeypatch, settings)
    _create_alice(db)
    monkeypatch.setattr(sys, "stdin", io.StringIO("secret123\n"))

    assert cli.main(["login", "alice", "--password-stdin"]) == 0
    assert "Token for alice" in capsys.readouterr().out
    assert _token_count(db) == 1


def test_login_password_stdin_empty_rejected(settings, db, monkeypatch, capsys):
    _patch_db(monkeypatch, settings)
    _create_alice(db)
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n"))

    assert cli.main(["login", "alice", "--password-stdin"]) == 1
    assert capsys.readouterr().err != ""
    assert _token_count(db) == 0


def test_login_prompt_eof_returns_1_without_token(settings, db, monkeypatch, capsys):
    def _abort(prompt=""):
        raise EOFError

    _patch_db(monkeypatch, settings)
    _create_alice(db)
    monkeypatch.setattr(getpass, "getpass", _abort)

    assert cli.main(["login", "alice"]) == 1
    assert capsys.readouterr().err != ""
    assert _token_count(db) == 0


def test_login_rejects_password_positional():
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["login", "alice", "secret123"])
    assert excinfo.value.code == 2
