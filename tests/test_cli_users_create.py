import getpass
import io
import sys

import pytest

import ragmoss.cli as cli
from ragmoss.passwords import hash_password, verify_password


def _patch_db(monkeypatch, settings):
    monkeypatch.setattr(cli, "build_settings", lambda *args, **kwargs: settings)


def _prompt_twice(values):
    iterator = iter(values)
    return lambda prompt="": next(iterator)


def test_users_create_prompts_twice_and_hashes(settings, db, monkeypatch):
    _patch_db(monkeypatch, settings)
    monkeypatch.setattr(getpass, "getpass", _prompt_twice(["secret123", "secret123"]))

    assert cli.main(["users", "create", "alice"]) == 0
    user = db.get_user_by_username("alice")
    assert user is not None
    assert user.password_hash is not None
    assert verify_password("secret123", user.password_hash)


def test_users_create_confirmation_mismatch_creates_no_user(settings, db, monkeypatch, capsys):
    _patch_db(monkeypatch, settings)
    monkeypatch.setattr(getpass, "getpass", _prompt_twice(["secret123", "different"]))

    assert cli.main(["users", "create", "alice"]) == 1
    assert "Passwords do not match" in capsys.readouterr().err
    assert db.get_user_by_username("alice") is None


def test_users_create_prompt_eof_creates_no_user(settings, db, monkeypatch, capsys):
    def _abort(prompt=""):
        raise EOFError

    _patch_db(monkeypatch, settings)
    monkeypatch.setattr(getpass, "getpass", _abort)

    assert cli.main(["users", "create", "alice"]) == 1
    assert capsys.readouterr().err != ""
    assert db.get_user_by_username("alice") is None


def test_users_create_password_stdin(settings, db, monkeypatch):
    _patch_db(monkeypatch, settings)
    monkeypatch.setattr(sys, "stdin", io.StringIO("secret123\n"))

    assert cli.main(["users", "create", "alice", "--password-stdin"]) == 0
    user = db.get_user_by_username("alice")
    assert user is not None
    assert user.password_hash is not None
    assert verify_password("secret123", user.password_hash)


def test_users_create_password_hash_stdin_stores_hash_verbatim(settings, db, monkeypatch):
    _patch_db(monkeypatch, settings)
    supplied = hash_password("secret123")
    monkeypatch.setattr(sys, "stdin", io.StringIO(supplied + "\n"))

    assert cli.main(["users", "create", "alice", "--password-hash-stdin"]) == 0
    user = db.get_user_by_username("alice")
    assert user is not None
    assert user.password_hash == supplied


def test_users_create_stdin_flags_are_mutually_exclusive(settings, db, monkeypatch, capsys):
    _patch_db(monkeypatch, settings)
    monkeypatch.setattr(sys, "stdin", io.StringIO("secret123\n"))

    assert (
        cli.main(["users", "create", "alice", "--password-stdin", "--password-hash-stdin"]) == 1
    )
    assert capsys.readouterr().err != ""
    assert db.get_user_by_username("alice") is None


def test_users_create_rejects_old_password_flags():
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["users", "create", "alice", "--password", "secret123"])
    assert excinfo.value.code == 2

    with pytest.raises(SystemExit) as excinfo:
        cli.main(["users", "create", "alice", "--password-hash", "hash"])
    assert excinfo.value.code == 2
