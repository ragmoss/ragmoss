import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "upload.sh"


def _script_text() -> str:
    return SCRIPT.read_text()


def test_upload_script_header_and_usage():
    text = _script_text()
    assert text.splitlines()[0] == "#!/usr/bin/env bash"
    assert "# scripts/upload.sh <file> <space> [title]" in text
    assert (
        "-H @${RAGMOSS_AUTH_HEADER_FILE:-$HOME/.config/ragmoss/auth_header}" in text
    )
    assert '-F "file=@$1"' in text
    assert '-F "space=$2"' in text
    assert '-F "title=${3:-}"' in text
    assert "${RAGMOSS_UPLOAD_URL:-http://127.0.0.1:8765/upload}" in text
    assert "Authorization: Bearer" not in text
    assert "Bearer" not in text
    assert os.access(SCRIPT, os.X_OK)


def test_docs_use_upload_script_not_curl():
    for doc in ("docs/tools.md", "AGENT_SETUP.md"):
        text = (ROOT / doc).read_text()
        assert "scripts/upload.sh paper.pdf ai_articles" in text
        assert "curl" not in text
