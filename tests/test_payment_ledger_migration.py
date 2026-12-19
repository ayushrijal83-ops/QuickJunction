"""Milestone 7.5.1: the e39e6dffcb5d migration -- schema, historical
backfill from the legacy ``payments`` table, and the mandatory downgrade
safeguards (preflight refusal, reconstruction, post-reconstruction
verification).

Follows the pattern in test_ops_migration.py: upgrade to the revision right
before this one, write legacy rows with raw SQL, then run just this
migration and inspect the result directly through the connection (no ORM --
the schema under test is defined by the migration, not by the current
models, by design)."""

from __future__ import annotations

import contextlib
import os
import pathlib
import sys

import pytest
import sqlalchemy as sa
from flask_migrate import downgrade, upgrade

from app import create_app
from app.extensions import db
from config import TestingConfig
from tests.conftest import wipe_mysql_schema

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from migrations.versions.e39e6dffcb5d_add_payment_ledger import (  # noqa: E402
    LedgerDowngradeRefused,
    _BACKFILL_PAYMENT_ENTRIES_SQL,
    _BACKFILL_REFUND_ENTRIES_SQL,
    _BACKFILL_SETTLEMENT_SQL,
    _preflight_downgrade,
)

PRE_REVISION = "c2d5f8a1b3e6"
LEDGER_REVISION = "e39e6dffcb5d"      # this module's own revision


def _app(tmp_path, name: str):
    """A throwaway, per-call SQLite file -- isolated from whatever
    TEST_DATABASE_URL otherwise points at (including real MySQL in CI).

    Flask-SQLAlchemy's db.init_app(), called inside create_app(), binds the
    engine from app.config["SQLALCHEMY_DATABASE_URI"] at that moment and
    ignores any later change to app.config (its own docstring says so).
    Setting application.config AFTER create_app() returns -- the previous
    shape of this helper -- was therefore always a no-op: under a plain
    SQLite run that was invisible, because TestingConfig's own default
    ("sqlite://") and this tmp_path file are both SQLite and equally
    empty/isolated; under TEST_DATABASE_URL=mysql+... every test using this
    helper was silently running its migrations and raw seed SQL against
    the shared MySQL test database instead of an isolated per-test file --
    which is what turned _seed_legacy()'s SQLite-only `INSERT OR IGNORE`
    into a live MySQL syntax error, and the half-applied migration state
    left behind in that *shared* database into cascading failures across
    unrelated tests. Patching the config *class* attribute before
    create_app() runs is what actually takes effect, since db.init_app()
    reads it at that point -- restored immediately after, since the engine
    is already bound by the time create_app() returns.

    The identical pattern (override after create_app()) exists in
    test_m5_migration.py, test_ops_migration.py, test_staff_migration.py
    and test_migrations.py; it carries the same latent defect there, only
    invisible because their seed SQL happens to be portable across both
    dialects. Not fixed here -- out of this correction's scope."""
    original_uri = TestingConfig.SQLALCHEMY_DATABASE_URI
    TestingConfig.SQLALCHEMY_DATABASE_URI = f"sqlite:///{(tmp_path / name).as_posix()}"
    try:
        return create_app("testing")
    finally:
        TestingConfig.SQLALCHEMY_DATABASE_URI = original_uri


def _seed_legacy(conn, *, order_id, user_id=1, total="100.00", refunded="0.00", method="cash",
                  refund_reason=None, with_user=True):
    if with_user:
        conn.execute(sa.text(
            "INSERT OR IGNORE INTO users (id, username, email, password_hash, role, is_active, "
            "session_version, staff_approved, created_at, updated_at) VALUES "
            "(:uid, :un, :em, 'x', 'customer', 1, 0, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        ), {"uid": user_id, "un": f"user{user_id}", "em": f"user{user_id}@example.com"})
    conn.execute(sa.text(
        "INSERT INTO orders (id, user_id, status, subtotal, total, source, created_at, updated_at) "
        "VALUES (:oid, :uid, 'completed', :total, :total, 'online', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
    ), {"oid": order_id, "uid": user_id, "total": total})
    conn.execute(sa.text(
        "INSERT INTO payments (order_id, method, amount, refunded_amount, captured_at, recorded_by_id, "
        "refunded_at, refund_reason, updated_at) VALUES "
        "(:oid, :method, :total, :refunded, CURRENT_TIMESTAMP, :uid, "
        + ("CURRENT_TIMESTAMP" if float(refunded) > 0 else "NULL") + ", :reason, CURRENT_TIMESTAMP)"
    ), {"oid": order_id, "method": method, "total": total, "refunded": refunded, "uid": user_id,
        "reason": refund_reason})


def _upgraded(tmp_path, name, seed):
    application = _app(tmp_path, name)
    with application.app_context():
        upgrade(revision=PRE_REVISION)
        with db.engine.begin() as conn:
            seed(conn)
        upgrade()
    return application


# --- backfill --------------------------------------------------------------------------


def test_backfill_unrefunded_payment(tmp_path):
    def seed(conn):
        _seed_legacy(conn, order_id=1, total="226.00")

    app = _upgraded(tmp_path, "unrefunded.db", seed)
    with app.app_context():
        rows = db.session.execute(sa.text(
            "SELECT entry_type, amount, method, refunded_amount, corrected_amount, reversed_entry_id, "
            "recorded_by_id FROM payment_ledger_entries ORDER BY id"
        )).all()
        assert [tuple(r) for r in rows] == [("payment", 226.0, "cash", 0.0, 0.0, None, 1)]
        settled = db.session.execute(sa.text("SELECT amount_settled FROM orders WHERE id = 1")).scalar()
        assert settled == 226.0
        db.session.remove()
        db.engine.dispose()


def test_backfill_partial_refund(tmp_path):
    def seed(conn):
        _seed_legacy(conn, order_id=1, total="200.00", refunded="50.00", refund_reason="cold fries")

    app = _upgraded(tmp_path, "partial.db", seed)
    with app.app_context():
        rows = db.session.execute(sa.text(
            "SELECT entry_type, amount, reversed_entry_id, recorded_by_id, reason FROM payment_ledger_entries "
            "ORDER BY id"
        )).all()
        assert len(rows) == 2
        payment, refund = rows
        assert (payment.entry_type, payment.amount) == ("payment", 200.0)
        assert (refund.entry_type, refund.amount, refund.recorded_by_id, refund.reason) \
            == ("refund", -50.0, None, "cold fries")
        # reversed_entry_id must point at the payment row's own id
        payment_id = db.session.execute(
            sa.text("SELECT id FROM payment_ledger_entries WHERE entry_type = 'payment'")
        ).scalar()
        assert refund.reversed_entry_id == payment_id
        settled = db.session.execute(sa.text("SELECT amount_settled FROM orders WHERE id = 1")).scalar()
        assert settled == 150.0
        db.session.remove()
        db.engine.dispose()


def test_backfill_full_refund_settles_to_zero(tmp_path):
    def seed(conn):
        _seed_legacy(conn, order_id=1, total="99.00", refunded="99.00")

    app = _upgraded(tmp_path, "full.db", seed)
    with app.app_context():
        settled = db.session.execute(sa.text("SELECT amount_settled FROM orders WHERE id = 1")).scalar()
        assert settled == 0.0
        n = db.session.execute(sa.text(
            "SELECT COUNT(*) FROM payment_ledger_entries WHERE entry_type = 'refund'"
        )).scalar()
        assert n == 1
        db.session.remove()
        db.engine.dispose()


def test_unpaid_order_keeps_default_amount_settled(tmp_path):
    def seed(conn):
        conn.execute(sa.text(
            "INSERT INTO users (id, username, email, password_hash, role, is_active, session_version, "
            "staff_approved, created_at, updated_at) VALUES "
            "(1, 'u', 'u@example.com', 'x', 'customer', 1, 0, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        ))
        conn.execute(sa.text(
            "INSERT INTO orders (id, user_id, status, subtotal, total, source, created_at, updated_at) "
            "VALUES (1, 1, 'pending', 50.00, 50.00, 'online', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        ))

    app = _upgraded(tmp_path, "unpaid.db", seed)
    with app.app_context():
        settled = db.session.execute(sa.text("SELECT amount_settled FROM orders WHERE id = 1")).scalar()
        assert settled == 0.0
        n = db.session.execute(sa.text("SELECT COUNT(*) FROM payment_ledger_entries")).scalar()
        assert n == 0
        db.session.remove()
        db.engine.dispose()


def test_backfill_is_safe_to_run_again(tmp_path):
    """Re-running the exact backfill statements (simulating a retry) must
    not duplicate ledger rows or re-touch amount_settled incorrectly."""

    def seed(conn):
        _seed_legacy(conn, order_id=1, total="200.00", refunded="50.00")

    app = _upgraded(tmp_path, "rerun.db", seed)
    with app.app_context():
        before = db.session.execute(sa.text("SELECT COUNT(*) FROM payment_ledger_entries")).scalar()
        assert before == 2

        with db.engine.begin() as conn:
            conn.execute(sa.text(_BACKFILL_PAYMENT_ENTRIES_SQL))
            conn.execute(sa.text(_BACKFILL_REFUND_ENTRIES_SQL))
            conn.execute(sa.text(_BACKFILL_SETTLEMENT_SQL))

        after = db.session.execute(sa.text("SELECT COUNT(*) FROM payment_ledger_entries")).scalar()
        assert after == before
        settled = db.session.execute(sa.text("SELECT amount_settled FROM orders WHERE id = 1")).scalar()
        assert settled == 150.0
        db.session.remove()
        db.engine.dispose()


# --- downgrade preflight refusals -------------------------------------------------------


def test_downgrade_refuses_order_with_two_payment_entries(tmp_path):
    def seed(conn):
        _seed_legacy(conn, order_id=1, total="100.00")

    app = _upgraded(tmp_path, "multi_payment.db", seed)
    with app.app_context():
        db.session.execute(sa.text(
            "INSERT INTO payment_ledger_entries (order_id, entry_type, amount, method, refunded_amount, "
            "corrected_amount, recorded_by_id, created_at) VALUES "
            "(1, 'payment', 5.00, 'cash', 0, 0, 1, CURRENT_TIMESTAMP)"
        ))
        db.session.commit()
        with db.engine.connect() as conn, pytest.raises(LedgerDowngradeRefused, match="more than one payment ledger entry"):
            _preflight_downgrade(conn)
        db.session.remove()
        db.engine.dispose()


def test_downgrade_refuses_adjustment_or_correction(tmp_path):
    def seed(conn):
        _seed_legacy(conn, order_id=1, total="100.00")

    app = _upgraded(tmp_path, "adjustment.db", seed)
    with app.app_context():
        db.session.execute(sa.text(
            "INSERT INTO payment_ledger_entries (order_id, entry_type, amount, recorded_by_id, created_at) "
            "VALUES (1, 'adjustment', 5.00, 1, CURRENT_TIMESTAMP)"
        ))
        db.session.commit()
        with db.engine.connect() as conn, pytest.raises(LedgerDowngradeRefused, match="adjustment/correction"):
            _preflight_downgrade(conn)
        db.session.remove()
        db.engine.dispose()


def test_downgrade_refuses_payment_with_two_refunds(tmp_path):
    def seed(conn):
        _seed_legacy(conn, order_id=1, total="100.00", refunded="30.00")

    app = _upgraded(tmp_path, "multi_refund.db", seed)
    with app.app_context():
        payment_id = db.session.execute(
            sa.text("SELECT id FROM payment_ledger_entries WHERE entry_type = 'payment'")
        ).scalar()
        db.session.execute(sa.text(
            "INSERT INTO payment_ledger_entries (order_id, entry_type, amount, reversed_entry_id, created_at) "
            "VALUES (1, 'refund', -10.00, :pid, CURRENT_TIMESTAMP)"
        ), {"pid": payment_id})
        db.session.commit()
        with db.engine.connect() as conn, pytest.raises(LedgerDowngradeRefused, match="more than one linked refund"):
            _preflight_downgrade(conn)
        db.session.remove()
        db.engine.dispose()


def test_downgrade_refuses_refunded_amount_mismatch(tmp_path):
    def seed(conn):
        _seed_legacy(conn, order_id=1, total="100.00", refunded="30.00")

    app = _upgraded(tmp_path, "mismatch.db", seed)
    with app.app_context():
        # Desync the payment row's projection from its (single) linked refund.
        db.session.execute(sa.text(
            "UPDATE payment_ledger_entries SET refunded_amount = 99.00 WHERE entry_type = 'payment'"
        ))
        db.session.commit()
        with db.engine.connect() as conn, pytest.raises(LedgerDowngradeRefused, match="does not match"):
            _preflight_downgrade(conn)
        db.session.remove()
        db.engine.dispose()


def test_downgrade_refuses_legacy_orphan_payment(tmp_path):
    """A payments row created after the migration ran (hypothetically, by
    legacy code nothing in this milestone touches) with no ledger
    counterpart must block downgrade rather than silently lose it."""

    def seed(conn):
        _seed_legacy(conn, order_id=1, total="100.00")

    app = _upgraded(tmp_path, "orphan.db", seed)
    with app.app_context():
        with db.engine.begin() as conn:
            conn.execute(sa.text(
                "INSERT INTO users (id, username, email, password_hash, role, is_active, session_version, "
                "staff_approved, created_at, updated_at) VALUES "
                "(2, 'u2', 'u2@example.com', 'x', 'customer', 1, 0, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ))
            conn.execute(sa.text(
                "INSERT INTO orders (id, user_id, status, subtotal, total, source, created_at, updated_at) "
                "VALUES (2, 2, 'completed', 10.00, 10.00, 'online', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ))
            conn.execute(sa.text(
                "INSERT INTO payments (order_id, method, amount, refunded_amount, captured_at, recorded_by_id, "
                "updated_at) VALUES (2, 'cash', 10.00, 0, CURRENT_TIMESTAMP, 2, CURRENT_TIMESTAMP)"
            ))
        with db.engine.connect() as conn, pytest.raises(LedgerDowngradeRefused, match="no corresponding ledger payment"):
            _preflight_downgrade(conn)
        db.session.remove()
        db.engine.dispose()


def test_downgrade_command_exits_nonzero_on_refusal(tmp_path):
    """End-to-end check that the preflight refusal actually stops
    ``flask db downgrade`` and leaves the schema untouched: flask_migrate's
    CLI wrapper catches the RuntimeError and calls sys.exit(1) rather than
    letting LedgerDowngradeRefused propagate -- see the five tests above for
    the refusal reasons themselves, tested directly against
    _preflight_downgrade, whose message flask_migrate logs before exiting
    (see 'ERROR [flask_migrate] Error: ...' in this test's own captured
    stderr when it is run)."""

    def seed(conn):
        _seed_legacy(conn, order_id=1, total="100.00")

    app = _upgraded(tmp_path, "refusal_wiring.db", seed)
    with app.app_context():
        db.session.execute(sa.text(
            "INSERT INTO payment_ledger_entries (order_id, entry_type, amount, recorded_by_id, created_at) "
            "VALUES (1, 'adjustment', 5.00, 1, CURRENT_TIMESTAMP)"
        ))
        db.session.commit()
        with pytest.raises(SystemExit):
            downgrade(revision=PRE_REVISION)
        assert "payment_ledger_entries" in sa.inspect(db.engine).get_table_names()
        assert "amount_settled" in {c["name"] for c in sa.inspect(db.engine).get_columns("orders")}
        db.session.remove()
        db.engine.dispose()


# --- successful downgrade + reconstruction ----------------------------------------------


def test_successful_downgrade_reconstructs_payments_and_drops_ledger(tmp_path):
    def seed(conn):
        _seed_legacy(conn, order_id=1, total="200.00", refunded="50.00", refund_reason="cold fries")

    app = _upgraded(tmp_path, "roundtrip.db", seed)
    with app.app_context():
        # Simulate drift: the ledger's payment entry now disagrees with the
        # still-present legacy row (as if something had changed only the
        # ledger since -- reconstruction must make payments match the
        # ledger, not assume payments is already right).
        db.session.execute(sa.text(
            "UPDATE payment_ledger_entries SET method = 'card' WHERE entry_type = 'payment'"
        ))
        db.session.commit()

        downgrade(revision=PRE_REVISION)

        inspector = sa.inspect(db.engine)
        assert "payment_ledger_entries" not in inspector.get_table_names()
        assert "amount_settled" not in {c["name"] for c in inspector.get_columns("orders")}

        method, amount, refunded = db.session.execute(sa.text(
            "SELECT method, amount, refunded_amount FROM payments WHERE order_id = 1"
        )).one()
        assert (method, amount, refunded) == ("card", 200.0, 50.0)
        db.session.remove()
        db.engine.dispose()


def test_downgrade_on_untouched_ledger_is_a_clean_noop_reconstruction(tmp_path):
    """No drift case: payments is already correct, reconstruction just
    confirms it and the round trip loses nothing."""

    def seed(conn):
        _seed_legacy(conn, order_id=1, total="75.50")

    app = _upgraded(tmp_path, "clean.db", seed)
    with app.app_context():
        downgrade(revision=PRE_REVISION)
        amount = db.session.execute(sa.text("SELECT amount FROM payments WHERE order_id = 1")).scalar()
        assert amount == 75.5
        count = db.session.execute(sa.text("SELECT COUNT(*) FROM payments")).scalar()
        assert count == 1
        db.session.remove()
        db.engine.dispose()


# --- real MySQL verification ------------------------------------------------------------
#
# Runs only when TEST_DATABASE_URL points at MySQL (skipped on the default
# SQLite run). Exercises what SQLite cannot stand in for: the ON DUPLICATE
# KEY UPDATE branch of _reconstruct_payments_from_ledger, and the same raw
# SQL (NOT EXISTS / correlated subqueries / GROUP BY ... HAVING) actually
# running under MySQL's parser and InnoDB rather than SQLite's. The
# `_fresh_schema_for_mysql_migration_tests` fixture in conftest.py wipes
# TEST_DATABASE_URL's schema before each test in this module automatically
# (its name matches "migration") -- but that only protects the first of
# these two tests against whatever ran earlier; it does not run *between*
# or *after* them. Both write directly into that shared database via their
# own `_mysql_app()`, bypassing the standard `app`/`db` fixture (and its
# own create_all()/drop_all()) entirely, so neither gets *any* automatic
# teardown on its own -- hence `_cleanup_shared_mysql_schema` below, which
# both request explicitly.

@pytest.fixture
def _cleanup_shared_mysql_schema():
    """Guarantees the shared TEST_DATABASE_URL MySQL database is wiped
    after test_mysql_full_round_trip_payment_and_refund and
    test_mysql_downgrade_refuses_on_adjustment, regardless of how they
    end. This matters most for the second one: its entire point is
    proving that a downgrade is correctly *refused*, which by design
    leaves the upgraded schema -- and the order_id=1 it seeded -- fully
    intact when the test body returns. Nothing in either test's own body
    can double as that cleanup (dropping the schema mid-test would
    contradict what each is trying to prove), so it belongs here instead,
    in a fixture finalizer that pytest runs whether the test body returns
    normally, raises, or (via `_mysql_test_url()`) skips -- never only
    the pass path.

    Without this, a non-"migration"-named test file collected directly
    afterward (e.g. tests/test_payment_ledger_reconciliation.py, by
    plain alphabetical collection order) would inherit that leftover
    order_id=1 through its own `app` fixture's create_all(), which never
    clears rows out of a table that already exists -- this was confirmed
    to be the actual cause of a previously-failing MySQL CI run (not
    hypothetical)."""
    try:
        yield
    finally:
        wipe_mysql_schema(os.environ.get("TEST_DATABASE_URL", ""))


def _mysql_test_url():
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("mysql"):
        pytest.skip("MySQL verification needs TEST_DATABASE_URL=mysql+pymysql://...@host/..._test")
    return url


def _mysql_app():
    application = create_app("testing")
    application.config["SQLALCHEMY_DATABASE_URI"] = _mysql_test_url()
    return application


def _seed_legacy_mysql(conn, *, order_id, user_id=1, total="100.00", refunded="0.00",
                        refund_reason=None):
    conn.execute(sa.text(
        "INSERT IGNORE INTO users (id, username, email, password_hash, role, is_active, "
        "session_version, staff_approved, created_at, updated_at) VALUES "
        "(:uid, :un, :em, 'x', 'customer', 1, 0, 0, NOW(), NOW())"
    ), {"uid": user_id, "un": f"user{user_id}", "em": f"user{user_id}@example.com"})
    conn.execute(sa.text(
        "INSERT INTO orders (id, user_id, status, subtotal, total, source, created_at, updated_at) "
        "VALUES (:oid, :uid, 'completed', :total, :total, 'online', NOW(), NOW())"
    ), {"oid": order_id, "uid": user_id, "total": total})
    conn.execute(sa.text(
        "INSERT INTO payments (order_id, method, amount, refunded_amount, captured_at, recorded_by_id, "
        "refunded_at, refund_reason, updated_at) VALUES "
        "(:oid, 'cash', :total, :refunded, NOW(), :uid, "
        + ("NOW()" if float(refunded) > 0 else "NULL") + ", :reason, NOW())"
    ), {"oid": order_id, "total": total, "refunded": refunded, "uid": user_id, "reason": refund_reason})


def test_mysql_full_round_trip_payment_and_refund(_cleanup_shared_mysql_schema):
    application = _mysql_app()
    with application.app_context():
        upgrade(revision=PRE_REVISION)
        with db.engine.begin() as conn:
            _seed_legacy_mysql(conn, order_id=1, total="200.00", refunded="50.00", refund_reason="cold fries")

        upgrade()
        assert db.session.execute(sa.text("SELECT amount_settled FROM orders WHERE id = 1")).scalar() == 150.0
        rows = db.session.execute(sa.text(
            "SELECT entry_type, amount FROM payment_ledger_entries ORDER BY id"
        )).all()
        assert [tuple(r) for r in rows] == [("payment", 200.0), ("refund", -50.0)]

        # Drift the ledger's payment entry so reconstruction has to do real work.
        db.session.execute(sa.text("UPDATE payment_ledger_entries SET method = 'wallet' WHERE entry_type = 'payment'"))
        db.session.commit()

        downgrade(revision=PRE_REVISION)
        inspector = sa.inspect(db.engine)
        assert "payment_ledger_entries" not in inspector.get_table_names()
        method, amount, refunded = db.session.execute(sa.text(
            "SELECT method, amount, refunded_amount FROM payments WHERE order_id = 1"
        )).one()
        assert (method, amount, refunded) == ("wallet", 200.0, 50.0)
        db.session.remove()
        db.engine.dispose()


def test_mysql_downgrade_refuses_on_adjustment(_cleanup_shared_mysql_schema):
    application = _mysql_app()
    with application.app_context():
        upgrade(revision=PRE_REVISION)
        with db.engine.begin() as conn:
            _seed_legacy_mysql(conn, order_id=1, total="100.00")
        upgrade()

        db.session.execute(sa.text(
            "INSERT INTO payment_ledger_entries (order_id, entry_type, amount, recorded_by_id, created_at) "
            "VALUES (1, 'adjustment', 5.00, 1, NOW())"
        ))
        db.session.commit()

        with db.engine.connect() as conn, pytest.raises(LedgerDowngradeRefused, match="adjustment/correction"):
            _preflight_downgrade(conn)
        assert "payment_ledger_entries" in sa.inspect(db.engine).get_table_names()
        db.session.remove()
        db.engine.dispose()


# --- the downgrade with SQLite foreign keys actually enforced -----------------------------
#
# The downgrade's DDL rebuilds `orders` (batch mode: copy, DROP, rename) and
# drops `payment_ledger_entries`. SQLite's DROP TABLE runs an implicit DELETE
# FROM while enforcement is on, firing the parent's ON DELETE actions: the
# three RESTRICT children of `orders` (payments, stock_movements,
# payment_ledger_entries) make the drop fail, the CASCADE child (order_items)
# would lose its rows silently, and the ledger's own reversed_entry_id
# self-reference blocks its drop. Until the migration took control of the
# pragma, the downgrade only worked on a connection that was not enforcing --
# which on SQLite is what migration c2d5f8a1b3e6 leaves behind by accident, and
# what the S1 revision (6c2d9e4f7a13) stopped handing on.
#
# Every test here forces enforcement on rather than trusting the pooled
# connection's state.


@contextlib.contextmanager
def _foreign_keys_enforced():
    """Every connection the engine hands out enforces foreign keys. Yields the
    list of pragma values connections carried back to the pool, so a test can
    show the downgrade restored enforcement before releasing its connection."""
    returned = []

    def _on_checkout(dbapi_connection, record, proxy):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def _on_checkin(dbapi_connection, record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys")
        returned.append(cursor.fetchone()[0])
        cursor.close()

    db.session.remove()
    db.engine.dispose()
    sa.event.listen(db.engine, "checkout", _on_checkout)
    sa.event.listen(db.engine, "checkin", _on_checkin)
    try:
        yield returned
    finally:
        sa.event.remove(db.engine, "checkout", _on_checkout)
        sa.event.remove(db.engine, "checkin", _on_checkin)


@contextlib.contextmanager
def _fail_on(fragment):
    """Make the first statement containing ``fragment`` fail, through the engine
    Flask-Migrate's env.py uses (Alembic loads a revision file without
    registering it in sys.modules, so the migration cannot be patched)."""
    def raise_on(conn, cursor, statement, parameters, context, executemany):
        if fragment in statement:
            raise RuntimeError(f"simulated failure at: {fragment}")

    sa.event.listen(db.engine, "before_cursor_execute", raise_on)
    try:
        yield
    finally:
        sa.event.remove(db.engine, "before_cursor_execute", raise_on)


def _seed_order_item(conn, *, order_id, item_id=1, quantity=2, price="25.00"):
    """`order_items` is the one ON DELETE CASCADE child of `orders`: the rows a
    rebuild with enforcement on would delete without saying anything."""
    conn.execute(sa.text(
        "INSERT OR IGNORE INTO categories (id, name, is_active, created_at, updated_at) "
        "VALUES (1, 'Mains', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
    conn.execute(sa.text(
        "INSERT OR IGNORE INTO menu_items (id, category_id, name, price, cuisine, spice_level, "
        "dietary_type, is_available, created_at, updated_at) VALUES "
        "(:iid, 1, 'Thali', :price, 'indian', 'medium', 'vegetarian', 1, CURRENT_TIMESTAMP, "
        "CURRENT_TIMESTAMP)"), {"iid": item_id, "price": price})
    conn.execute(sa.text(
        "INSERT INTO order_items (order_id, menu_item_id, item_name_snapshot, unit_price_snapshot, "
        "quantity, line_total) VALUES (:oid, :iid, 'Thali', :price, :qty, :line)"),
        {"oid": order_id, "iid": item_id, "price": price, "qty": quantity,
         "line": f"{float(price) * quantity:.2f}"})


def _seed_stock_movement(conn, *, order_id, ingredient_id=1):
    """`stock_movements` is the third ON DELETE RESTRICT child of `orders`
    named in the migration's docstring; a 'sale' movement is the one kind that
    carries an order_id (ck_stock_movements_sale_has_order)."""
    conn.execute(sa.text(
        "INSERT OR IGNORE INTO ingredients (id, name, unit, current_quantity, created_at, "
        "updated_at) VALUES (:iid, 'Rice', 'kg', 10, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
        {"iid": ingredient_id})
    conn.execute(sa.text(
        "INSERT INTO stock_movements (ingredient_id, movement_type, quantity_change, "
        "quantity_after, order_id, created_at) VALUES (:iid, 'sale', -1, 9, :oid, "
        "CURRENT_TIMESTAMP)"), {"iid": ingredient_id, "oid": order_id})


def _rows(sql):
    with db.engine.connect() as conn:
        return conn.execute(sa.text(sql)).all()


def _pragma(statement):
    with db.engine.connect() as conn:
        return conn.execute(sa.text(statement)).scalar()


def _trading_data():
    """Every row the downgrade's DDL could destroy, by id."""
    return {
        "orders": _rows("SELECT id, user_id, status, subtotal, total FROM orders ORDER BY id"),
        "order_items": _rows("SELECT id, order_id, menu_item_id, quantity, line_total "
                             "FROM order_items ORDER BY id"),
        "payments": _rows("SELECT order_id, method, amount, refunded_amount FROM payments "
                          "ORDER BY order_id"),
        "stock_movements": _rows("SELECT id, ingredient_id, order_id, quantity_change, "
                                 "quantity_after FROM stock_movements ORDER BY id"),
        "users": _rows("SELECT id, username FROM users ORDER BY id"),
        "menu_items": _rows("SELECT id, name, price FROM menu_items ORDER BY id"),
    }


def _ledger_seed(conn):
    _seed_legacy(conn, order_id=1, total="200.00", refunded="50.00", refund_reason="cold fries")
    _seed_legacy(conn, order_id=2, user_id=2, total="75.50")
    _seed_order_item(conn, order_id=1)
    _seed_order_item(conn, order_id=2, quantity=1)
    _seed_stock_movement(conn, order_id=1)


def test_downgrade_with_foreign_keys_enforced_keeps_orders_and_their_children(tmp_path):
    """The defect this fixes: the downgrade over populated data, on a
    connection that enforces foreign keys the way a real installation's does."""
    app = _upgraded(tmp_path, "fk_downgrade.db", _ledger_seed)
    with app.app_context():
        try:
            before = _trading_data()
            assert len(before["orders"]) == 2 and len(before["order_items"]) == 2
            # All three ON DELETE RESTRICT children of `orders`, and its one
            # CASCADE child, are populated before the rebuild.
            assert len(before["payments"]) == 2 and len(before["stock_movements"]) == 1
            assert _rows("SELECT COUNT(*) FROM payment_ledger_entries")[0][0] > 0

            with _foreign_keys_enforced() as returned:
                assert _pragma("PRAGMA foreign_keys") == 1
                downgrade(revision=PRE_REVISION)

                # Nothing deleted by CASCADE, nothing nulled, no id moved.
                assert _trading_data() == before
                # The downgrade still did its job.
                inspector = sa.inspect(db.engine)
                assert "payment_ledger_entries" not in inspector.get_table_names()
                assert "amount_settled" not in {c["name"] for c in inspector.get_columns("orders")}
                # Referential integrity, and enforcement, intact.
                assert _rows("PRAGMA foreign_key_check") == []
                assert _pragma("PRAGMA foreign_keys") == 1
                db.session.remove()

            assert returned and set(returned) == {1}, \
                "every connection must go back to the pool enforcing foreign keys"

            # Enforcement is live, not merely reported as on.
            with pytest.raises((sa.exc.IntegrityError, sa.exc.OperationalError)):
                with db.engine.begin() as conn:
                    conn.execute(sa.text(
                        "INSERT INTO order_items (order_id, menu_item_id, item_name_snapshot, "
                        "unit_price_snapshot, quantity, line_total) VALUES "
                        "(999999, 1, 'Ghost', 1.00, 1, 1.00)"))
        finally:
            db.session.remove()
            db.engine.dispose()


@pytest.mark.xfail(strict=True, reason=(
    "the re-upgrade fails, not the downgrade: this revision's upgrade() rebuilds `orders` the "
    "same way its downgrade does and has the same unhandled ON DELETE exposure. Reproducible "
    "with no downgrade and no S1 involved -- upgrade c2d5f8a1b3e6 -> e39e6dffcb5d over populated "
    "orders on an enforcing connection fails at DROP TABLE orders. Fixing the upgrade path was "
    "not authorised with the downgrade fix; flip this to a plain test when it is."))
def test_upgrade_downgrade_reupgrade_with_foreign_keys_enforced(tmp_path):
    """The downgrade half of this round trip is covered unconditionally by
    test_downgrade_with_foreign_keys_enforced_keeps_orders_and_their_children;
    this test exists to pin the re-upgrade, which is still broken."""
    app = _upgraded(tmp_path, "fk_roundtrip.db", _ledger_seed)
    with app.app_context():
        try:
            before = _trading_data()
            ledger_before = _rows("SELECT order_id, entry_type, amount, reason "
                                  "FROM payment_ledger_entries ORDER BY id")
            settled_before = _rows("SELECT id, amount_settled FROM orders ORDER BY id")
            assert ledger_before and settled_before

            with _foreign_keys_enforced() as returned:
                downgrade(revision=PRE_REVISION)
                assert "payment_ledger_entries" not in sa.inspect(db.engine).get_table_names()
                assert _trading_data() == before
                assert _rows("PRAGMA foreign_key_check") == []

                db.session.remove()
                upgrade()
                # The ledger is rebuilt from the reconstructed legacy rows, and
                # the settlement backfill lands where it did the first time.
                assert _rows("SELECT order_id, entry_type, amount, reason "
                             "FROM payment_ledger_entries ORDER BY id") == ledger_before
                assert _rows("SELECT id, amount_settled FROM orders ORDER BY id") == settled_before
                assert _trading_data() == before
                assert _rows("PRAGMA foreign_key_check") == []
                assert _pragma("PRAGMA foreign_keys") == 1
                db.session.remove()

            assert returned and set(returned) == {1}
        finally:
            db.session.remove()
            db.engine.dispose()


@pytest.mark.parametrize("fragment", [
    "DROP TABLE orders",
    "ALTER TABLE _alembic_tmp_orders RENAME TO orders",
    "DROP TABLE payment_ledger_entries",
])
def test_a_failed_downgrade_keeps_everything_and_restores_enforcement(tmp_path, fragment):
    app = _upgraded(tmp_path, "fk_failure.db", _ledger_seed)
    with app.app_context():
        try:
            before = _trading_data()
            ledger_before = _rows("SELECT order_id, entry_type, amount FROM payment_ledger_entries "
                                  "ORDER BY id")

            # Step below the QR-ordering revision first (it rebuilds orders too),
            # so the injected failure lands in this module's own revision.
            db.session.remove()
            downgrade(revision="d5f1a8c3e297")
            db.session.remove()
            with _foreign_keys_enforced() as returned:
                with _fail_on(fragment):
                    with pytest.raises(SystemExit):
                        db.session.remove()
                        downgrade(revision=PRE_REVISION)
                db.session.remove()

                # The ledger revision did not complete, and nothing it touches moved.
                assert _trading_data() == before
                assert _rows("SELECT order_id, entry_type, amount FROM payment_ledger_entries "
                             "ORDER BY id") == ledger_before
                # A failed ledger downgrade lands on this revision's own
                # boundary: the chain above it is already stamped and
                # committed, and this revision's write phase rolled back.
                assert _pragma("SELECT version_num FROM alembic_version") == LEDGER_REVISION
                assert _rows("PRAGMA foreign_key_check") == []
                # The write phase was one transaction, so not even the batch
                # working copy survives the rollback.
                assert "_alembic_tmp_orders" not in sa.inspect(db.engine).get_table_names()
                # Enforcement came back even though the downgrade failed.
                assert _pragma("PRAGMA foreign_keys") == 1
                db.session.remove()

                # ... and the retry completes.
                downgrade(revision=PRE_REVISION)
                assert _pragma("SELECT version_num FROM alembic_version") == PRE_REVISION
                assert "payment_ledger_entries" not in sa.inspect(db.engine).get_table_names()
                assert _trading_data() == before
                assert _rows("PRAGMA foreign_key_check") == []
                db.session.remove()

            assert returned and set(returned) == {1}
        finally:
            db.session.remove()
            db.engine.dispose()


def test_a_refused_downgrade_with_enforcement_on_changes_nothing(tmp_path):
    """A preflight refusal still leaves the ledger, the legacy rows and
    foreign-key enforcement exactly as they were."""
    app = _upgraded(tmp_path, "fk_refusal.db", _ledger_seed)
    with app.app_context():
        try:
            with db.engine.begin() as conn:
                conn.execute(sa.text(
                    "INSERT INTO payment_ledger_entries (order_id, entry_type, amount, "
                    "recorded_by_id, created_at) VALUES (1, 'adjustment', 5.00, 1, "
                    "CURRENT_TIMESTAMP)"))
            before = _trading_data()
            ledger_before = _rows("SELECT order_id, entry_type, amount FROM payment_ledger_entries "
                                  "ORDER BY id")

            with _foreign_keys_enforced() as returned:
                with db.engine.connect() as conn, pytest.raises(LedgerDowngradeRefused,
                                                                match="adjustment/correction"):
                    _preflight_downgrade(conn)
                with pytest.raises(SystemExit):
                    db.session.remove()
                    downgrade(revision=PRE_REVISION)
                db.session.remove()

                assert "payment_ledger_entries" in sa.inspect(db.engine).get_table_names()
                assert _trading_data() == before
                assert _rows("SELECT order_id, entry_type, amount FROM payment_ledger_entries "
                             "ORDER BY id") == ledger_before
                assert _pragma("PRAGMA foreign_keys") == 1
                assert _rows("PRAGMA foreign_key_check") == []
                db.session.remove()

            assert returned and set(returned) == {1}
        finally:
            db.session.remove()
            db.engine.dispose()
