"""D-POS-02: migration c3a9e5d17f64 (restaurant_profile.receipt_paper_width).

Runs on the TEST_DATABASE_URL MySQL database when one is set (conftest wipes
it before each test because this module's name contains "migration"; the
fixture below wipes it again afterwards), otherwise on a scratch SQLite file.
Only this one revision is downgraded, so known issue #32 (full downgrade to
base on MySQL) does not apply.

**The risk this file exists for.** The new column carries a CHECK
constraint, so SQLite has to rebuild the table -- and SQLAlchemy cannot
reflect CHECK constraints, which means a plain batch rebuild would silently
drop ``ck_restaurant_profile_singleton``, the only thing stopping a second
restaurant row from existing. The migration passes an explicit ``copy_from``
table to prevent that; these tests assert the constraint is still there and
still enforced afterwards, because a lost guard produces no error anywhere
and would only be discovered by a duplicate profile row appearing in
production.
"""

from __future__ import annotations

import os
import uuid

import pytest
import sqlalchemy as sa
from flask_migrate import downgrade, upgrade

from app import create_app
from app.extensions import db
from config import TestingConfig
from tests.conftest import rejected_by_check_constraint, wipe_mysql_schema

HEAD = "c3a9e5d17f64"
PREVIOUS = "b7d1f4a9c382"
TABLE = "restaurant_profile"
COLUMN = "receipt_paper_width"
CHECK = "ck_restaurant_profile_receipt_paper_width"
SINGLETON = "ck_restaurant_profile_singleton"
LOCALE_CHECK = "ck_restaurant_profile_default_locale"

MYSQL_URL = os.environ.get("TEST_DATABASE_URL", "") if os.environ.get("TEST_DATABASE_URL", "").startswith("mysql") else ""


@pytest.fixture(autouse=True)
def _leave_shared_mysql_schema_empty():
    yield
    wipe_mysql_schema(MYSQL_URL)


def _app(tmp_path, name="receipt_paper.db"):
    """The MySQL test database when configured, else a scratch SQLite file.
    The URI must be patched on the config class *before* create_app(): the
    engine is bound inside it."""
    if MYSQL_URL:
        return create_app("testing")
    original = TestingConfig.SQLALCHEMY_DATABASE_URI
    TestingConfig.SQLALCHEMY_DATABASE_URI = f"sqlite:///{(tmp_path / name).as_posix()}"
    try:
        return create_app("testing")
    finally:
        TestingConfig.SQLALCHEMY_DATABASE_URI = original


def _release():
    """End the session's transaction and return its connection, so Alembic's
    own connection can take MySQL's metadata locks for its DDL."""
    db.session.commit()
    db.session.remove()


def _columns() -> set[str]:
    return {c["name"] for c in sa.inspect(db.engine).get_columns(TABLE)}


def _column(name: str) -> dict:
    return next(c for c in sa.inspect(db.engine).get_columns(TABLE) if c["name"] == name)


def _check_names() -> set[str]:
    """The table's CHECK constraints, by name.

    SQLAlchemy does not reflect CHECK constraints on SQLite, so the stored
    DDL is read directly there; MySQL exposes them through the inspector.
    """
    if db.engine.dialect.name == "sqlite":
        sql = db.session.execute(
            sa.text("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = :t"),
            {"t": TABLE}).scalar() or ""
        return {name for name in (SINGLETON, LOCALE_CHECK, CHECK) if name in sql}
    return {c["name"] for c in sa.inspect(db.engine).get_check_constraints(TABLE)}


def _widths() -> list[str]:
    return [row[0] for row in db.session.execute(
        sa.text(f"SELECT {COLUMN} FROM {TABLE} ORDER BY id")).all()]


def _refused(statement: str, **params):
    """The database refusing a write because a CHECK rejected it.

    Matched on the message, not just the exception class: a CHECK violation
    is ``IntegrityError`` on SQLite but ``OperationalError`` (errno 3819)
    through PyMySQL, and matching the text keeps an unrelated operational
    failure -- a dropped connection, say -- from passing as a refusal.
    """
    with rejected_by_check_constraint():
        db.session.execute(sa.text(statement), params)
        db.session.commit()
    db.session.rollback()


# ======================================================================================


def test_a_fresh_database_gets_the_column_with_the_eighty_millimetre_default(tmp_path):
    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)

        assert COLUMN in _columns()
        column = _column(COLUMN)
        assert column["nullable"] is False
        assert "80mm" in str(column["default"])
        # b1c4e7f9a2d5 seeds the one profile row; it must come out on the
        # width the receipt was already laid out for, not NULL and not 58 mm.
        assert _widths() == ["80mm"]


def test_an_existing_installation_is_grandfathered_rather_than_repaired(tmp_path):
    """The upgrade path that matters: a profile row that already exists, with
    the restaurant's real details in it, must keep them and gain the width
    the bill already printed on."""
    with _app(tmp_path).app_context():
        upgrade(revision=PREVIOUS)
        db.session.execute(sa.text(
            f"UPDATE {TABLE} SET name = :n, phone = :p, default_locale = 'ne' WHERE id = 1"),
            {"n": "Thakali Ghar", "p": "+977 61 000000"})
        _release()

        upgrade(revision=HEAD)

        row = db.session.execute(sa.text(
            f"SELECT name, phone, default_locale, {COLUMN} FROM {TABLE} WHERE id = 1")).one()
        assert row == ("Thakali Ghar", "+977 61 000000", "ne", "80mm")


def test_the_singleton_and_locale_guards_survive_the_rebuild(tmp_path):
    """The whole reason this migration passes ``copy_from``. SQLite rebuilds
    the table to add a CHECK, and a rebuilt definition that forgot these two
    would lose them with no error anywhere."""
    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)

        assert _check_names() == {SINGLETON, LOCALE_CHECK, CHECK}


def test_the_singleton_guard_is_still_enforced_after_the_rebuild(tmp_path):
    """Named constraints can survive a rebuild and still not be enforced if
    they were copied into the wrong place, so the guard is exercised, not
    just counted: a second restaurant row must be refused."""
    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)
        _release()

        _refused(f"INSERT INTO {TABLE} (id, name, default_locale, {COLUMN}) "
                 "VALUES (2, 'Second restaurant', 'en', '80mm')")

        assert db.session.execute(sa.text(f"SELECT COUNT(*) FROM {TABLE}")).scalar() == 1


def test_the_locale_guard_is_still_enforced_after_the_rebuild(tmp_path):
    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)
        _release()

        _refused(f"UPDATE {TABLE} SET default_locale = 'fr' WHERE id = 1")

        assert db.session.execute(sa.text(
            f"SELECT default_locale FROM {TABLE} WHERE id = 1")).scalar() == "en"


def test_the_database_refuses_a_roll_size_the_receipt_cannot_render(tmp_path):
    """The point of the CHECK: the stylesheet has two layouts, so a third
    value in this column would render a bill with no page box at all."""
    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)
        _release()

        # '58MM' and '58mm ' are the MySQL-specific cases: its default
        # collation is case- and accent-insensitive, so only a binary-cast
        # CHECK refuses them.
        for width in ("100mm", "58", "", "58MM", "58mm ", "80MM"):
            _refused(f"UPDATE {TABLE} SET {COLUMN} = :w WHERE id = 1", w=width)

        assert _widths() == ["80mm"]

        # And the two it must accept.
        for width in ("58mm", "80mm"):
            db.session.execute(sa.text(f"UPDATE {TABLE} SET {COLUMN} = :w WHERE id = 1"), {"w": width})
            db.session.commit()
            assert _widths() == [width]


def test_downgrade_removes_the_column_and_leaves_the_other_guards(tmp_path):
    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)
        _release()

        downgrade(revision=PREVIOUS)

        assert COLUMN not in _columns()
        assert _check_names() == {SINGLETON, LOCALE_CHECK}
        # The rest of the profile is untouched: a downgrade forgets the roll
        # size, not the restaurant.
        assert db.session.execute(sa.text(f"SELECT name FROM {TABLE} WHERE id = 1")).scalar() == "Quick Junction"


def test_downgrade_keeps_the_singleton_guard_enforced(tmp_path):
    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)
        _release()
        downgrade(revision=PREVIOUS)
        _release()

        _refused(f"INSERT INTO {TABLE} (id, name, default_locale) VALUES (2, 'Second', 'en')")

        assert db.session.execute(sa.text(f"SELECT COUNT(*) FROM {TABLE}")).scalar() == 1


def test_a_configured_narrow_roll_is_warned_about_rather_than_blocking_downgrade(tmp_path):
    """A till set to 58 mm loses that setting on downgrade and starts
    printing the 80 mm layout. That is a real operational surprise, so it is
    logged -- but it must not stop the downgrade, because the application
    works perfectly well without the column.

    The revision's ``downgrade()`` is driven directly rather than through
    ``flask_migrate.downgrade``, and the handler is attached to the module's
    own logger: Alembic's ``env.py`` runs ``fileConfig``, which clears the
    handlers on the loggers it configures, so neither ``caplog`` nor a
    handler attached beforehand survives a real migration run. The schema
    change is still the real one -- the same function, against the same
    database.
    """
    import logging

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    from migrations.versions import c3a9e5d17f64_add_receipt_paper_width as revision_module

    records: list[str] = []

    class _Collect(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())

    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)
        db.session.execute(sa.text(f"UPDATE {TABLE} SET {COLUMN} = '58mm' WHERE id = 1"))
        _release()

        handler = _Collect(level=logging.WARNING)
        revision_module.logger.addHandler(handler)
        revision_module.logger.setLevel(logging.WARNING)
        try:
            with db.engine.begin() as conn:
                with Operations.context(MigrationContext.configure(conn)):
                    revision_module.downgrade()
        finally:
            revision_module.logger.removeHandler(handler)

        assert COLUMN not in _columns(), "the downgrade must not be blocked by a configured roll"
        assert any("roll width" in message and "1 row(s)" in message and "80mm layout" in message
                   for message in records), records


def test_upgrade_downgrade_and_re_upgrade_leave_the_same_schema(tmp_path):
    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)
        _release()
        after_first = (_columns(), _check_names())

        downgrade(revision=PREVIOUS)
        _release()
        upgrade(revision=HEAD)
        _release()

        assert (_columns(), _check_names()) == after_first
        assert _widths() == ["80mm"]


def test_a_rerun_of_the_upgrade_finishes_without_manual_repair(tmp_path):
    """Every migration in this project completes only what is missing, so a
    rerun after a partial failure is safe."""
    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)
        _release()

        from alembic.migration import MigrationContext
        from alembic.operations import Operations

        from migrations.versions.c3a9e5d17f64_add_receipt_paper_width import upgrade as step

        # Run the revision's own step again against a schema that already has
        # the column: it must notice and return, not fail on a duplicate.
        with db.engine.begin() as conn:
            with Operations.context(MigrationContext.configure(conn)):
                step()

        assert COLUMN in _columns()
        assert _check_names() == {SINGLETON, LOCALE_CHECK, CHECK}


@pytest.mark.skipif(not MYSQL_URL, reason="MySQL 8 is the production target; set TEST_DATABASE_URL to verify it")
def test_on_mysql_the_column_is_added_in_place(tmp_path):
    """MySQL supports ADD COLUMN and ADD CHECK directly, so the batch runs
    without a table rebuild. Asserted through behaviour rather than DDL
    inspection: the row survives with its data, which a silent rebuild
    failure would not manage."""
    with _app(tmp_path).app_context():
        upgrade(revision=PREVIOUS)
        marker = f"Thakali {uuid.uuid4().hex[:8]}"
        db.session.execute(sa.text(f"UPDATE {TABLE} SET name = :n WHERE id = 1"), {"n": marker})
        _release()

        upgrade(revision=HEAD)

        row = db.session.execute(sa.text(f"SELECT name, {COLUMN} FROM {TABLE} WHERE id = 1")).one()
        assert row == (marker, "80mm")
        assert CHECK in _check_names()
