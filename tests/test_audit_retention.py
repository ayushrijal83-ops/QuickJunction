"""Audit-log retention (STATUS known issue #8, PRODUCTION_READINESS S9).

Deleting an audit row destroys evidence, so nearly every test here is about
a refusal rather than a deletion: that nothing happens by default, that a
too-short period is rejected however it is asked for, that security events
outlive operational ones, that a large run stops rather than grinding, and
that no deletion can happen without the row explaining it.
"""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from flask import g

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.services.audit_retention import (
    BATCH_SIZE,
    DEFAULT_RETENTION_DAYS,
    DEFAULT_SECURITY_RETENTION_DAYS,
    MAX_ROWS_PER_RUN,
    MINIMUM_RETENTION_DAYS,
    RetentionError,
    _security_events,
    apply_retention,
    plan,
)
from app.utils.clock import db_now
from app.utils.permissions import PermissionDenied
from tests.authz_baseline_world import build_world, sign_in


@pytest.fixture
def w(db):
    return build_world()


def _row(event, age_days, success=True):
    entry = AuditLog(event_type=event, success=success, user_id=None)
    _db.session.add(entry)
    _db.session.flush()
    entry.created_at = db_now() - timedelta(days=age_days)
    _db.session.commit()
    return entry


def _count(event=None):
    query = _db.session.query(AuditLog)
    if event is not None:
        query = query.filter_by(event_type=event)
    return query.count()


def _refused(field=None):
    class _Ctx:
        def __enter__(self):
            self._cm = pytest.raises(RetentionError)
            self.exc = self._cm.__enter__()
            return self

        def __exit__(self, *args):
            result = self._cm.__exit__(*args)
            if field:
                assert field in self.exc.value.errors, self.exc.value.errors
            return result
    return _Ctx()


# --- the event classification ----------------------------------------------------------


def test_security_events_are_derived_from_the_enum_not_a_hand_list(w):
    """A hand-maintained list silently stops protecting the newest events;
    this is derived, so a security event added later is covered."""
    security = _security_events()
    for event in (AuditEvent.LOGIN_FAILURE, AuditEvent.PASSWORD_CHANGED,
                  AuditEvent.WORKFORCE_ROLE_CHANGED, AuditEvent.LEDGER_CORRECTION_RECORDED):
        assert event in security, event


def test_money_and_permission_events_count_as_security(w):
    security = _security_events()
    assert AuditEvent.LEDGER_ADJUSTMENT_RECORDED in security
    assert AuditEvent.AUDIT_RETENTION_APPLIED in security      # its own deletions, too


def test_ordinary_operational_events_are_not_security(w):
    security = _security_events()
    assert AuditEvent.ORDER_NOTES_CHANGED not in security
    assert AuditEvent.MENU_TEMPLATE_CHANGED not in security


# --- nothing happens by default --------------------------------------------------------


def test_planning_writes_nothing(w):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 900)
    before = _count()
    for _ in range(3):
        plan()
    assert _count() == before


def test_a_fresh_installation_has_nothing_to_remove(w):
    result = plan()
    assert result.total == 0
    assert result.applied is False


def test_a_recent_row_is_never_touched(w):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 5)
    assert plan().total == 0


def test_the_default_periods_are_what_the_module_declares(w):
    now = db_now()
    result = plan()
    assert (now - result.cutoff).days == pytest.approx(DEFAULT_RETENTION_DAYS, abs=1)
    assert (now - result.security_cutoff).days == pytest.approx(
        DEFAULT_SECURITY_RETENTION_DAYS, abs=1)


# --- the floor on the period -----------------------------------------------------------


@pytest.mark.parametrize("days", [0, 1, 30, 89, -5])
def test_a_period_shorter_than_the_floor_is_refused(w, days):
    """An accidental --days 1 must not be able to empty the table."""
    with _refused("days"):
        plan(days=days)
    assert MINIMUM_RETENTION_DAYS == 90


@pytest.mark.parametrize("raw", ["", None])
def test_an_absent_period_uses_the_default_rather_than_zero(w, raw):
    assert plan(days=raw).cutoff is not None


@pytest.mark.parametrize("raw", ["ninety", "90.5", "1e3", []])
def test_a_non_numeric_period_is_refused(w, raw):
    with _refused("days"):
        plan(days=raw)


def test_security_events_cannot_be_kept_for_less_than_operational_ones(w):
    """They are what an investigation reaches for; keeping them for less
    time than a menu edit would be the wrong way round."""
    with _refused("security_days"):
        plan(days=365, security_days=180)


def test_equal_periods_are_allowed(w):
    assert plan(days=365, security_days=365).total == 0


# --- what gets removed -----------------------------------------------------------------


def test_an_old_operational_row_is_removed(w):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    assert plan().operational_removed == 1

    result = apply_retention(actor=None)
    assert result.applied is True
    assert result.operational_removed == 1
    assert _count(AuditEvent.ORDER_NOTES_CHANGED) == 0


def test_an_old_security_row_outlives_the_operational_period(w):
    """400 days is past the operational cut-off but well inside the
    security one, which is the whole point of having two."""
    _row(AuditEvent.LOGIN_FAILURE, 400)
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)

    result = plan()
    assert result.operational_removed == 1
    assert result.security_removed == 0

    apply_retention(actor=None)
    assert _count(AuditEvent.LOGIN_FAILURE) == 1
    assert _count(AuditEvent.ORDER_NOTES_CHANGED) == 0


def test_a_security_row_past_its_own_period_is_removed(w):
    _row(AuditEvent.LOGIN_FAILURE, 800)
    assert plan().security_removed == 1
    apply_retention(actor=None)
    assert _count(AuditEvent.LOGIN_FAILURE) == 0


def test_the_plan_breaks_the_count_down_by_event(w):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    _row(AuditEvent.ORDER_NOTES_CHANGED, 500)
    _row(AuditEvent.MENU_TEMPLATE_CHANGED, 400)

    by_event = plan().by_event
    assert by_event[AuditEvent.ORDER_NOTES_CHANGED.value] == 2
    assert by_event[AuditEvent.MENU_TEMPLATE_CHANGED.value] == 1


def test_a_longer_period_removes_less(w):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    assert plan(days=365).total == 1
    assert plan(days=500).total == 0


# --- the deletion explains itself ------------------------------------------------------


def test_the_deletion_is_recorded_in_the_log_it_trimmed(w):
    """So the gap explains itself rather than looking like tampering."""
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    apply_retention(actor=None)

    rows = _db.session.query(AuditLog).filter_by(
        event_type=AuditEvent.AUDIT_RETENTION_APPLIED).all()
    assert len(rows) == 1
    recorded = json.loads(rows[0].metadata_json)
    assert recorded["removed"] == 1
    assert recorded["operational"] == 1
    assert "cutoff" in recorded and "security_cutoff" in recorded
    assert recorded["by_event"][AuditEvent.ORDER_NOTES_CHANGED.value] == 1


def test_the_operator_is_recorded(w):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    apply_retention(actor=w.accounts["admin"])
    row = _db.session.query(AuditLog).filter_by(
        event_type=AuditEvent.AUDIT_RETENTION_APPLIED).one()
    assert row.user_id == w.accounts["admin"].id


def test_nothing_is_recorded_when_nothing_was_removed(w):
    """An empty run should not add a row saying it removed nothing -- that
    would grow the table this exists to shrink."""
    result = apply_retention(actor=None)
    assert result.total == 0
    assert _count(AuditEvent.AUDIT_RETENTION_APPLIED) == 0


def test_the_retention_row_itself_survives_the_run_that_wrote_it(w):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    apply_retention(actor=None)
    assert _count(AuditEvent.AUDIT_RETENTION_APPLIED) == 1
    # A second run now has nothing to do and must not delete the record of
    # the first.
    apply_retention(actor=None)
    assert _count(AuditEvent.AUDIT_RETENTION_APPLIED) == 1


# --- bounds ----------------------------------------------------------------------------


def test_a_large_run_is_refused_rather_than_grinding(w, monkeypatch):
    """An operator should see the scale before agreeing to it."""
    import app.services.audit_retention as module

    monkeypatch.setattr(module, "MAX_ROWS_PER_RUN", 2)
    for _ in range(3):
        _row(AuditEvent.ORDER_NOTES_CHANGED, 400)

    assert plan().capped is True
    with _refused("days"):
        apply_retention(actor=None)
    assert _count(AuditEvent.ORDER_NOTES_CHANGED) == 3        # nothing was deleted


def test_deletion_happens_in_batches(w, monkeypatch):
    """A first run on an old installation must not hold one long lock on a
    table every other write touches."""
    import app.services.audit_retention as module

    monkeypatch.setattr(module, "BATCH_SIZE", 2)
    for _ in range(5):
        _row(AuditEvent.ORDER_NOTES_CHANGED, 400)

    result = apply_retention(actor=None)
    assert result.total == 5
    assert _count(AuditEvent.ORDER_NOTES_CHANGED) == 0
    assert BATCH_SIZE == 1000                                 # the real default


def test_the_safety_ceiling_is_a_real_number(w):
    assert MAX_ROWS_PER_RUN >= 1000


# --- authorization ---------------------------------------------------------------------


def test_it_needs_the_audit_capability(w):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    for actor in (w.accounts["staff"], w.accounts["customer"]):
        with pytest.raises(PermissionDenied):
            apply_retention(actor=actor)
    assert _count(AuditEvent.ORDER_NOTES_CHANGED) == 1


def test_an_admin_may_run_it(w):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    assert apply_retention(actor=w.accounts["admin"]).total == 1


def test_it_is_not_reachable_from_any_route(w, app):
    """Deliberately command-line only: nothing on the web should be able to
    delete audit rows, however authorized."""
    rules = [str(r) for r in app.url_map.iter_rules()]
    assert not any("retention" in rule for rule in rules)


def test_no_scheduler_runs_it(w):
    """It runs when an operator runs it, and at no other time. Asserted by
    grep, because a startup hook added later would be invisible here."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "app"
    callers = [p.relative_to(root).as_posix() for p in root.rglob("*.py")
               if "apply_retention" in p.read_text(encoding="utf-8")]
    assert sorted(callers) == ["cli.py", "services/audit_retention.py"]


# --- the command line ------------------------------------------------------------------


def test_the_cli_is_a_dry_run_by_default(w, app):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    result = app.test_cli_runner().invoke(args=["audit", "retention"])

    assert result.exit_code == 0, result.output
    assert "would be removed" in result.output
    assert "dry run" in result.output
    assert _count(AuditEvent.ORDER_NOTES_CHANGED) == 1       # nothing deleted


def test_the_cli_tells_the_operator_to_back_up_first(w, app):
    """There is no archive step, so a backup is the only way back."""
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    result = app.test_cli_runner().invoke(args=["audit", "retention"])
    assert "backup" in result.output.lower()


def test_the_cli_deletes_only_with_apply(w, app):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    result = app.test_cli_runner().invoke(args=["audit", "retention", "--apply"])

    assert result.exit_code == 0, result.output
    assert "Removed 1" in result.output
    assert _count(AuditEvent.ORDER_NOTES_CHANGED) == 0


def test_the_cli_refuses_a_short_period(w, app):
    result = app.test_cli_runner().invoke(args=["audit", "retention", "--days", "10"])
    assert result.exit_code != 0
    assert "cannot be shorter" in result.output


def test_the_cli_reports_an_empty_run_clearly(w, app):
    result = app.test_cli_runner().invoke(args=["audit", "retention"])
    assert "Nothing to remove" in result.output


def test_the_cli_records_a_named_operator(w, app):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    app.test_cli_runner().invoke(
        args=["audit", "retention", "--apply", "--operator", w.accounts["admin"].username])
    row = _db.session.query(AuditLog).filter_by(
        event_type=AuditEvent.AUDIT_RETENTION_APPLIED).one()
    assert row.user_id == w.accounts["admin"].id


def test_the_cli_rejects_an_unknown_operator(w, app):
    _row(AuditEvent.ORDER_NOTES_CHANGED, 400)
    result = app.test_cli_runner().invoke(
        args=["audit", "retention", "--apply", "--operator", "nobody"])
    assert result.exit_code != 0
    assert _count(AuditEvent.ORDER_NOTES_CHANGED) == 1
