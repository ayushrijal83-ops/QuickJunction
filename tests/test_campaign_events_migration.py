"""Migration 7d3e1f5a9c20: the completion campaign's audit event types.

Runs on a scratch SQLite file, or on the MySQL test database when
TEST_DATABASE_URL points at one (CI's MySQL job)."""

from __future__ import annotations

import importlib

import pytest
import sqlalchemy as sa
from flask_migrate import downgrade, upgrade

from app.extensions import db
from app.models.audit_log import AuditEvent
from tests.conftest import rejected_by_check_constraint, wipe_mysql_schema
from tests.test_installation_migration import MYSQL_URL, _app

MIG = importlib.import_module("migrations.versions.7d3e1f5a9c20_add_completion_campaign_audit_events")
S1 = "6c2d9e4f7a13"
HEAD = "7d3e1f5a9c20"


@pytest.fixture(autouse=True)
def _leave_shared_mysql_schema_empty():
    yield
    wipe_mysql_schema(MYSQL_URL)


@pytest.fixture
def scratch(tmp_path):
    application = _app(tmp_path, "campaign_events.db")
    with application.app_context():
        try:
            yield
        finally:
            db.session.remove()
            db.engine.dispose()


def _scalar(sql, **params):
    with db.engine.connect() as conn:
        return conn.execute(sa.text(sql), params).scalar()


def _exec(sql, **params):
    with db.engine.begin() as conn:
        conn.execute(sa.text(sql), params)


def _insert_event(event):
    _exec("INSERT INTO audit_logs (event_type, success, created_at) VALUES (:e, 1, CURRENT_TIMESTAMP)", e=event)


def test_the_lists_chain_and_match_the_model():
    assert set(MIG.EVENTS_AFTER) == {e.value for e in AuditEvent}
    assert tuple(MIG.EVENTS_BEFORE) + MIG.EVENTS_NEW == MIG.EVENTS_AFTER
    assert not set(MIG.EVENTS_BEFORE) & set(MIG.EVENTS_NEW)
    assert all(len(e) <= 32 for e in MIG.EVENTS_AFTER)          # the column is VARCHAR(32)


def test_upgrade_accepts_every_new_event_and_keeps_existing_rows(scratch):
    upgrade(revision=S1)
    _insert_event("login_success")
    with rejected_by_check_constraint():
        _insert_event("workforce_role_changed")                  # not allowed before
    upgrade(revision=HEAD)
    assert _scalar("SELECT version_num FROM alembic_version") == HEAD
    assert _scalar("SELECT COUNT(*) FROM audit_logs WHERE event_type = 'login_success'") == 1
    for event in MIG.EVENTS_NEW:
        _insert_event(event)
    assert _scalar("SELECT COUNT(*) FROM audit_logs") == 1 + len(MIG.EVENTS_NEW)
    with rejected_by_check_constraint():
        _insert_event("not_an_event")                            # the list is still closed


def test_a_rerun_at_head_changes_nothing(scratch):
    upgrade(revision=HEAD)
    upgrade(revision=HEAD)
    assert _scalar("SELECT version_num FROM alembic_version") == HEAD


def test_downgrade_refuses_while_a_new_event_row_exists_and_works_without_one(scratch):
    upgrade(revision=HEAD)
    _insert_event("branding_changed")

    # The guard itself, called the way tests/test_owner_slot_migration.py
    # calls S1's: Flask-Migrate turns any failure into SystemExit, which
    # would hide which refusal happened.
    with db.engine.connect() as conn, pytest.raises(MIG.CampaignEventsRefused) as exc:
        MIG._downgrade_preflight(conn)
    assert "nothing was dropped" in str(exc.value)

    # ...and through the real command: it stops, and deletes nothing.
    with pytest.raises(SystemExit):
        downgrade(revision=S1)
    assert _scalar("SELECT version_num FROM alembic_version") == HEAD
    assert _scalar("SELECT COUNT(*) FROM audit_logs") == 1

    _exec("DELETE FROM audit_logs")
    downgrade(revision=S1)
    assert _scalar("SELECT version_num FROM alembic_version") == S1
    with rejected_by_check_constraint():
        _insert_event("branding_changed")          # the narrower list is back in force


@pytest.mark.skipif(bool(MYSQL_URL), reason="SQLite foreign-key handling")
def test_sqlite_foreign_key_enforcement_is_on_after_the_rebuild(scratch):
    upgrade(revision=HEAD)
    with db.engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_unrecognised_check_text_is_refused_not_overwritten():
    assert MIG._state("event_type IN ('a', 'b')", MIG.EVENTS_BEFORE, MIG.EVENTS_AFTER) == "other"
    assert MIG._state(MIG._check_sql(MIG.EVENTS_AFTER), MIG.EVENTS_BEFORE, MIG.EVENTS_AFTER) == "new"
    assert MIG._state(MIG._check_sql(MIG.EVENTS_BEFORE), MIG.EVENTS_BEFORE, MIG.EVENTS_AFTER) == "old"
