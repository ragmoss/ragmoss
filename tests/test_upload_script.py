import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "upload.sh"
TOKEN = "rag_test-token_123"


class _StubHandler(BaseHTTPRequestHandler):
    requests: list[dict[str, object]] = []

    def do_POST(self) -> None:  # noqa: N802 - http.server naming
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        type(self).requests.append(
            {
                "path": self.path,
                "authorization": self.headers.get("Authorization"),
                "body": body,
            }
        )
        payload = b'{"doc_id": "doc1", "deduplicated": false, "chunks": 1}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args: object) -> None:  # noqa: D102 - keep test output clean
        pass


@pytest.fixture()
def stub_url() -> str:
    _StubHandler.requests = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def _run(script_args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), *script_args],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


def _env(stub_url: str, token_file: Path | None, home: Path | None = None) -> dict[str, str]:
    env = {**os.environ, "RAGMOSS_URL": stub_url}
    env.pop("RAGMOSS_TOKEN_FILE", None)
    if token_file is not None:
        env["RAGMOSS_TOKEN_FILE"] = str(token_file)
    if home is not None:
        env["HOME"] = str(home)
    return env


def _write_token(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def _upload_file(tmp_path: Path) -> Path:
    upload = tmp_path / "notes.md"
    upload.write_bytes(b"# Heading\n\nUpload via script works.")
    return upload


def test_upload_sends_token_from_file_and_no_title(
    stub_url: str, tmp_path: Path
) -> None:
    upload = _upload_file(tmp_path)
    token_file = _write_token(tmp_path / "token", TOKEN + "\n")
    result = _run([str(upload), "notes"], _env(stub_url, token_file))
    assert result.returncode == 0, result.stderr
    assert "doc1" in result.stdout
    assert TOKEN not in result.stdout and TOKEN not in result.stderr
    assert len(_StubHandler.requests) == 1
    request = _StubHandler.requests[0]
    assert request["path"] == "/upload"
    assert request["authorization"] == f"Bearer {TOKEN}"
    body = request["body"]
    assert isinstance(body, bytes)
    assert b'filename="notes.md"' in body
    assert b"Upload via script works." in body
    assert b'name="space"' in body
    assert b'name="title"' not in body


def test_upload_includes_title_when_given(stub_url: str, tmp_path: Path) -> None:
    upload = _upload_file(tmp_path)
    token_file = _write_token(tmp_path / "token", TOKEN + "\n")
    result = _run([str(upload), "notes", "My Title"], _env(stub_url, token_file))
    assert result.returncode == 0, result.stderr
    assert b"My Title" in _StubHandler.requests[0]["body"]


def test_upload_uses_default_home_token_path(stub_url: str, tmp_path: Path) -> None:
    home = tmp_path / "home"
    _write_token(home / ".config" / "ragmoss" / "token", TOKEN + "\n")
    upload = _upload_file(tmp_path)
    result = _run([str(upload), "notes"], _env(stub_url, None, home=home))
    assert result.returncode == 0, result.stderr
    assert _StubHandler.requests[0]["authorization"] == f"Bearer {TOKEN}"


@pytest.mark.parametrize(
    "content",
    ["", "   \n", TOKEN + "\n" + TOKEN + "\n", "__REPLACE_WITH_TOKEN__\n"],
    ids=["empty", "whitespace-only", "multi-line", "placeholder"],
)
def test_upload_rejects_bad_token_files(
    stub_url: str, tmp_path: Path, content: str
) -> None:
    upload = _upload_file(tmp_path)
    token_file = _write_token(tmp_path / "token", content)
    result = _run([str(upload), "notes"], _env(stub_url, token_file))
    assert result.returncode != 0
    assert _StubHandler.requests == []
    assert TOKEN not in result.stdout and TOKEN not in result.stderr


def test_upload_missing_token_file_exits_without_request(
    stub_url: str, tmp_path: Path
) -> None:
    upload = _upload_file(tmp_path)
    result = _run(
        [str(upload), "notes"], _env(stub_url, tmp_path / "does-not-exist")
    )
    assert result.returncode != 0
    assert "does-not-exist" in result.stderr
    assert _StubHandler.requests == []


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read chmod-000 files")
def test_upload_unreadable_token_file_exits_without_request(
    stub_url: str, tmp_path: Path
) -> None:
    upload = _upload_file(tmp_path)
    token_file = _write_token(tmp_path / "token", TOKEN + "\n")
    token_file.chmod(0o000)
    try:
        result = _run([str(upload), "notes"], _env(stub_url, token_file))
    finally:
        token_file.chmod(0o600)
    assert result.returncode != 0
    assert _StubHandler.requests == []


@pytest.mark.parametrize("args", [[], ["only-one"], ["a", "b", "c", "d"]])
def test_upload_usage_errors_exit_without_request(
    stub_url: str, tmp_path: Path, args: list[str]
) -> None:
    token_file = _write_token(tmp_path / "token", TOKEN + "\n")
    result = _run(args, _env(stub_url, token_file))
    assert result.returncode != 0
    assert _StubHandler.requests == []


def test_upload_missing_file_exits_without_request(
    stub_url: str, tmp_path: Path
) -> None:
    token_file = _write_token(tmp_path / "token", TOKEN + "\n")
    result = _run([str(tmp_path / "nope.md"), "notes"], _env(stub_url, token_file))
    assert result.returncode != 0
    assert _StubHandler.requests == []


def test_upload_script_uses_curl_config_not_header_argv() -> None:
    text = SCRIPT.read_text()
    assert "curl --config -" in text
    assert "-H" not in text
    assert os.access(SCRIPT, os.X_OK)
