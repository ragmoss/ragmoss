import io
import os
import sys
from pathlib import Path
from unittest import mock

import pytest

from ragmoss.cli import main
from ragmoss.db import Database
from ragmoss.passwords import hash_password


@pytest.fixture()
def db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "rag.db"
    monkeypatch.setenv("RAG_DB_PATH", str(path))
    return path


def _create_user(db_path: Path, username: str, password: str) -> None:
    db = Database(db_path)
    try:
        db.create_user(username, password_hash=hash_password(password))
    finally:
        db.close()


def _token_from_stdout(captured: pytest.CaptureFixture[str]) -> str:
    lines = captured.readouterr().out.strip().splitlines()
    assert len(lines) == 2, captured.out
    assert lines[0].startswith("Token for ")
    assert "(shown once)" in lines[0]
    return lines[1]


def _verify(db_path: Path, token: str) -> bool:
    db = Database(db_path)
    try:
        return db.verify_token(token) is not None
    finally:
        db.close()


def _set_stdin(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(text))


class _TtyStdin(io.StringIO):
    def isatty(self) -> bool:  # noqa: D102 - test double
        return True

    def readline(self, *args: object, **kwargs: object) -> str:  # noqa: D102
        raise AssertionError("stdin must not be read on a TTY; getpass is used")


def test_login_password_from_piped_stdin(
    db_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _create_user(db_path, "alice", "secret123")
    _set_stdin(monkeypatch, "secret123\n")
    assert main(["login", "alice", "--label", "test"]) == 0
    assert _verify(db_path, _token_from_stdout(capsys))


def test_login_password_from_getpass_when_tty(
    db_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _create_user(db_path, "alice", "secret123")
    monkeypatch.setattr("sys.stdin", _TtyStdin())
    with mock.patch("ragmoss.cli.getpass.getpass", return_value="secret123") as getpass_mock:
        assert main(["login", "alice"]) == 0
    getpass_mock.assert_called_once_with("Password: ")
    assert _verify(db_path, _token_from_stdout(capsys))


def test_login_empty_stdin_fails_without_token(
    db_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _create_user(db_path, "alice", "secret123")
    _set_stdin(monkeypatch, "")
    assert main(["login", "alice"]) == 1
    captured = capsys.readouterr()
    assert "Password required" in captured.err
    assert captured.out == ""


def test_login_empty_getpass_fails_without_token(
    db_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _create_user(db_path, "alice", "secret123")
    monkeypatch.setattr("sys.stdin", _TtyStdin())
    with mock.patch("ragmoss.cli.getpass.getpass", return_value=""):
        assert main(["login", "alice"]) == 1
    captured = capsys.readouterr()
    assert "Password required" in captured.err
    assert captured.out == ""


def test_login_password_with_spaces_and_crlf_preserved(
    db_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _create_user(db_path, "alice", " secret123 ")
    _set_stdin(monkeypatch, " secret123 \r\n")
    assert main(["login", "alice"]) == 0
    assert _verify(db_path, _token_from_stdout(capsys))


@pytest.mark.parametrize("username,password", [("alice", "wrong"), ("ghost", "secret123")])
def test_login_bad_credentials_are_uniform(
    db_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    username: str,
    password: str,
) -> None:
    _create_user(db_path, "alice", "secret123")
    _set_stdin(monkeypatch, password + "\n")
    assert main(["login", username]) == 1
    captured = capsys.readouterr()
    assert captured.err.strip() == "Invalid credentials"
    assert captured.out == ""


def test_login_positional_password_is_rejected(db_path: Path) -> None:
    _create_user(db_path, "alice", "secret123")
    with pytest.raises(SystemExit) as exc_info:
        main(["login", "alice", "secret123"])
    assert exc_info.value.code == 2


def test_users_create_via_stdin_then_login(
    db_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _set_stdin(monkeypatch, "newpass\n")
    assert main(["users", "create", "bob"]) == 0
    assert "Created user bob" in capsys.readouterr().out
    _set_stdin(monkeypatch, "newpass\n")
    assert main(["login", "bob"]) == 0
    assert _verify(db_path, _token_from_stdout(capsys))


def test_users_create_via_getpass(
    db_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", _TtyStdin())
    with mock.patch("ragmoss.cli.getpass.getpass", return_value="newpass") as getpass_mock:
        assert main(["users", "create", "carol"]) == 0
    getpass_mock.assert_called_once_with("Password: ")
    assert "Created user carol" in capsys.readouterr().out


def test_users_create_with_password_hash_does_not_prompt(
    db_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", _TtyStdin())
    with mock.patch(
        "ragmoss.cli.getpass.getpass",
        side_effect=AssertionError("getpass must not be called with --password-hash"),
    ):
        assert main(["users", "create", "dave", "--password-hash", hash_password("x")]) == 0
    assert "Created user dave" in capsys.readouterr().out


def test_users_create_rejects_password_flag(db_path: Path) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["users", "create", "erin", "--password", "x"])
    assert exc_info.value.code == 2


def test_tokens_issue_still_prints_once_and_verifies(
    db_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _create_user(db_path, "alice", "secret123")
    assert main(["tokens", "issue", "alice", "--label", "test"]) == 0
    assert _verify(db_path, _token_from_stdout(capsys))


@pytest.mark.skipif(not hasattr(os, "fork"), reason="requires a Unix pty")
def test_login_pty_password_is_not_echoed(
    db_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pty
    import select

    _create_user(db_path, "alice", "secret123")
    monkeypatch.setenv("RAG_DB_PATH", str(db_path))
    pid, master = pty.fork()
    if pid == 0:  # child: controlling terminal is the pty
        os.environ["RAG_DB_PATH"] = str(db_path)
        os.execv(
            sys.executable,
            [sys.executable, "-m", "ragmoss", "login", "alice", "--label", "pty"],
        )
        os._exit(127)
    output = b""
    sent = False
    try:
        while True:
            ready, _, _ = select.select([master], [], [], 10)
            if not ready:
                raise AssertionError(f"timed out waiting for login; got {output!r}")
            try:
                chunk = os.read(master, 1024)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
            if not sent and b"Password:" in output:
                os.write(master, b"secret123\n")
                sent = True
    finally:
        _, status = os.waitpid(pid, 0)
        os.close(master)
    assert sent, f"no Password: prompt seen; got {output!r}"
    assert b"secret123" not in output, f"password was echoed: {output!r}"
    lines = output.decode().strip().splitlines()
    assert lines[-1], output
    assert _verify(db_path, lines[-1])
    assert os.waitstatus_to_exitcode(status) == 0
