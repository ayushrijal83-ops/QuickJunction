"""Migration a9c4e2f7b1d3 (QR table ordering).

Runs on TEST_DATABASE_URL MySQL when set (conftest wipes it for modules named
"*migration*"), else on a scratch SQLite file. The risk this file exists for:
on SQLite the migration rebuilds ``orders`` and ``restaurant_tables``, and a
rebuild that loses a CHECK constraint fails silently. Every named CHECK on
both tables is compared before and after, in both directions.
"""

from __future__ import annotations

import os

import pytest
import sqlalchemy as sa
from flask_migrate import downgrade, upgrade

from app import create_app
from app.extensions import db
from config import TestingConfig
from tests.conftest import wipe_mysql_schema

HEAD = "a9c4e2f7b1d3"
PREVIOUS = "d5f1a8c3e297"
MYSQL_URL = os.environ.get("TEST_DATABASE_URL", "") if os.environ.get("TEST_DATABASE_URL", "").startswith("mysql") else ""


@pytest.fixture(autouse=True)
def _leave_shared_mysql_schema_empty():
    yield
    wipe_mysql_schema(MYSQL_URL)


def _app(tmp_path):
    if MYSQL_URL:
        return create_app("testing")
    original = TestingConfig.SQLALCHEMY_DATABASE_URI
    TestingConfig.SQLALCHEMY_DATABASE_URI = f"sqlite:///{(tmp_path / 'qr.db').as_posix()}"
    try:
        return create_app("testing")
    finally:
        TestingConfig.SQLALCHEMY_DATABASE_URI = original


def _release():
    db.session.commit()
    db.session.remove()


def _checks(table: str) -> set[str]:
    if db.engine.dialect.name == "sqlite":
        sql = db.session.execute(sa.text("SELECT sql FROM sqlite_master WHERE type='table' AND name=:t"),
                                 {"t": table}).scalar() or ""
        import re
        return set(re.findall(r"CONSTRAINT (ck_\w+) CHECK", sql))
    return {c["name"] for c in sa.inspect(db.engine).get_check_constraints(table)}


def _columns(table: str) -> dict:
    return {c["name"]: c for c in sa.inspect(db.engine).get_columns(table)}


def _seed_previous():
    """An existing installation at the previous head: a user, a table, an order."""
    db.session.execute(sa.text(
        "INSERT INTO users (username, email, password_hash, role, is_active, session_version, staff_approved,"
        " created_at, updated_at) VALUES ('ann', 'ann@example.com', 'x', 'customer', 1, 0, 0,"
        " CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
    db.session.execute(sa.text("INSERT INTO restaurant_tables (name, capacity, status) VALUES ('T1', 4, 'available')"))
    db.session.execute(sa.text("INSERT INTO restaurant_tables (name, capacity, status) VALUES ('T2', 2, 'available')"))
    db.session.execute(sa.text(
        "INSERT INTO orders (user_id, status, subtotal, total, source, discount_amount, tax_rate, tax_amount,"
        " amount_settled) VALUES (1, 'pending', 100, 100, 'online', 0, 0, 0, 0)"))
    # Rows hanging off orders: a rebuild that drops orders with foreign keys
    # enforced would cascade-delete these (order_items is ON DELETE CASCADE).
    db.session.execute(sa.text("INSERT INTO categories (name, is_active) VALUES ('Mains', 1)"))
    db.session.execute(sa.text(
        "INSERT INTO menu_items (category_id, name, price, is_available, cuisine, spice_level, dietary_type)"
        " VALUES (1, 'Dal', 100, 1, 'indian', 'mild', 'vegetarian')"))
    db.session.execute(sa.text(
        "INSERT INTO order_items (order_id, menu_item_id, item_name_snapshot, unit_price_snapshot, quantity,"
        " line_total) VALUES (1, 1, 'Dal', 100, 1, 100)"))
    _release()


def test_upgrade_keeps_every_check_and_row_and_gives_each_table_a_token(tmp_path):
    with _app(tmp_path).app_context():
        upgrade(revision=PREVIOUS)
        _seed_previous()
        before = {t: _checks(t) for t in ("orders", "restaurant_tables", "restaurant_profile")}
        assert len(before["orders"]) >= 8
        _release()

        upgrade(revision=HEAD)
        after = {t: _checks(t) for t in ("orders", "restaurant_tables", "restaurant_profile")}
        assert after["orders"] == before["orders"] | {"ck_orders_owner"}
        assert after["restaurant_tables"] == before["restaurant_tables"]
        assert after["restaurant_profile"] == before["restaurant_profile"] and "ck_restaurant_profile_singleton" in after["restaurant_profile"]
        assert _columns("orders")["user_id"]["nullable"] is True
        tokens = [r[0] for r in db.session.execute(sa.text("SELECT qr_token FROM restaurant_tables")).all()]
        assert len(tokens) == 2 and all(t and len(t) >= 32 for t in tokens) and len(set(tokens)) == 2
        assert db.session.execute(sa.text("SELECT COUNT(*) FROM orders")).scalar() == 1
        assert db.session.execute(sa.text("SELECT COUNT(*) FROM order_items")).scalar() == 1
        assert db.session.execute(sa.text(
            "SELECT qr_ordering_enabled FROM restaurant_profile")).scalar() in (0, False, None)
        _release()


def test_an_ownerless_order_is_refused_by_the_database(tmp_path):
    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)
        with pytest.raises(sa.exc.DBAPIError):
            db.session.execute(sa.text(
                "INSERT INTO orders (user_id, table_session_id, status, subtotal, total, source, discount_amount,"
                " tax_rate, tax_amount, amount_settled) VALUES (NULL, NULL, 'pending', 1, 1, 'online', 0, 0, 0, 0)"))
            db.session.commit()
        db.session.rollback()
        _release()


def test_downgrade_restores_the_previous_schema_and_reupgrades(tmp_path):
    with _app(tmp_path).app_context():
        upgrade(revision=PREVIOUS)
        _seed_previous()
        before = {t: _checks(t) for t in ("orders", "restaurant_tables", "restaurant_profile")}
        _release()
        upgrade(revision=HEAD)
        _release()
        downgrade(revision=PREVIOUS)
        assert {t: _checks(t) for t in ("orders", "restaurant_tables", "restaurant_profile")} == before
        assert "table_sessions" not in sa.inspect(db.engine).get_table_names()
        assert _columns("orders")["user_id"]["nullable"] is False
        assert db.session.execute(sa.text("SELECT COUNT(*) FROM order_items")).scalar() == 1
        _release()
        upgrade(revision=HEAD)
        assert "table_sessions" in sa.inspect(db.engine).get_table_names()
        _release()


def test_downgrade_refuses_while_guest_orders_exist(tmp_path):
    with _app(tmp_path).app_context():
        upgrade(revision=HEAD)
        db.session.execute(sa.text("INSERT INTO restaurant_tables (name, capacity, status) VALUES ('T1', 4, 'occupied')"))
        db.session.execute(sa.text("INSERT INTO table_sessions (table_id, token_hash, expires_at) "
                                   "VALUES (1, 'h', CURRENT_TIMESTAMP)"))
        db.session.execute(sa.text(
            "INSERT INTO orders (user_id, table_session_id, table_id, status, subtotal, total, source,"
            " discount_amount, tax_rate, tax_amount, amount_settled)"
            " VALUES (NULL, 1, 1, 'pending', 1, 1, 'dine_in', 0, 0, 0, 0)"))
        _release()
        with pytest.raises(SystemExit):   # Flask-Migrate turns the RuntimeError into exit status 1
            downgrade(revision=PREVIOUS)
        db.session.remove()
        assert "table_sessions" in sa.inspect(db.engine).get_table_names()
        _release()


@pytest.mark.parametrize("direction", ["upgrade", "downgrade"])
@pytest.mark.parametrize("fragment", ["DROP TABLE orders", "ALTER TABLE _alembic_tmp_orders RENAME TO orders"])
def test_a_failure_mid_rebuild_rolls_back_everything(tmp_path, direction, fragment):
    """A crash between dropping orders and renaming its rebuilt copy must not
    lose the table or its rows: the SQLite write phase is one transaction."""
    if MYSQL_URL:
        pytest.skip("SQLite-only: MySQL alters orders in place, with no drop/rename")
    with _app(tmp_path).app_context():
        upgrade(revision=PREVIOUS)
        _seed_previous()
        if direction == "downgrade":
            upgrade(revision=HEAD)
            _release()
        start = HEAD if direction == "downgrade" else PREVIOUS

        def raise_on(conn, cursor, statement, parameters, context, executemany):
            if fragment in statement:
                raise RuntimeError(f"simulated failure at: {fragment}")

        sa.event.listen(db.engine, "before_cursor_execute", raise_on)
        try:
            with pytest.raises(SystemExit):
                upgrade(revision=HEAD) if direction == "upgrade" else downgrade(revision=PREVIOUS)
        finally:
            sa.event.remove(db.engine, "before_cursor_execute", raise_on)
        db.session.remove()
        assert db.session.execute(sa.text("SELECT version_num FROM alembic_version")).scalar() == start
        assert db.session.execute(sa.text("SELECT COUNT(*) FROM orders")).scalar() == 1
        assert db.session.execute(sa.text("SELECT COUNT(*) FROM order_items")).scalar() == 1
        assert "_alembic_tmp_orders" not in sa.inspect(db.engine).get_table_names()
        assert db.session.execute(sa.text("PRAGMA foreign_keys")).scalar() == 1
        _release()
        # ... and a retry completes.
        upgrade(revision=HEAD) if direction == "upgrade" else downgrade(revision=PREVIOUS)
        _release()
