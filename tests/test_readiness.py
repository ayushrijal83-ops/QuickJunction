"""Readiness probe and version (PRODUCTION_READINESS D7 and R1).

The readiness payload names the migration head, says whether a Redis is
configured and reports why a check failed. Each is a small piece of
reconnaissance and together they describe the deployment, which is why D7
requires the endpoint not be public — so most of what follows is about
disclosure rather than about the checks.
"""

from __future__ import annotations

import pytest
from flask import g

from app import __version__
from app.routes.readiness import TOKEN_HEADER
from tests.authz_baseline_world import build_world, sign_in

TOKEN = "readiness-token-for-tests"
HTML = {"Accept": "text/html"}


@pytest.fixture
def w(db):
    return build_world()


@pytest.fixture
def token(app):
    app.config["READINESS_TOKEN"] = TOKEN
    yield TOKEN
    app.config["READINESS_TOKEN"] = None


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


# --- disclosure ------------------------------------------------------------------------


def test_with_no_token_configured_the_endpoint_is_absent(w, client):
    """Fail closed: an installation that never set a token has not
    accidentally published its schema version."""
    response = client.get("/readyz")
    assert response.status_code == 404
    assert __version__ not in response.get_data(as_text=True)


def test_a_wrong_token_is_a_404_not_a_401(w, client, token):
    """A 401 would confirm the endpoint exists on this installation."""
    assert client.get("/readyz", headers={TOKEN_HEADER: "wrong"}).status_code == 404


def test_a_missing_header_is_a_404(w, client, token):
    assert client.get("/readyz").status_code == 404


def test_an_empty_token_header_is_a_404(w, client, token):
    assert client.get("/readyz", headers={TOKEN_HEADER: ""}).status_code == 404


def test_nothing_is_disclosed_without_the_token(w, client, token):
    body = client.get("/readyz").get_data(as_text=True)
    for leak in (__version__, "migrations", "alembic", "redis", "database"):
        assert leak not in body, leak


@pytest.mark.parametrize("actor", ["customer", "staff", "admin"])
def test_even_an_admin_session_is_not_enough(w, client, token, actor):
    """The gate is the token, not a role: an orchestrator has no session,
    and a person with one still has no business reading the schema head
    from an endpoint meant for a probe."""
    _as(client, w.accounts[actor])
    assert client.get("/readyz").status_code == 404


def test_the_token_is_not_accepted_in_the_query_string(w, client, token):
    """A URL is the part of a request most likely to reach an access log."""
    assert client.get(f"/readyz?token={TOKEN}").status_code == 404
    assert client.get(f"/readyz?{TOKEN_HEADER}={TOKEN}").status_code == 404


# --- the checks ------------------------------------------------------------------------


def test_with_the_token_it_reports_each_check(w, client, token):
    response = client.get("/readyz", headers={TOKEN_HEADER: TOKEN})
    assert response.status_code in (200, 503)
    payload = response.get_json()
    assert set(payload["checks"]) == {"database", "migrations", "redis"}
    for name, check in payload["checks"].items():
        assert isinstance(check["ok"], bool), name
        assert check["detail"], name


def test_the_database_check_passes_against_a_working_database(w, client, token):
    payload = client.get("/readyz", headers={TOKEN_HEADER: TOKEN}).get_json()
    assert payload["checks"]["database"]["ok"] is True


def test_an_unconfigured_redis_is_not_a_failure(w, client, token):
    """The limiter degrades to per-worker without one, which is a warning
    rather than an outage -- so an installation with no Redis is not
    unready."""
    payload = client.get("/readyz", headers={TOKEN_HEADER: TOKEN}).get_json()
    redis = payload["checks"]["redis"]
    assert redis["ok"] is True
    assert "not configured" in redis["detail"]


def test_a_configured_but_unreachable_redis_is_a_failure(w, client, token, app):
    app.config["REDIS_URL"] = "redis://127.0.0.1:6399/0"      # nothing listens there
    try:
        response = client.get("/readyz", headers={TOKEN_HEADER: TOKEN})
        payload = response.get_json()
        assert payload["checks"]["redis"]["ok"] is False
        assert "unreachable" in payload["checks"]["redis"]["detail"]
        assert response.status_code == 503
        assert payload["status"] == "not ready"
    finally:
        app.config["REDIS_URL"] = None


def test_a_schema_behind_the_code_is_reported_as_not_ready(w, client, token):
    """The failure this check exists for: a process running against an old
    schema starts happily, serves most pages, and then fails on whichever
    feature needs the missing column.

    The test app builds its schema with ``create_all`` rather than
    migrations, so it has no ``alembic_version`` row -- which is itself the
    "cannot confirm the schema" case, and must read as not ready rather
    than as fine."""
    response = client.get("/readyz", headers={TOKEN_HEADER: TOKEN})
    payload = response.get_json()
    assert payload["checks"]["migrations"]["ok"] is False
    assert response.status_code == 503


def test_a_failing_check_answers_503_so_an_orchestrator_need_not_parse_it(w, client, token):
    response = client.get("/readyz", headers={TOKEN_HEADER: TOKEN})
    if response.get_json()["status"] == "not ready":
        assert response.status_code == 503
    else:
        assert response.status_code == 200


def test_a_check_failure_does_not_echo_connection_details(w, client, token, app):
    """A driver error can carry a host, a user name or a path."""
    app.config["REDIS_URL"] = "redis://someuser:somepassword@127.0.0.1:6399/0"
    try:
        body = client.get("/readyz", headers={TOKEN_HEADER: TOKEN}).get_data(as_text=True)
        assert "somepassword" not in body
        assert "someuser" not in body
    finally:
        app.config["REDIS_URL"] = None


def test_the_probe_writes_nothing(w, client, token):
    from app.models.audit_log import AuditLog
    from app.extensions import db as _db

    before = _db.session.query(AuditLog).count()
    for _ in range(3):
        client.get("/readyz", headers={TOKEN_HEADER: TOKEN})
    assert _db.session.query(AuditLog).count() == before


# --- liveness stays as it was ----------------------------------------------------------


def test_health_is_unchanged_and_still_reveals_nothing(w, client):
    """`/health` answers one question for a public probe. Adding a version
    or a schema head to it would have been the easy mistake."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_health_does_not_disclose_the_version(w, client):
    assert __version__ not in client.get("/health").get_data(as_text=True)


# --- the version (R1) ------------------------------------------------------------------


def test_the_version_exists_in_code(w):
    assert __version__
    assert isinstance(__version__, str)


def test_the_version_is_shown_to_an_admin(w, client):
    """R1: "version in code and admin view"."""
    _as(client, w.accounts["admin"])
    page = client.get("/admin/organization", headers=HTML).get_data(as_text=True)
    assert __version__ in page
    assert "Software version" in page


def test_the_version_is_not_on_any_public_page(w, client):
    """A version number tells an attacker which advisories apply."""
    for path in ("/", "/menu", "/login", "/health"):
        assert __version__ not in client.get(path, headers=HTML).get_data(as_text=True), path


def test_the_version_is_not_shown_to_staff_or_customers(w, client):
    for actor, path in (("staff", "/staff/orders"), ("customer", "/orders")):
        _as(client, w.accounts[actor])
        assert __version__ not in client.get(path, headers=HTML).get_data(as_text=True), actor


def test_the_readiness_payload_carries_the_same_version(w, client, token):
    """So a deployment cannot report a version that disagrees with the code
    it is running."""
    payload = client.get("/readyz", headers={TOKEN_HEADER: TOKEN}).get_json()
    assert payload["version"] == __version__
