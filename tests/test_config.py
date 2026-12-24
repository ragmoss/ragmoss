import pytest
from pydantic import ValidationError

from ragmoss.config import Settings, build_settings


def test_cli_overrides_beat_defaults():
    settings = build_settings({"port": 9000, "host": "0.0.0.0"})
    assert settings.port == 9000
    assert settings.host == "0.0.0.0"


def test_overlap_must_be_smaller_than_chunk_size():
    with pytest.raises(ValidationError):
        Settings(chunk_chars=100, overlap_chars=100)


def test_require_serving_fails_fast_without_urls():
    with pytest.raises(ValueError, match="Missing required settings"):
        Settings(_env_file=None).require_serving()
