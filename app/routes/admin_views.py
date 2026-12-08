"""Read-only admin views (M15): payments & refunds, and the audit log.

ADMIN only (``require_role``); GET only -- nothing here changes state.
Refunds are still made on the order page (``/staff/orders/<id>``), through
the staff order routes. The audit view renders stored metadata as escaped
text; ``record_event`` already refuses secret-bearing keys, so no credential
can appear here.

M7.5.3: this list reads ``payment_ledger_entries`` (the source of truth for
every payment recorded since the cutover -- see
app/services/payment_ledger.py), not the legacy ``payments`` table, which
stops receiving new rows once the route is cut over. A refund entry does
not carry its own method or its reason on the payment row the way the
legacy schema did (a payment can have more than one refund, each with its
own reason), so refund reasons are looked up separately below and shown as
the most recent one per payment.
"""

from __future__ import annotations

from decimal import Decimal

import sqlalchemy as sa
from flask import Blueprint, render_template, request
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.order import Order
from app.models.payment import PaymentMethod
from app.models.payment_ledger import LedgerEntryType, PaymentLedgerEntry
from app.models.user import Role, User
from app.utils.paging import coerce_page, paged
from app.utils.permissions import Permission, permission_required

admin_views_bp = Blueprint("admin_views", __name__, url_prefix="/admin")

PAGE_SIZE = 200


@admin_views_bp.get("/payments")
@permission_required(Permission.PAYMENTS_VIEW)
def payments():
    # ADMIN-017: paged, so every payment is reachable -- the old
    # ``.limit(PAGE_SIZE)`` silently hid everything older than the newest
    # 200, which is where STATUS known issue #12 came from.
    method = request.args.get("method", "")
    method = method if method in {m.value for m in PaymentMethod} else ""   # allow-list
    query = (
        db.session.query(PaymentLedgerEntry)
        .filter(PaymentLedgerEntry.entry_type == LedgerEntryType.PAYMENT)
        .options(selectinload(PaymentLedgerEntry.order).selectinload(Order.table),
                 # _payment_badge.html falls back to order.payment for a
                 # fully-refunded row's own badge; eager-load it so that
                 # does not become one extra query per row.
                 selectinload(PaymentLedgerEntry.order).selectinload(Order.payment))
    )
    if method:
        query = query.filter(PaymentLedgerEntry.method == PaymentMethod(method))
    page = paged(
        query.order_by(PaymentLedgerEntry.created_at.desc(), PaymentLedgerEntry.id.desc()),
        coerce_page(request.args.get("page")), PAGE_SIZE, {"method": method},
    )
    rows = page.rows
    payment_ids = [p.id for p in rows]
    refund_reasons: dict[int, str | None] = {}
    if payment_ids:
        refund_rows = (
            db.session.query(PaymentLedgerEntry)
            .filter(PaymentLedgerEntry.entry_type == LedgerEntryType.REFUND,
                     PaymentLedgerEntry.reversed_entry_id.in_(payment_ids))
            .order_by(PaymentLedgerEntry.created_at.asc())
            .all()
        )
        for r in refund_rows:
            refund_reasons[r.reversed_entry_id] = r.reason  # ascending order -- last write is the most recent
    staff = {u.id: u.username for u in db.session.query(User).filter(User.id.in_({p.recorded_by_id for p in rows}))}
    # The totals are for *all* matching rows, not just this page: a figure
    # that changed as an admin paged would be worse than no figure.
    totals = db.session.execute(
        sa.select(sa.func.coalesce(sa.func.sum(PaymentLedgerEntry.amount), 0),
                  sa.func.coalesce(sa.func.sum(PaymentLedgerEntry.refunded_amount), 0))
        .where(PaymentLedgerEntry.entry_type == LedgerEntryType.PAYMENT,
               *( [PaymentLedgerEntry.method == PaymentMethod(method)] if method else [] ))
    ).one()
    return render_template(
        "admin/payments.html",
        payments=rows,
        page=page,
        methods=sorted(m.value for m in PaymentMethod),
        selected_method=method,
        staff=staff,
        refund_reasons=refund_reasons,
        collected=Decimal(str(totals[0] or "0.00")),
        refunded=Decimal(str(totals[1] or "0.00")),
    )


@admin_views_bp.get("/audit")
@permission_required(Permission.AUDIT_VIEW)
def audit():
    raw = request.args.get("event", "")
    event = raw if raw in {e.value for e in AuditEvent} else ""  # allow-list, never raw SQL
    query = db.session.query(AuditLog)
    if event:
        query = query.filter(AuditLog.event_type == AuditEvent(event))
    # ADMIN-017: paged -- the audit trail is the one list that must never
    # be partly unreachable (STATUS known issue #39).
    page = paged(query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()),
                 coerce_page(request.args.get("page")), PAGE_SIZE, {"event": event})
    rows = page.rows
    users = {u.id: u.username for u in db.session.query(User).filter(User.id.in_({r.user_id for r in rows if r.user_id}))}
    return render_template("admin/audit.html", rows=rows, page=page, users=users,
                           events=sorted(e.value for e in AuditEvent), selected=event)
