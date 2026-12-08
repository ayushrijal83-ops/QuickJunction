"""Run the full MySQL 8 verification sequence against a disposable database.

Why this exists
---------------
The last MySQL verification was at migration head ``9a3e6c1d7b54`` (CI,
after O3.5: 3,314 passed). The head is now ``c3a9e5d17f64``: seven new
migrations, one modified one, and roughly 1,800 tests that have never run on
MySQL. SQLite is forgiving about things MySQL is not — case- and
accent-insensitive collations, constrained-string CHECK text,
``SELECT … FOR UPDATE``, decimal arithmetic — and two of the three causes of
this project's one historical MySQL CI failure (O3.3) were exactly those.

This script runs the whole sequence in one go and reports each step, so the
gap can be closed in a single sitting rather than by remembering nine
commands.

What it refuses to do
---------------------
**It will not touch a database that is not obviously disposable.** The
target's name must end in ``_test``, which is the same rule
``tests/conftest.py`` enforces — and it additionally refuses a URL whose
database matches ``DATABASE_URL``'s, so pointing it at the developer
database fails rather than dropping its tables. It never creates or drops a
database: an operator does that, deliberately.

It also never writes to the configured application database, never reads
``DATABASE_URL`` for anything but that safety comparison, and never pushes,
commits or deploys.

Usage
-----
::

    python scripts/verify_mysql.py \\
        --url "mysql+pymysql://qj_test:PASSWORD@127.0.0.1:3306/quickjunction_test?charset=utf8mb4"

Add ``--skip-full-suite`` to run only the migration and guard steps, which
takes minutes rather than most of an hour.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

#: The five guards the CI job enforces, each an exact pass count. A guard
#: that no longer matches means the suite changed and the workflow needs
#: updating -- which is a real finding, not a flake, so it is reported
#: rather than tolerated.
GUARDS: list[tuple[str, list[str], int]] = [
    ("MySQL concurrency", ["tests/test_mysql_concurrency.py"], 15),
    ("MySQL username collation", ["tests/test_mysql_username_collation.py"], 3),
    ("O1 installation identity",
     ["tests/test_installation_migration.py", "tests/test_installation_backup_restore.py"], 6),
    ("O2 organization membership",
     ["tests/test_organization.py", "tests/test_organization_migration.py"], 45),
    ("O3.3 membership roles",
     ["tests/test_membership_roles.py", "tests/test_membership_roles_migration.py"], 84),
]

#: The campaign's own migration tests. The CI job now guards these too (see
#: "Guard - campaign migration tests" in .github/workflows/ci.yml), added
#: after the first real MySQL run found two migration defects in exactly
#: these files; they are still run here explicitly and must not skip.
CAMPAIGN_MIGRATION_TESTS = [
    "tests/test_campaign_events_migration.py",
    "tests/test_migrations.py",
    "tests/test_m5_migration.py",
    "tests/test_owner_slot_migration.py",
    "tests/test_payment_ledger_migration.py",
    "tests/test_receipt_paper_width_migration.py",
]

#: Tests that exercise money and stock under real concurrency. On SQLite
#: several of these skip, so MySQL is the only place they prove anything.
CONCURRENCY_TESTS = [
    "tests/test_mysql_concurrency.py",
    "tests/test_payment_ledger_reconciliation.py",
    "tests/test_inventory.py",
]

BACKUP_TESTS = [
    "tests/test_backup_restore.py",
    "tests/test_installation_backup_restore.py",
    "tests/test_payment_ledger_backup_restore_drill.py",
]


class Refused(SystemExit):
    pass


def _database_name(url: str) -> str:
    tail = url.split("/")[-1]
    return tail.split("?")[0]


def _refuse_unless_disposable(url: str) -> str:
    """The one safety gate. Mirrors ``tests/conftest.py``'s rule."""
    if not url.startswith(("mysql://", "mysql+pymysql://")):
        raise Refused(f"Not a MySQL URL: {url.split('@')[-1]}")

    name = _database_name(url)
    if not name:
        raise Refused("The URL names no database.")
    if not name.endswith("_test"):
        raise Refused(
            f"Refusing to run against {name!r}.\n"
            "The target database's name must end in '_test'. This is the same rule\n"
            "tests/conftest.py enforces, and it is what stops this script from\n"
            "running against a database somebody depends on."
        )

    configured = os.environ.get("DATABASE_URL", "")
    if configured and _database_name(configured) == name:
        raise Refused(
            f"Refusing to run against {name!r}: it is the database DATABASE_URL points at.\n"
            "Create a separate throwaway database for verification."
        )
    return name


def _wipe(url: str) -> None:
    """Leave the shared *_test database empty before a step runs.

    Each step below is an independent pytest invocation against one shared
    database, so a step inherits whatever the previous one left -- and a
    pytest run that ends in a failure can leave tables behind, at an older
    revision, with rows in them. That is how the MySQL concurrency guard came
    to fail only when it ran *after* the full suite, having passed every time
    it was run on its own. Starting each step from an empty schema makes a
    step's result depend on the step, not on its neighbours.

    Uses the same helper the test suite uses, so the same '*_test' safety rule
    applies to this call as to every other wipe.
    """
    sys.path.insert(0, str(REPO))
    from tests.conftest import wipe_mysql_schema
    wipe_mysql_schema(url)


def _run(label: str, args: list[str], env: dict) -> tuple[bool, str, float]:
    started = time.perf_counter()
    completed = subprocess.run(
        args, cwd=REPO, env=env, capture_output=True, text=True, errors="replace")
    elapsed = time.perf_counter() - started
    output = (completed.stdout or "") + (completed.stderr or "")
    return completed.returncode == 0, output, elapsed


def _pytest(paths: list[str], extra: list[str] | None = None) -> list[str]:
    return [sys.executable, "-m", "pytest", *paths, "-o", "addopts=", "-q", "-rs",
            "--no-header", "-p", "no:cacheprovider", *(extra or [])]


def _summary_line(output: str) -> str:
    for line in reversed(output.strip().splitlines()):
        if " passed" in line or " failed" in line or " error" in line.lower():
            return line.strip()
    return output.strip().splitlines()[-1] if output.strip() else "(no output)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True,
                        help="A disposable MySQL URL whose database name ends in _test.")
    parser.add_argument("--skip-full-suite", action="store_true",
                        help="Run only the migration, guard and drill steps.")
    args = parser.parse_args()

    name = _refuse_unless_disposable(args.url)

    env = dict(os.environ)
    env["TEST_DATABASE_URL"] = args.url
    env["PYTHONUTF8"] = "1"

    redacted = args.url.split("@")[-1]
    print(f"target database: {name}  (at {redacted})")
    print("this script never creates or drops a database, and never touches DATABASE_URL\n")

    steps: list[tuple[str, list[str], str | None]] = []

    if not args.skip_full_suite:
        steps.append(("Full suite on MySQL", _pytest([]),
                      "roughly 1,750 of these have never run on MySQL"))

    steps.append(("Schema matches the models after migrating",
                  _pytest(["tests/test_migrations.py"]), None))
    steps.append(("Campaign migration tests", _pytest(CAMPAIGN_MIGRATION_TESTS),
                  "the seven new migrations"))
    steps.append(("Payment-ledger concurrency", _pytest(CONCURRENCY_TESTS),
                  "money and stock under real row locks"))
    steps.append(("Backup and restore drills", _pytest(BACKUP_TESTS),
                  "needs mysqldump and mysql on PATH"))

    results = []
    for label, command, note in steps:
        print(f"-> {label}" + (f"  ({note})" if note else ""), flush=True)
        _wipe(args.url)                 # a step's result must not depend on its neighbours
        ok, output, elapsed = _run(label, command, env)
        summary = _summary_line(output)
        print(f"   {'PASS' if ok else 'FAIL'}  {elapsed:7.1f}s  {summary}")
        if not ok:
            tail = [line for line in output.splitlines()
                    if line.startswith(("FAILED", "ERROR", "E   "))][:12]
            for line in tail:
                print(f"     {line}")
        # A skip on MySQL is a finding: the MySQL-only tests exist precisely
        # to run here, so one that skips means the URL is not reaching MySQL.
        skipped = "skipped" in summary
        results.append((label, ok, skipped, summary))
        print(flush=True)

    print("-> CI guards (exact pass counts the workflow enforces)", flush=True)
    for label, paths, expected in GUARDS:
        _wipe(args.url)
        ok, output, elapsed = _run(label, _pytest(paths), env)
        summary = _summary_line(output)
        matches = ok and summary.startswith(f"{expected} passed") and "skipped" not in summary
        print(f"   {'PASS' if matches else 'FAIL'}  expected {expected:>3} passed, none skipped"
              f"  |  got: {summary}  ({label})")
        results.append((f"guard: {label}", matches, "skipped" in summary, summary))

    print("\n" + "=" * 78)
    failed = [r for r in results if not r[1]]
    skipped = [r for r in results if r[2]]
    for label, ok, was_skipped, summary in results:
        mark = "PASS" if ok else "FAIL"
        print(f"{mark}  {label:<46} {summary}")
    print("=" * 78)

    if skipped:
        print("\nSomething skipped. On MySQL that is a finding, not a tolerance: the")
        print("MySQL-only tests exist to run here, and a skip usually means")
        print("TEST_DATABASE_URL is not reaching MySQL.")
    if failed:
        print(f"\n{len(failed)} step(s) failed. MySQL verification is NOT complete.")
        return 1

    print("\nAll steps passed. Record this in docs/STATUS.md with the date, the")
    print("database engine version and the migration head -- it is the evidence")
    print("every 'locally verified' row in docs/VERIFICATION_CHECKLIST.md is")
    print("currently missing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
