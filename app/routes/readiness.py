"""Readiness check (PRODUCTION_READINESS D7).

`/health` answers "is this process serving requests" and deliberately
reveals nothing. That is the right answer for a public liveness probe and
the wrong one for an operator or an orchestrator, which needs to know
whether this instance can actually *do its job*: reach its database, run
against the schema the code expects, and reach Redis if one is configured.

Why it is not public, and how
-----------------------------
D7 says "not public", and it means it: this endpoint names the migration
head, says whether a Redis is configured and reports why a check failed.
Each of those is a small piece of reconnaissance, and together they
describe the deployment.

It is therefore gated on a **shared token** from configuration, compared in
constant time, supplied in a header. A token rather than a session because
the caller is a load balancer or a deploy script, not a person; a header
rather than a query string because a URL is the part most likely to reach
an access log.

**Unset means absent, not open.** With no ``READINESS_TOKEN`` configured
the route answers 404 exactly as it would for an unknown path — so an
installation that never configures one has not accidentally exposed its
schema version, and a misconfiguration fails closed rather than silently
publishing.

What "ready" means
------------------
* **database** — a trivial query actually executes.
* **migrations** — the database's ``alembic_version`` matches the head the
  code was written against. A process running against an older schema is
  the failure this check exists for: it starts happily, serves most pages,
  and then fails on whichever feature needs the missing column.
* **redis** — only when one is configured. The rate limiter degrades to
  per-worker without it (`docs/SECURITY.md` §22.6), which is a warning
  rather than a failure, so an unconfigured Redis does not make an
  installation unready; a *configured but unreachable* one does.

A failing check returns **503**, so an orchestrator can act on it without
parsing the body.
"""

from __future__ import annotations

import hmac

import sqlalchemy as sa
from flask import Blueprint, abort, current_app, jsonify, request

from app import __version__
from app.extensions import db

readiness_bp = Blueprint("readiness", __name__)

#: The header the token travels in.
TOKEN_HEADER = "X-Readiness-Token"


def _authorized() -> bool:
    """Constant-time comparison against the configured token.

    Returns False when no token is configured, which the caller turns into
    a 404 -- the endpoint is absent rather than open.
    """
    expected = current_app.config.get("READINESS_TOKEN")
    if not expected:
        return False
    supplied = request.headers.get(TOKEN_HEADER, "")
    return hmac.compare_digest(str(expected), supplied)


def _database() -> tuple[bool, str]:
    try:
        db.session.execute(sa.text("SELECT 1")).scalar()
        return True, "reachable"
    except Exception:
        # The reason is deliberately not echoed: a driver error can carry a
        # host, a user name or a path.
        current_app.logger.warning("readiness: database check failed", exc_info=True)
        return False, "unreachable"


def _migrations() -> tuple[bool, str, str | None]:
    """Whether the database is at the head this code expects."""
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        expected = ScriptDirectory.from_config(
            Config(str(current_app.root_path) + "/../alembic.ini")).get_current_head()
    except Exception:
        expected = None

    try:
        with db.engine.connect() as conn:
            if not sa.inspect(conn).has_table("alembic_version"):
                return False, "no alembic_version table", None
            actual = conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar()
    except Exception:
        current_app.logger.warning("readiness: migration check failed", exc_info=True)
        return False, "could not be read", None

    if expected is None:
        # The code's own head could not be determined, so this cannot be
        # judged either way. Reported rather than guessed.
        return True, "database at " + str(actual) + "; code head unknown", actual
    if actual != expected:
        return False, f"database at {actual}, code expects {expected}", actual
    return True, "at head", actual


def _redis() -> tuple[bool, str]:
    """Only a failure when a Redis is configured and cannot be reached."""
    url = current_app.config.get("RATELIMIT_STORAGE_URI") or current_app.config.get("REDIS_URL")
    if not url or str(url).startswith("memory:"):
        return True, "not configured (rate limiting is per-worker)"
    try:
        import redis

        redis.Redis.from_url(str(url), socket_connect_timeout=2).ping()
        return True, "reachable"
    except Exception:
        current_app.logger.warning("readiness: redis check failed", exc_info=True)
        return False, "configured but unreachable"


@readiness_bp.get("/readyz")
def readyz():
    """Whether this instance can do its job. Not public (D7)."""
    if not _authorized():
        # 404, not 401: an unauthenticated caller learns nothing about
        # whether this endpoint exists on this installation.
        abort(404)

    database_ok, database_detail = _database()
    migrations_ok, migrations_detail, revision = _migrations()
    redis_ok, redis_detail = _redis()
    ready = database_ok and migrations_ok and redis_ok

    return jsonify(
        status="ready" if ready else "not ready",
        version=__version__,
        revision=revision,
        checks={
            "database": {"ok": database_ok, "detail": database_detail},
            "migrations": {"ok": migrations_ok, "detail": migrations_detail},
            "redis": {"ok": redis_ok, "detail": redis_detail},
        },
    ), (200 if ready else 503)
