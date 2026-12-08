"""The SQLite -> MySQL upgrade pre-flight check (D-INV-02, known issue #51).

SQLite compares strings byte by byte; MySQL's production collation
(`utf8mb4_unicode_ci`) is case- and accent-insensitive. A SQLite database
can therefore hold `'Rice'` and `'rice'` in a `unique` column, and MySQL
rejects the second **during** the upgrade, after earlier migrations have
already applied.

Verified against the real engine on 2026-11-22: on `utf8mb4_unicode_ci`,
inserting `'rice'` after `'Rice'` into a `UNIQUE` column fails with
`(1062, "Duplicate entry 'rice'")`. So the hazard is real, not theoretical,
and `scripts/check_mysql_upgrade_safety.py` exists to find it before an
operator does.

These tests pin the detector. They take **no view on what should happen to
a collision** — that is D-INV-02 and it is open. A detector that silently
missed a pair would be worse than no detector, because it would be
believed.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa

from app.extensions import db as _db
from app.models.category import Category
from app.models.ingredient import Ingredient

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_mysql_upgrade_safety.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_mysql_upgrade_safety", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = _load()


import os

#: These tests store colliding names, which only a SQLite *source* database
#: can hold: MySQL's case- and accent-insensitive collation refuses the
#: second row (1062), which is exactly the failure the checker exists to
#: predict. On the MySQL CI job there is nothing to detect, so they skip.
sqlite_source_only = pytest.mark.skipif(
    os.environ.get("TEST_DATABASE_URL", "").startswith("mysql"),
    reason="needs a SQLite source database; MySQL cannot store colliding names")


def _ingredient(name: str) -> Ingredient:
    """Build one with whatever columns the model currently declares, so
    this does not break every time inventory gains a field."""
    columns = {c.name for c in sa.inspect(Ingredient).columns} - {"id"}
    defaults = {"name": name, "unit": "kg", "current_quantity": 0}
    return Ingredient(**{k: v for k, v in defaults.items() if k in columns})


# =============================================================================
# folding — the approximation of MySQL's collation
# =============================================================================


@pytest.mark.parametrize("left, right", [
    ("Rice", "rice"),
    ("RICE", "rice"),
    ("Tomato", "TOMATO"),
    ("  rice  ", "rice"),          # trailing space: MySQL ignores it too
    ("Crème", "creme"),            # accent-insensitive
    ("Jalapeño", "jalapeno"),
])
def test_values_mysql_would_merge_fold_together(left, right):
    assert checker.fold(left) == checker.fold(right)


@pytest.mark.parametrize("left, right", [
    ("rice", "rice flour"),
    ("tomato", "tomatoes"),
    ("salt", "pepper"),
])
def test_genuinely_different_names_do_not_fold_together(left, right):
    assert checker.fold(left) != checker.fold(right)


# =============================================================================
# detection against a real database
# =============================================================================


def test_a_clean_database_reports_no_collision(app, db):
    _db.session.add_all([_ingredient("Rice"), _ingredient("Tomato")])
    _db.session.commit()

    assert checker.collisions(_db.engine, "ingredients", "name") == []


@sqlite_source_only
def test_a_case_variant_is_detected(app, db):
    _db.session.add_all([_ingredient("Rice"), _ingredient("rice")])
    _db.session.commit()

    found = checker.collisions(_db.engine, "ingredients", "name")
    assert found == [("rice", ["Rice", "rice"])]


@sqlite_source_only
def test_an_accent_variant_is_detected(app, db):
    """`utf8mb4_unicode_ci` is accent-insensitive as well as case-insensitive;
    a check that only folded case would pass this database and still fail
    the upgrade."""
    _db.session.add_all([_ingredient("Crème"), _ingredient("Creme")])
    _db.session.commit()

    found = checker.collisions(_db.engine, "ingredients", "name")
    assert len(found) == 1 and sorted(found[0][1]) == ["Creme", "Crème"]


@sqlite_source_only
def test_three_variants_group_into_one_finding(app, db):
    _db.session.add_all([_ingredient("Rice"), _ingredient("rice"), _ingredient("RICE")])
    _db.session.commit()

    found = checker.collisions(_db.engine, "ingredients", "name")
    assert len(found) == 1
    assert found[0][1] == ["RICE", "Rice", "rice"]


@sqlite_source_only
def test_the_check_covers_categories_not_only_ingredients(app, db):
    """D-INV-02 says "Affected: one column". It is not: `categories.name`
    and `restaurant_tables.name` carry the identical hazard, and an
    upgrade that survives ingredients can still fail on a category."""
    _db.session.add_all([Category(name="Mains", description="a"),
                         Category(name="mains", description="b")])
    _db.session.commit()

    assert checker.collisions(_db.engine, "categories", "name")


def test_every_at_risk_column_named_by_the_script_exists(app, db):
    """A typo in the table list would make the script silently report OK
    for a column it never looked at."""
    inspector = sa.inspect(_db.engine)
    tables = set(inspector.get_table_names())
    for table, column, _ in checker.AT_RISK:
        assert table in tables, f"{table} is not a table"
        assert column in {c["name"] for c in inspector.get_columns(table)}, \
            f"{table}.{column} is not a column"


def test_an_absent_table_is_not_an_error(app, db):
    """The script runs against databases at any migration revision."""
    assert checker.collisions(_db.engine, "table_that_does_not_exist", "name") == []
    assert checker.collisions(_db.engine, "ingredients", "column_that_does_not_exist") == []


# =============================================================================
# it must not change the database it is judging
# =============================================================================


@sqlite_source_only
def test_the_check_writes_nothing(app, db):
    _db.session.add_all([_ingredient("Rice"), _ingredient("rice")])
    _db.session.commit()
    before = _db.session.query(Ingredient).count()

    for table, column, _ in checker.AT_RISK:
        checker.collisions(_db.engine, table, column)

    _db.session.expire_all()
    assert _db.session.query(Ingredient).count() == before


def test_the_script_contains_no_write_statement():
    """Read-only is a property an operator has to trust before pointing
    this at anything, so it is asserted rather than described."""
    source = SCRIPT.read_text(encoding="utf-8")
    body = source.split('"""', 2)[-1].upper()
    for statement in ("INSERT INTO", "UPDATE ", "DELETE FROM", "DROP ", "ALTER ", "CREATE "):
        assert statement not in body, f"the checker contains {statement.strip()!r}"
