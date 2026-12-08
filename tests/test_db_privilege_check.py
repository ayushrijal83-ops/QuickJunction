"""The runtime-account privilege check (`scripts/check_db_privileges.py`).

M7.3 split the database accounts so the application cannot change its own
schema. An installation created before M7.3 keeps its DDL until someone
runs the opt-in `db_setup.py narrow-runtime`, and nothing runs it
automatically — so the state can persist indefinitely without complaint.
`db_setup.py verify` checks the schema, the revision, the engine and the
collation; it never looks at privileges.

This script is that missing check, and these tests pin its grant parsing.
Parsing is where a tool like this goes quietly wrong: a security report
that overstates gets ignored as fast as one that understates, and both
leave the operator believing something false.

Run against this machine's own development installation on 2026-11-22, it
correctly reported **NOT NARROWED** — `qj_user` holds `CREATE, DROP,
ALTER, INDEX, REFERENCES` on `quick_junction`. That is a real instance of
the condition `docs/STATUS.md` describes, found rather than assumed.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_db_privileges.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_db_privileges", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = _load()


def excess(lines: list[str]) -> dict[str, set[str]]:
    """What the script would report as more-than-DML, per scope."""
    found = {}
    for scope, privileges, grant_option in checker.parse_grants(lines):
        held = (privileges & checker.DDL_AND_WORSE) | ({"GRANT OPTION"} if grant_option else set())
        if held:
            found[scope] = held
    return found


# =============================================================================
# a correctly narrowed account
# =============================================================================


def test_a_dml_only_account_is_reported_as_narrowed():
    grants = [
        "GRANT USAGE ON *.* TO `qj_user`@`localhost`",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON `quick_junction`.* TO `qj_user`@`localhost`",
    ]
    assert excess(grants) == {}


def test_usage_alone_is_not_a_finding():
    """Every account needs USAGE to connect at all."""
    assert excess(["GRANT USAGE ON *.* TO `qj_user`@`localhost`"]) == {}


# =============================================================================
# an account that was never narrowed — the condition in the field
# =============================================================================


def test_the_pre_m73_grant_shape_is_caught():
    """Verbatim from this machine's development installation."""
    grants = [
        "GRANT USAGE ON *.* TO `qj_user`@`127.0.0.1`",
        "GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, DROP, REFERENCES, INDEX, ALTER "
        "ON `quick_junction`.* TO `qj_user`@`127.0.0.1`",
    ]
    found = excess(grants)
    assert found["quick_junction.*"] == {"CREATE", "DROP", "REFERENCES", "INDEX", "ALTER"}


@pytest.mark.parametrize("privilege", ["CREATE", "DROP", "ALTER", "TRIGGER", "EXECUTE"])
def test_each_schema_ddl_privilege_alone_is_enough_to_fail(privilege):
    grants = [f"GRANT SELECT, {privilege} ON `quick_junction`.* TO `qj_user`@`localhost`"]
    assert excess(grants) == {"quick_junction.*": {privilege}}


def test_grant_option_is_a_finding_on_its_own():
    """An account that can grant can grant itself anything."""
    grants = ["GRANT SELECT, INSERT, UPDATE, DELETE ON `quick_junction`.* "
              "TO `qj_user`@`localhost` WITH GRANT OPTION"]
    assert excess(grants) == {"quick_junction.*": {"GRANT OPTION"}}


# =============================================================================
# ALL PRIVILEGES — where an imprecise tool would overstate
# =============================================================================


def test_all_privileges_on_one_schema_does_not_claim_server_wide_rights():
    """`GRANT ALL ON db.*` confers no SUPER, FILE, PROCESS, SHUTDOWN or
    CREATE USER — those exist only at `*.*`. Reporting them would be a
    false alarm about the most alarming privileges there are."""
    found = excess(["GRANT ALL PRIVILEGES ON `quick_junction_test`.* TO `qj_user`@`localhost`"])
    held = found["quick_junction_test.*"]

    assert "CREATE" in held and "DROP" in held        # it is still a finding
    for never in ("SUPER", "FILE", "PROCESS", "SHUTDOWN", "CREATE USER"):
        assert never not in held, f"{never} cannot come from a schema-scoped grant"


def test_all_privileges_on_the_whole_server_does_claim_them():
    found = excess(["GRANT ALL PRIVILEGES ON *.* TO `root`@`localhost`"])
    assert {"SUPER", "FILE", "CREATE USER"} <= found["*.*"]


# =============================================================================
# scope attribution — telling the operator the right database
# =============================================================================


def test_a_similarly_named_schema_is_not_confused_with_the_application_s():
    """`quick_junction_test` starts with `quick_junction`. A prefix match
    labelled the throwaway test database as the application's own and
    pointed the reader at the wrong one."""
    scopes = {scope for scope, _, _ in checker.parse_grants([
        "GRANT ALL PRIVILEGES ON `quick_junction_test`.* TO `qj_user`@`localhost`",
    ])}
    schema = "quick_junction"
    assert not any(s in (f"{schema}.*", schema) for s in scopes)


def test_backticks_are_stripped_from_the_scope():
    scopes = [scope for scope, _, _ in checker.parse_grants([
        "GRANT SELECT ON `quick_junction`.* TO `qj_user`@`localhost`"])]
    assert scopes == ["quick_junction.*"]


def test_an_unparseable_line_is_skipped_not_misread():
    assert checker.parse_grants(["REVOKE ALL ON *.* FROM `x`@`y`", "nonsense"]) == []


# =============================================================================
# it must not modify anything
# =============================================================================


def test_the_checker_sends_only_two_read_only_statements():
    """What the script *executes*, not what its text mentions.

    The checker has to *parse* `SHOW GRANTS` output, so the words GRANT and
    REVOKE legitimately appear in its regexes and constants; a raw text scan
    cannot tell parsing from executing. This walks the syntax tree instead:
    every SQL string handed to ``sa.text(...)`` must be one of two
    read-only statements, and nothing may reach the database any other way
    (no ``.execute`` of a non-``text`` argument, no ``exec_driver_sql``,
    no ``raw_connection``)."""
    import ast

    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    sql: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if name == "text":
            assert len(node.args) == 1 and isinstance(node.args[0], ast.Constant) \
                and isinstance(node.args[0].value, str), "sa.text() must take one literal string"
            sql.add(node.args[0].value.strip().upper())
        elif name == "execute":
            arg = node.args[0] if node.args else None
            assert isinstance(arg, ast.Call) and getattr(arg.func, "attr", "") == "text", \
                "every .execute() must be given an sa.text(<literal>) so it can be audited here"
        assert name not in {"exec_driver_sql", "raw_connection", "executemany", "executescript"}, \
            f"the checker reaches the database through {name}()"

    assert sql == {"SELECT CURRENT_USER()", "SHOW GRANTS FOR CURRENT_USER()"}, \
        f"the checker may send exactly two read-only statements; it can send {sorted(sql)}"
