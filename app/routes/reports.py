"""Sales dashboard and statements -- ADMIN only.

Read-only: every figure is derived on request from ``orders`` by
``app/services/sales.py``. GET with query-string filters, so a statement is
bookmarkable (``/admin/reports?month=2026-09``).
"""

from __future__ import annotations

from flask import Blueprint, flash, render_template, request

from app.models.restaurant_table import TableStatus
from app.models.user import Role
from app.services.sales import (
    PRESETS,
    LATE_PREPARATION_MINUTES,
    ReportRangeError,
    build_operations_report,
    build_report,
    db_today,
    resolve_range,
    totals_for,
)
from app.services.inventory import build_inventory_report
from app.services.tables import list_tables

from app.utils.permissions import Permission, permission_required

reports_bp = Blueprint("reports", __name__, url_prefix="/admin/reports")


@reports_bp.get("")
@permission_required(Permission.REPORTS_VIEW)
def sales():
    args = request.args
    try:
        start, end, label = resolve_range(args.get("range"), args.get("start"), args.get("end"), args.get("month"))
    except ReportRangeError as exc:
        for messages in exc.errors.values():
            for message in messages:
                flash(message, "error")
        start, end, label = resolve_range("month")

    today = db_today()
    tables = list_tables()
    return render_template(
        "reports/sales.html",
        report=build_report(start, end, label),
        today_totals=totals_for(today, today),
        month_totals=totals_for(today.replace(day=1), today),
        table_counts={status: sum(t.status == status for t in tables) for status in TableStatus},
        presets=PRESETS,
        selected=args.get("range") or ("" if args.get("month") else "month"),
        args=args,
    )


@reports_bp.get("/operations")
@permission_required(Permission.REPORTS_VIEW)
def operations():
    """ADMIN-013: how service went, as distinct from what it took.

    Three reports, each built only from rows the application already
    writes: preparation times (from the kitchen timestamps KITCHEN-002
    stamps), table turnover over completed orders, and reservation
    outcomes. Nothing is estimated or modelled -- a quiet period reports
    zero rather than a guess -- so every figure here can be traced to rows
    an admin could count by hand.

    Same range controls as the sales statement, so the two are directly
    comparable and a link between them keeps the period.
    """
    args = request.args
    try:
        start, end, label = resolve_range(args.get("range"), args.get("start"), args.get("end"), args.get("month"))
    except ReportRangeError as exc:
        for messages in exc.errors.values():
            for message in messages:
                flash(message, "error")
        start, end, label = resolve_range("month")

    return render_template(
        "reports/operations.html",
        report=build_operations_report(start, end, label),
        late_after=LATE_PREPARATION_MINUTES,
        presets=PRESETS,
        selected=args.get("range") or ("" if args.get("month") else "month"),
        args=args,
    )


@reports_bp.get("/inventory")
@permission_required(Permission.REPORTS_VIEW)
def inventory():
    """INV-006: what the kitchen consumed, wasted, bought and corrected over
    a period, and where stock stands now.

    **Quantities only, no money.** Valuing stock needs a costing method
    (D-INV-01, undecided) and per-purchase prices the application does not
    record (known issue #36, ingredient costs — excluded scope). Every
    figure here is a sum of `stock_movements` rows the application already
    writes, so an owner could reconcile any line by hand.
    """
    args = request.args
    try:
        start, end, label = resolve_range(args.get("range"), args.get("start"), args.get("end"), args.get("month"))
    except ReportRangeError as exc:
        for messages in exc.errors.values():
            for message in messages:
                flash(message, "error")
        start, end, label = resolve_range("month")

    return render_template(
        "reports/inventory.html",
        report=build_inventory_report(start, end, label),
        presets=PRESETS,
        selected=args.get("range") or ("" if args.get("month") else "month"),
        args=args,
    )
