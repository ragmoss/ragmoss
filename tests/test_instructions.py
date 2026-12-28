from ragmoss.server import INSTRUCTIONS


def test_instructions_do_not_direct_agents_to_local_upload_script() -> None:
    assert "scripts/upload.sh" not in INSTRUCTIONS
    assert "~/.config/ragmoss/token" not in INSTRUCTIONS
    assert "curl" not in INSTRUCTIONS.lower()
    assert "Authorization: Bearer" not in INSTRUCTIONS


def test_instructions_describe_upload_as_user_side_http_endpoint() -> None:
    assert "POST /upload" in INSTRUCTIONS
    assert "no MCP file-upload tool" in INSTRUCTIONS
    assert "ask the user to upload" in INSTRUCTIONS
    assert "from their own machine" in INSTRUCTIONS
