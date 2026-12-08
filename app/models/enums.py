"""Controlled vocabularies shared by menu items and customer preferences.

Reused (not duplicated) between the two so a preference and a menu item's
attribute are directly comparable -- the join the future recommendation
engine needs. Kept as Python enums (not free text) because the brief
requires allow-list validation for these dimensions, both in the form layer
and at the database via a CHECK constraint (see app/models/menu_item.py).
"""

from __future__ import annotations

import enum

import sqlalchemy as sa


class SpiceLevel(str, enum.Enum):
    NONE = "none"
    MILD = "mild"
    MEDIUM = "medium"
    HOT = "hot"
    EXTRA_HOT = "extra_hot"


class DietaryType(str, enum.Enum):
    VEGETARIAN = "vegetarian"
    VEGAN = "vegan"
    EGGETARIAN = "eggetarian"
    NON_VEGETARIAN = "non_vegetarian"


class Cuisine(str, enum.Enum):
    INDIAN = "indian"
    CHINESE = "chinese"
    ITALIAN = "italian"
    CONTINENTAL = "continental"
    MEXICAN = "mexican"
    THAI = "thai"
    MULTI_CUISINE = "multi_cuisine"
    OTHER = "other"


class Locale(str, enum.Enum):
    """Languages the customer menu can be shown in (M5). ``en`` is also the
    language of the canonical ``name``/``description`` columns. Adding one is
    a value here plus a CHECK-widening migration for every column using it."""

    EN = "en"
    NE = "ne"


class ReceiptPaperWidth(str, enum.Enum):
    """The paper roll the till printer is loaded with (D-POS-02, owner-approved
    2026-11-20): the two sizes thermal receipt printers actually come in.

    Stored as the printed width so the value reads the way an operator says
    it ("58mm"), and kept on the restaurant profile rather than in
    configuration because it is a property of the hardware at this till, set
    by whoever can already edit the profile.

    ``MM80`` is the ``server_default`` and the value every existing
    installation gets, because an 80 mm roll is exactly what the receipt was
    laid out for before this decision -- so upgrading prints identically.

    This enum describes **paper**, not a driver: nothing here talks to a
    printer. The browser's own print dialog remains the only print path (see
    app/services/receipt.py).
    """

    MM58 = "58mm"
    MM80 = "80mm"


#: The only two dialects this schema supports, as everywhere else in it.
EXACT_CHECK_DIALECTS = ("sqlite", "mysql")


def exact_value_check_sql(column: str, values, dialect: str) -> str:
    """CHECK text that accepts **only** the exact bytes of ``values``.

    ``enum_column`` below emits a plain ``col IN (...)``. That is exact on
    SQLite, which compares strings byte by byte, but **not** on MySQL, whose
    comparison uses the column's collation -- ``utf8mb4_unicode_ci`` in
    production and ``utf8mb4_0900_ai_ci`` on a default MySQL 8 server, both
    case- and accent-insensitive. A plain ``IN`` therefore also accepts
    ``'58MM'``, ``'58mm '`` and ``'58mṃ'`` there, which SQLAlchemy then
    refuses to map back to an enum member when the row is read.

    Casting to a binary string first makes the comparison byte-exact on both
    engines. This is the same text, generalised, that
    ``app/models/organization.py::role_check_sql`` emits for the two
    membership-role columns -- that copy stays where it is because it is
    frozen alongside migration 9a3e6c1d7b54 and compared against it by
    ``tests/test_migrations.py``.
    """
    listed = ", ".join(f"'{value}'" for value in values)
    if dialect == "mysql":
        return f"CAST({column} AS BINARY) IN ({listed})"
    if dialect == "sqlite":
        return f"{column} IN ({listed})"
    raise ValueError(f"unsupported dialect for an exact-value CHECK: {dialect!r}")


def exact_value_checks(column: str, enum_cls: type[enum.Enum], name: str) -> tuple[sa.CheckConstraint, ...]:
    """One ``CheckConstraint`` per supported dialect, each emitted only for
    that dialect (``ddl_if``), so the constraint has one name and the right
    text everywhere."""
    values = [member.value for member in enum_cls]
    return tuple(
        sa.CheckConstraint(exact_value_check_sql(column, values, dialect), name=name).ddl_if(dialect=dialect)
        for dialect in EXACT_CHECK_DIALECTS
    )


def exact_enum_column(enum_cls: type[enum.Enum], length: int) -> sa.Enum:
    """Same storage and value mapping as ``enum_column``, without its generic
    CHECK: pair it with ``exact_value_checks`` in ``__table_args__``."""
    return sa.Enum(
        enum_cls,
        native_enum=False,
        create_constraint=False,
        length=length,
        validate_strings=True,
        values_callable=lambda cls: [member.value for member in cls],
    )


def enum_column(enum_cls: type[enum.Enum], length: int, *, name: str) -> sa.Enum:
    """A constrained-string column (VARCHAR + CHECK, not a native DB enum)
    for one of the classes above.

    Four things have to be true together, and SQLAlchemy defaults three of
    them the other way:

    - ``native_enum=False`` -- a VARCHAR, not a DB-native ENUM type, so
      adding a value later is a plain constraint migration.
    - ``create_constraint=True`` -- **not the default** as of SQLAlchemy
      2.0. Without it, ``native_enum=False`` silently produces a bare
      VARCHAR with no database-level enforcement at all -- caught during
      this project by inspecting the actual emitted DDL, not by reading
      the docs.
    - ``values_callable=...`` -- stores ``member.value`` (e.g.
      ``"admin"``); without it SQLAlchemy stores ``member.name``
      (``"ADMIN"``), which then disagrees with any ``server_default``
      written as the value.
    - an explicit, caller-supplied ``name`` -- left to its default, the
      constraint is named after the *enum class* (e.g. ``"cuisine"``), not
      the column. ``Cuisine`` backs both ``menu_items.cuisine`` and
      ``customer_preferences.cuisine_preference``, so two columns would
      generate the identical constraint name. SQLite tolerates that
      (constraint names are only scoped per-table there); MySQL requires
      ``CHECK`` constraint names to be unique **per schema**, so the second
      ``CREATE TABLE`` would fail outright. Always name it
      ``ck_<table>_<column>``.
    """
    return sa.Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=length,
        validate_strings=True,
        values_callable=lambda cls: [member.value for member in cls],
    )
