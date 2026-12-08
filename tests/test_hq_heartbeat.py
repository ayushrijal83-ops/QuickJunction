"""HQ v1 heartbeat: payload content, transport, and the config guards."""

from __future__ import annotations

import json

import pytest

import sqlalchemy as sa

import config
from app.services import hq_heartbeat


@pytest.fixture
def branch(db, installation_identity):
    # create_all() builds no alembic_version; a migrated database always has one.
    db.session.execute(sa.text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
    db.session.execute(sa.text("INSERT INTO alembic_version VALUES ('c3a9e5d17f64')"))
    db.session.commit()
    return installation_identity[1]


def test_payload_is_identity_and_version_only(app, branch):
    payload = hq_heartbeat.build_payload(app)
    assert set(payload) == {"installation_public_id", "branch_public_id", "branch_name",
                            "organization_name", "app_version", "db_revision"}
    assert payload["db_revision"] == "c3a9e5d17f64"
    assert payload["branch_public_id"] == branch.public_id


def test_send_posts_bearer_token_to_heartbeat_url(app, branch, monkeypatch):
    seen = {}

    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_urlopen(request, timeout):
        seen.update(url=request.full_url, auth=request.get_header("Authorization"),
                    body=json.loads(request.data), timeout=timeout)
        return Response()

    monkeypatch.setattr(hq_heartbeat.urllib.request, "urlopen", fake_urlopen)
    app.config.update(HQ_URL="https://hq.example.com/", HQ_TOKEN="tok-123")
    assert hq_heartbeat.send_heartbeat(app) == 200
    assert seen["url"] == "https://hq.example.com/api/v1/heartbeat"
    assert seen["auth"] == "Bearer tok-123"
    assert seen["body"]["branch_name"] == branch.name


def test_no_thread_without_hq_settings(app):
    app.config.update(HQ_URL=None, HQ_TOKEN=None)
    assert hq_heartbeat.start_heartbeat(app) is None


@pytest.mark.parametrize("url, ok", [
    ("https://hq.example.com", True),
    ("http://localhost:8000", True),
    ("http://127.0.0.1:8000", True),
    ("http://hq.example.com", False),
    ("ftp://hq.example.com", False),
    ("https://", False),
])
def test_hq_url_must_not_send_token_in_clear(url, ok):
    assert config.hq_url_is_safe(url) is ok


def test_production_needs_redis_unless_single_process(monkeypatch):
    class Prod(config.ProductionConfig):
        SECRET_KEY = "x" * 64
        SQLALCHEMY_DATABASE_URI = "mysql+pymysql://qj_user:pw@127.0.0.1/quick_junction"
        REDIS_URL = None
    monkeypatch.delenv("TAVORA_SINGLE_PROCESS", raising=False)
    with pytest.raises(config.ConfigError, match="REDIS_URL"):
        Prod.validate()
    monkeypatch.setenv("TAVORA_SINGLE_PROCESS", "1")
    Prod.validate()
