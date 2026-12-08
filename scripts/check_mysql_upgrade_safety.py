"""Can this database be migrated from SQLite to MySQL?

**The problem, in one sentence.** SQLite compares strings byte by byte;
MySQL's default collation (`utf8mb4_0900_ai_ci`, and `utf8mb4_unicode_ci`
in production) is case- *and* accent-insensitive. So a SQLite database can
hold both `'Rice'` and `'rice'` in a column declared `unique`, and MySQL
will reject the second row — **part-way through the upgrade**, after
earlier migrations have already run.

Nothing warned about this before. This script is that warning: it reads a
database and reports every value that is distinct under SQLite's rules and
identical under MySQL's.

**It is read-only and decides nothing.** It issues SELECTs, writes
nothing, creates and drops nothing, and takes no view on what *should*
happen to a collision — that is **D-INV-02**, which is the product
owner's and is still open. The decision's own text says option 1 needs a
migration that "must first detect existing case-duplicates and ask what to
do with them". This is the detector half, which every option needs and
none of them is.

**Scope is wider than D-INV-02 describes.** That entry says "Affected: one
column". Enumerating the schema finds the same hazard on `categories.name`
and `restaurant_tables.name`, and `users.username` / `users.email` (whose
case question was settled separately — see
`tests/test_mysql_username_collation.py`). All of them are checked here;
a report that covered only ingredients would let an upgrade fail on a
category.

Usage::

    # the database the application is configured to use
    python scripts/check_mysql_upgrade_safety.py

    # or an explicit one
    python scripts/check_mysql_upgrade_safety.py --url "sqlite:///path/to/app.db"

Exit code 0 means no collision was found; 1 means the upgrade would fail
and the output names every value involved; 2 means the check could not
run.
"""
from __future__ import annotations

import argparse
import os
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import sqlalchemy as sa  # noqa: E402

#: (table, column, what a collision means for the operator). Every
#: single-column unique text column a human can type into. Generated
#: columns -- token hashes, public ids -- are excluded: they are produced
#: in one case by the application and a collision there would mean a
#: hash collision, not a typing one.
AT_RISK: tuple[tuple[str, str, str], ...] = (
    ("ingredients", "name", "two ingredients the kitchen means as one (D-INV-02)"),
    ("categories", "name", "two menu categories that would merge on MySQL"),
    ("restaurant_tables", "name", "two tables that would merge on MySQL"),
    ("users", "username", "two accounts that MySQL would treat as the same login"),
    ("users", "email", "two accounts sharing an address under MySQL's collation"),
)


def fold(value: str) -> str:
    """Approximate `utf8mb4_0900_ai_ci`: case- and accent-insensitive.

    NFKD splits an accented character into its base plus a combining
    mark; dropping the marks leaves the base. Casefold, not lower(), so
    non-ASCII pairs fold the way a Unicode collation folds them. This is
    an approximation and deliberately a slightly *eager* one: it may
    report a pair MySQL would tolerate, which costs a look, where missing
    one costs a failed upgrade.
    """
    decomposed = unicodedata.normalize("NFKD", value)
    without_marks = "".join(c for c in decomposed if not unicodedata.combining(c))
    return without_marks.casefold().strip()


def collisions(engine: sa.Engine, table: str, column: str) -> list[tuple[str, list[str]]]:
    """Values in `table.column` that are distinct now and identical on MySQL."""
    inspector = sa.inspect(engine)
    if table not in inspector.get_table_names():
        return []
    if column not in {c["name"] for c in inspector.get_columns(table)}:
        return []

    grouped: dict[str, set[str]] = defaultdict(set)
    with engine.connect() as connection:
        rows = connection.execute(
            sa.text(f"SELECT {column} FROM {table} WHERE {column} IS NOT NULL")  # noqa: S608
        )
        for (value,) in rows:
            grouped[fold(str(value))].add(str(value))

    return sorted(
        (key, sorted(values)) for key, values in grouped.items() if len(values) > 1
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=None,
                        help="Database URL. Defaults to the application's DATABASE_URL.")
    args = parser.parse_args()

    url = args.url or os.environ.get("DATABASE_URL")
    if not url:
        print("No database URL. Pass --url or set DATABASE_URL.", file=sys.stderr)
        return 2

    # Host and database only -- never the credentials.
    try:
        shown = sa.engine.make_url(url).render_as_string(hide_password=True)
    except Exception:                                      # noqa: BLE001
        shown = "(unparseable URL)"
    print(f"Reading (read-only): {shown}")

    if url.startswith("mysql"):
        print("\nNote: this database is already MySQL, so its unique indexes have\n"
              "already enforced the stricter rule. The check still runs, and finding\n"
              "nothing is the expected result.")

    try:
        engine = sa.create_engine(url, pool_pre_ping=True)
        with engine.connect():
            pass
    except Exception as exc:                               # noqa: BLE001
        print(f"\nCould not connect: {type(exc).__name__}", file=sys.stderr)
        return 2

    total = 0
    print("\nColumns a person types into, that are unique and case-folded by MySQL:")
    print("=" * 72)
    for table, column, meaning in AT_RISK:
        found = collisions(engine, table, column)
        status = "OK" if not found else f"{len(found)} COLLISION(S)"
        print(f"  {table}.{column:<10} {status}")
        for key, values in found:
            total += 1
            print(f"      folds to {key!r}: {', '.join(repr(v) for v in values)}")
            print(f"      -> {meaning}")

    print("=" * 72)
    if total == 0:
        print("\nNo collisions. This database can be migrated to MySQL without\n"
              "tripping a unique index on one of these columns.\n\n"
              "That is a statement about the data as it is now, not a guarantee:\n"
              "a row typed tomorrow can reintroduce one. Until D-INV-02 is\n"
              "answered, nothing in the application prevents it.")
        return 0

    print(f"\n{total} collision(s). **This database cannot be migrated to MySQL as it\n"
          "stands** -- the unique index would reject the second row of each pair,\n"
          "part-way through the upgrade.\n\n"
          "What to do is D-INV-02, and it is the owner's decision, not this\n"
          "script's. The three options on file are: fold names on write (the\n"
          "recommendation), make MySQL case-sensitive with a binary collation, or\n"
          "accept that such databases cannot migrate. Whichever is chosen, these\n"
          "rows must be merged or renamed first.\n\n"
          "Take a backup before touching any of them: scripts/backup_database.py")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
