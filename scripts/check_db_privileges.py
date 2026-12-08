"""Is the runtime database account actually DML-only? (M7.3, S10)

**The gap this fills.** M7.3 split the database accounts: `qj_user` runs
the application with `SELECT, INSERT, UPDATE, DELETE` and nothing more,
while a separate `qj_migrator` holds DDL for migrations. An installation
created *before* M7.3 keeps its DDL grants until an operator runs the
opt-in `db_setup.py narrow-runtime`, and **nothing runs that
automatically**. `db_setup.py verify` checks the schema, the migration
revision, the engine and the collation — it does not check privileges at
all. So an installation could pass verification while its application
account could still `DROP TABLE orders`.

This script closes that. It answers one question — *what can the account
the application actually connects as do?* — and it answers it **as that
account**, so it needs no administrator credential and can be run on a
pilot host by whoever runs the app.

**Read-only.** It issues `SHOW GRANTS FOR CURRENT_USER()` and nothing
else. It never grants, revokes, creates or drops; narrowing an
installation is `db_setup.py narrow-runtime`, deliberately a separate,
explicit, opt-in command.

**This is not the privilege drill.** `tests/test_privilege_separation.py`
::`test_live_privilege_separation_drill` proves the separation *works* —
that the migrator can create a table and the runtime account cannot — and
it needs an administrator credential to set the two accounts up. This
checks the weaker, cheaper thing: that the account in `DATABASE_URL` is
shaped the way M7.3 intends. Both are worth having; neither substitutes
for the other.

Usage::

    python scripts/check_db_privileges.py
    python scripts/check_db_privileges.py --url "mysql+pymysql://qj_user:...@host/db"

Exit 0 when the runtime account is narrowed, 1 when it still holds DDL,
2 when the check could not run.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

import sqlalchemy as sa

#: What a narrowed runtime account is allowed to hold.
RUNTIME_DML = frozenset({"SELECT", "INSERT", "UPDATE", "DELETE"})

#: Schema-level privileges that let an account change the shape of the
#: schema. None belongs to a runtime account.
SCHEMA_DDL = frozenset({
    "CREATE", "DROP", "ALTER", "INDEX", "REFERENCES", "CREATE VIEW",
    "CREATE ROUTINE", "ALTER ROUTINE", "CREATE TEMPORARY TABLES",
    "TRIGGER", "EVENT", "EXECUTE", "LOCK TABLES", "SHOW VIEW",
})

#: Server-wide privileges. A schema-scoped "ALL PRIVILEGES" does NOT confer
#: these -- they exist only at `*.*` -- so expanding ALL PRIVILEGES into them
#: for a schema-scoped entry would report rights the account does not hold. A
#: security tool that overstates gets ignored as quickly as one that
#: understates.
GLOBAL_ONLY = frozenset({
    "SUPER", "FILE", "PROCESS", "RELOAD", "SHUTDOWN", "CREATE USER",
    "REPLICATION SLAVE", "REPLICATION CLIENT",
})

DDL_AND_WORSE = SCHEMA_DDL | GLOBAL_ONLY | {"GRANT OPTION"}

GRANT_LINE = re.compile(
    r"^GRANT\s+(?P<privs>.+?)\s+ON\s+(?P<scope>\S+)\s+TO\s", re.I | re.S
)


def parse_grants(lines: list[str]) -> list[tuple[str, set[str], bool]]:
    """-> [(scope, privileges, grant_option)]. `ALL PRIVILEGES` expands."""
    parsed = []
    for line in lines:
        match = GRANT_LINE.match(line.strip())
        if not match:
            continue
        scope = match.group("scope").replace("`", "")
        raw = match.group("privs").upper()
        if "ALL PRIVILEGES" in raw:
            # `ALL PRIVILEGES ON *.*` is everything; on one schema it is
            # everything *applicable to a schema*, which excludes SUPER,
            # FILE and the rest of GLOBAL_ONLY.
            privileges = set(RUNTIME_DML) | set(SCHEMA_DDL)
            if scope in ("*.*", "*"):
                privileges |= set(GLOBAL_ONLY)
        else:
            privileges = {p.strip().split("(")[0].strip() for p in raw.split(",")}
        parsed.append((scope, privileges, "WITH GRANT OPTION" in line.upper()))
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=None, help="Defaults to DATABASE_URL.")
    args = parser.parse_args()

    url = args.url or os.environ.get("DATABASE_URL")
    if not url:
        print("No database URL. Pass --url or set DATABASE_URL.", file=sys.stderr)
        return 2

    if not url.startswith("mysql"):
        print("Not a MySQL database -- privilege separation does not apply.\n"
              "SQLite has no account model: whoever can open the file has every\n"
              "right over it. That is one of the reasons production is MySQL.")
        return 0

    try:
        parsed_url = sa.engine.make_url(url)
        print(f"Checking (read-only): {parsed_url.render_as_string(hide_password=True)}")
        engine = sa.create_engine(url, pool_pre_ping=True)
        with engine.connect() as connection:
            whoami = connection.execute(sa.text("SELECT CURRENT_USER()")).scalar()
            grants = [row[0] for row in connection.execute(sa.text("SHOW GRANTS FOR CURRENT_USER()"))]
    except Exception as exc:                               # noqa: BLE001
        print(f"\nCould not read grants: {type(exc).__name__}", file=sys.stderr)
        return 2

    schema = parsed_url.database
    print(f"Connected as: {whoami}\n")
    print("Grants held:")
    for line in grants:
        print(f"    {line}")

    excess: dict[str, set[str]] = {}
    for scope, privileges, grant_option in parse_grants(grants):
        # USAGE alone means "may connect", which every account needs.
        held = (privileges & DDL_AND_WORSE) | ({"GRANT OPTION"} if grant_option else set())
        if held:
            excess[scope] = held

    print()
    if not excess:
        print("=" * 68)
        print("NARROWED. The runtime account holds no DDL and no GRANT OPTION.")
        print("=" * 68)
        print("\nThis says the account is shaped correctly. It does not prove the\n"
              "separation works end to end -- that is the live drill in\n"
              "tests/test_privilege_separation.py, which needs an admin credential.")
        return 0

    print("=" * 68)
    print("NOT NARROWED. The application's own account can change the schema.")
    print("=" * 68)
    for scope, held in sorted(excess.items()):
        # Exact match: `quick_junction_test.*` is not `quick_junction.*`,
        # and labelling it as such sent the reader to the wrong database.
        owns = schema and scope in (f"{schema}.*", schema)
        marker = "  <-- the application's own schema" if owns else ""
        print(f"\n  on {scope}{marker}")
        print(f"      {', '.join(sorted(held))}")

    print("\nWhy it matters: a SQL-injection flaw, a mistaken script or a stolen\n"
          "application credential can DROP or ALTER tables, not just read and\n"
          "write rows. M7.3 exists to make that impossible.\n")
    print("To narrow an existing installation (needs an administrator credential,\n"
          "and takes a backup first -- see docs/BACKUP_AND_RECOVERY_RUNBOOK.md):\n")
    print("    python scripts/db_setup.py narrow-runtime\n")
    print("It is opt-in and nothing runs it automatically, which is why an\n"
          "installation can sit in this state indefinitely without complaint.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
