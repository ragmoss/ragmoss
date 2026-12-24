import time
from pathlib import Path

import jwt as pyjwt
import pytest

from ragmoss.config import Settings
from ragmoss.errors import QdrantError
from ragmoss.qdrant_store import _auth_mode, _is_auth_error, _JwtProvider


def _settings(**kwargs) -> Settings:
    base = {
        "qdrant_url": "http://q:6333",
        "embedding_url": "http://e:8001",
        "embedding_dim": 8,
        "db_path": Path("/tmp/ragmoss-test.db"),
        "collection": "rag",
    }
    base.update(kwargs)
    return Settings(_env_file=None, **base)


def test_auth_mode_falls_back_to_api_key():
    assert _auth_mode(_settings(qdrant_api_key="k")) == "api_key"
    assert _auth_mode(_settings()) == "none"


def test_jwt_provider_signs_collection_scoped_token():
    settings = _settings(
        qdrant_auth_mode="jwt", qdrant_jwt_secret="test-secret", qdrant_jwt_ttl_seconds=3600
    )
    token = _JwtProvider(settings)()
    payload = pyjwt.decode(token, "test-secret", algorithms=["HS256"])
    assert payload["access"] == [{"collection": "rag", "access": "rw"}]
    assert payload["exp"] > time.time()


def test_jwt_provider_includes_value_exists_marker():
    settings = _settings(
        qdrant_auth_mode="jwt", qdrant_jwt_secret="a-long-enough-test-secret-key-123456",
        qdrant_jwt_marker_collection="auth_tokens",
    )
    payload = pyjwt.decode(
        _JwtProvider(settings)(), "a-long-enough-test-secret-key-123456", algorithms=["HS256"]
    )
    assert payload["value_exists"]["collection"] == "auth_tokens"
    assert payload["value_exists"]["matches"] == [{"key": "service", "value": "ragmoss"}]


def test_visibility_filter_modes():
    from qdrant_client import models as qm

    from ragmoss.qdrant_store import visibility_filter

    mine = visibility_filter("u1", visibility="mine")
    assert len(mine.must) == 1
    assert mine.must[0].must[0].key == "owners"
    shared = visibility_filter("u1", visibility="shared")
    assert shared.must[0].must[0].key == "shared_with"
    all_f = visibility_filter("u1", visibility="all")
    assert len(all_f.must) == 1
    assert {c.key for c in all_f.must[0].should} == {"owners", "shared_with"}
    assert isinstance(all_f.must[0].should[0], qm.FieldCondition)


def test_auth_error_detection():
    class Exc(Exception):
        status_code = 403

    assert _is_auth_error(Exc("forbidden"))
    assert not _is_auth_error(Exception("boom"))


def test_build_client_requires_jwt_secret():
    with pytest.raises(QdrantError, match="QDRANT_JWT_SECRET"):
        from ragmoss.qdrant_store import QdrantStore

        QdrantStore(_settings(qdrant_auth_mode="jwt"))
