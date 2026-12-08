"""DC15 — the capacity probe's safety gate.

`scripts/capacity_probe.py` is the most destructive script in the
repository: it drops every table in its target, recreates them and writes
tens of thousands of rows. Until DC15 that was survivable by construction,
because it accepted nothing but a throwaway SQLite file it had usually made
itself. DC15 widened the gate to accept **MySQL**, so that the production
engine would stop being the one engine with no capacity figures — and a
widened gate on a destructive script is a thing to test rather than to
trust.

The rule it must enforce is the project's existing one, the same rule
`tests/conftest.py` and `scripts/verify_mysql.py` apply: a MySQL target's
database name ends in `_test`, and is not the database `DATABASE_URL`
points at.

These tests import the gate directly rather than running the script, so
nothing here can reach a database at all.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROBE = REPO / "scripts" / "capacity_probe.py"


def _gate():
    """Load the module without executing its ``__main__`` block."""
    spec = importlib.util.spec_from_file_location("capacity_probe_under_test", PROBE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def probe():
    return _gate()


@pytest.mark.parametrize("url", [
    "sqlite:///C:/tmp/qj_capacity_probe_x/capacity_probe.db",
    "sqlite:///:memory:",
    "mysql+pymysql://u:p@127.0.0.1:3306/quick_junction_test",
    "mysql+pymysql://u:p@127.0.0.1:3306/anything_test?charset=utf8mb4",
    "mysql://u:p@127.0.0.1:3306/qj_test",
])
def test_a_disposable_target_is_accepted(probe, url, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    probe._refuse_non_disposable(url)          # must not raise


@pytest.mark.parametrize("url, because", [
    ("mysql+pymysql://u:p@127.0.0.1:3306/quick_junction",
     "the developer database: its name does not end in _test"),
    ("mysql+pymysql://u:p@127.0.0.1:3306/quick_junction_testing",
     "'_testing' is not '_test' -- the suffix rule is exact"),
    ("mysql+pymysql://u:p@127.0.0.1:3306/production",
     "a production-looking name"),
    ("sqlite:///C:/work/quick_junction.db",
     "a SQLite file that is not a probe file"),
    ("postgresql://u:p@localhost/anything_test",
     "an engine this project does not run on"),
    ("mysql+pymysql://u:p@127.0.0.1:3306/",
     "no database named at all"),
])
def test_everything_else_is_refused(probe, url, because, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(SystemExit) as excinfo:
        probe._refuse_non_disposable(url)
    assert "refuses" in str(excinfo.value) or "names no database" in str(excinfo.value), because


def test_the_database_the_installation_uses_is_refused_even_if_it_ends_in_test(probe, monkeypatch):
    """The suffix rule alone is not enough.

    An installation whose own `DATABASE_URL` happens to end in `_test` would
    otherwise be wiped by a probe run. `scripts/verify_mysql.py` has carried
    this second check since it was written; the probe now does too.
    """
    url = "mysql+pymysql://u:p@127.0.0.1:3306/quick_junction_test"
    monkeypatch.setenv("DATABASE_URL", "mysql+pymysql://other:pw@db.internal:3306/quick_junction_test")
    with pytest.raises(SystemExit) as excinfo:
        probe._refuse_non_disposable(url)
    assert "DATABASE_URL points at" in str(excinfo.value)


def test_a_different_database_on_the_same_server_is_still_fine(probe, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mysql+pymysql://u:p@127.0.0.1:3306/quick_junction")
    probe._refuse_non_disposable("mysql+pymysql://u:p@127.0.0.1:3306/quick_junction_test")


def test_the_query_string_is_not_mistaken_for_the_database_name(probe, monkeypatch):
    """`?charset=utf8mb4` is how every MySQL URL in this project is written."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert probe._database_name(
        "mysql+pymysql://u:p@127.0.0.1:3306/quick_junction_test?charset=utf8mb4"
    ) == "quick_junction_test"


def test_the_probe_empties_a_shared_schema_before_seeding():
    """On MySQL the target is a shared `*_test` database that may still hold
    tables from an earlier run, and `create_all()` does not alter an existing
    table -- the trap behind known issue #47. The probe must drop first, or a
    run silently measures its predecessor's schema.

    Asserted by reading the source, because the alternative is seeding a real
    database inside a unit test.
    """
    source = PROBE.read_text(encoding="utf-8")
    drop = source.index("db.drop_all()")
    create = source.index("db.create_all()")
    assert drop < create, "capacity_probe must drop the schema before recreating it"


def test_the_output_names_the_engine_it_measured():
    """A SQLite figure labelled as though it were a MySQL one is worse than
    no figure. The report line must be derived from the target, not fixed.
    """
    source = PROBE.read_text(encoding="utf-8")
    assert re.search(r'engine\s*=\s*"MySQL"\s*if\s*url\.startswith', source), \
        "the timings line must name the engine actually measured"
    assert "local SQLite, no HTTP" not in source, \
        "the engine in the timings line must not be hard-coded"


@pytest.mark.parametrize("url, expected", [
    ("mysql+pymysql://qj_user:pw@127.0.0.1:3306/quick_junction_test?charset=utf8mb4",
     "mysql+pymysql://qj_user:***@127.0.0.1:3306/quick_junction_test?charset=utf8mb4"),
    # A password containing '@' and ':' -- the case the first regex written
    # for this leaked the tail of.
    ("mysql+pymysql://qj_user:s3cr3tP@ss:x@127.0.0.1:3306/db_test",
     "mysql+pymysql://qj_user:***@127.0.0.1:3306/db_test"),
    # Nothing to hide, nothing changed.
    ("sqlite:///C:/tmp/capacity_probe.db", "sqlite:///C:/tmp/capacity_probe.db"),
])
def test_the_printed_url_never_carries_the_password(probe, url, expected):
    """The probe's output is written to be pasted into a report, and its
    first line is the target URL. On MySQL that URL carries the application
    account's password -- which is exactly what happened on the first MySQL
    run in DC15, before this was fixed.
    """
    assert probe._redacted(url) == expected


def test_the_probe_prints_the_redacted_url_and_not_the_raw_one():
    source = PROBE.read_text(encoding="utf-8")
    assert 'print(f"database: {_redacted(url)}")' in source
    assert 'print(f"database: {url}")' not in source
