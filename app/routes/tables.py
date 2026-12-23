"""Restaurant tables: the staff floor board and admin table management.

STAFF and ADMIN may view the board and move a table through its status
allow-list (seating, cleaning, ...). Only ADMIN may create or rename tables or
change their capacity. Every role check is ``require_role`` on the server;
state changes are POST + CSRF (app-wide ``CSRFProtect``) and audited.
"""

from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.extensions import db
from app.models.audit_log import AuditEvent
from app.models.restaurant_table import RestaurantTable, TableStatus
from app.models.user import Role
from app.routes.forms import CSRFOnlyForm, TableForm, TableStatusForm
from app.services.audit import record_event
from app.services.tables import (
    ALLOWED_TABLE_TRANSITIONS,
    TableError,
    active_orders_by_table,
    change_table_status,
    create_table,
    list_tables,
    update_table,
)
from app.utils.authorization import get_current_user
from app.utils.headers import set_download_name
from app.utils.permissions import Permission, permission_required
from app.utils.request_meta import client_ip, user_agent

tables_bp = Blueprint("tables", __name__)


def _audit(event: AuditEvent, metadata: dict):
    """Called by the service inside its transaction, so the row commits with
    the change (app/services/audit.py::commit_with)."""
    return record_event(event, success=True, user_id=get_current_user().id, ip_address=client_ip(),
                        user_agent=user_agent(), metadata=metadata)


def _get_table(table_id: int) -> RestaurantTable:
    table = db.session.get(RestaurantTable, table_id)
    if table is None:
        abort(404)
    return table


def _flash_errors(exc: TableError) -> None:
    for messages in exc.errors.values():
        for message in messages:
            flash(message, "error")


@tables_bp.get("/staff/tables")
@permission_required(Permission.TABLES_OPERATE)
def board():
    tables = list_tables()
    counts = {status: sum(t.status == status for t in tables) for status in TableStatus}
    return render_template(
        "tables/board.html",
        tables=tables,
        counts=counts,
        active_orders=active_orders_by_table(),
        transitions=ALLOWED_TABLE_TRANSITIONS,
        form=TableStatusForm(),
    )


@tables_bp.post("/staff/tables/<int:table_id>/status")
@permission_required(Permission.TABLES_OPERATE)
def set_status(table_id: int):
    table = _get_table(table_id)
    form = TableStatusForm()
    if not form.validate_on_submit():
        flash("Could not update the table.", "error")
        return redirect(url_for("tables.board"))
    try:
        change_table_status(table, form.status.data, actor=get_current_user(), audit=lambda previous: _audit(
            AuditEvent.TABLE_STATUS_CHANGED, {"table_id": table.id, "from": previous.value, "to": table.status.value}))
    except TableError as exc:
        _flash_errors(exc)
        return redirect(url_for("tables.board"))
    flash(f"{table.name} is now {table.status.value.replace('_', ' ')}.", "success")
    return redirect(url_for("tables.board"))


@tables_bp.route("/admin/tables/new", methods=["GET", "POST"])
@permission_required(Permission.TABLES_MANAGE)
def new():
    form = TableForm()
    if form.validate_on_submit():
        try:
            table = create_table(form.name.data, form.capacity.data,
                                 actor=get_current_user(), audit=lambda t: _audit(AuditEvent.TABLE_CREATED, {"table_id": t.id}))
        except TableError as exc:
            _flash_errors(exc)
        else:
            flash(f"{table.name} added.", "success")
            return redirect(url_for("tables.board"))
    return render_template("tables/form.html", form=form, table=None)


@tables_bp.route("/admin/tables/<int:table_id>/edit", methods=["GET", "POST"])
@permission_required(Permission.TABLES_MANAGE)
def edit(table_id: int):
    table = _get_table(table_id)
    form = TableForm(obj=table)
    if form.validate_on_submit():
        try:
            update_table(table, form.name.data, form.capacity.data,
                         actor=get_current_user(), audit=lambda t: _audit(AuditEvent.TABLE_UPDATED, {"table_id": t.id}))
        except TableError as exc:
            db.session.refresh(table)
            _flash_errors(exc)
        else:
            flash(f"{table.name} updated.", "success")
            return redirect(url_for("tables.board"))
    return render_template("tables/form.html", form=form, table=table)


# --- QR table ordering: codes and settings ------------------------------------------------------
# Tables' QR codes are managed with tables.manage (Owner, Admin, Manager); whether
# guests may order at all is an operating setting (settings.pricing.manage).

@tables_bp.get("/admin/tables/qr")
@permission_required(Permission.TABLES_MANAGE)
def qr_codes():
    from app.services import table_qr

    return render_template("tables/qr_list.html", tables=list_tables(), base_url=table_qr.base_url(),
                           settings=table_qr.settings(), qr_url=table_qr.qr_url)


@tables_bp.get("/admin/tables/<int:table_id>/qr")
@permission_required(Permission.TABLES_MANAGE)
def qr_preview(table_id: int):
    from app.services import table_qr

    table = _get_table(table_id)
    if not table.qr_token:
        abort(404)
    return render_template("tables/qr_preview.html", table=table, url=table_qr.qr_url(table))


def _qr_download(table_id: int, kind: str):
    from flask import Response

    from app.services import table_qr

    table = _get_table(table_id)
    if not table.qr_token:
        abort(404)
    body, mimetype = (table_qr.qr_png(table), "image/png") if kind == "png" else (table_qr.qr_pdf([table]),
                                                                                    "application/pdf")
    response = Response(body, mimetype=mimetype)
    if request.args.get("download"):
        set_download_name(response, f"table-{table.name}-qr.{kind}")
    response.headers["Cache-Control"] = "no-store"
    return response


@tables_bp.get("/admin/tables/<int:table_id>/qr.png")
@permission_required(Permission.TABLES_MANAGE)
def qr_png(table_id: int):
    return _qr_download(table_id, "png")


@tables_bp.get("/admin/tables/<int:table_id>/qr.pdf")
@permission_required(Permission.TABLES_MANAGE)
def qr_pdf(table_id: int):
    return _qr_download(table_id, "pdf")


@tables_bp.get("/admin/tables/qr.pdf")
@permission_required(Permission.TABLES_MANAGE)
def qr_pdf_all():
    from flask import Response

    from app.services import table_qr

    tables = [t for t in list_tables() if t.qr_token and t.qr_active]
    if not tables:
        flash("No active table QR codes to print.", "error")
        return redirect(url_for("tables.qr_codes"))
    response = Response(table_qr.qr_pdf(tables), mimetype="application/pdf")
    response.headers["Content-Disposition"] = 'attachment; filename="table-qr-codes.pdf"'
    response.headers["Cache-Control"] = "no-store"
    return response


@tables_bp.post("/admin/tables/qr/generate")
@permission_required(Permission.TABLES_MANAGE)
def qr_generate():
    from app.services import table_qr

    if CSRFOnlyForm().validate_on_submit():
        count = table_qr.generate_missing(get_current_user(), ip_address=client_ip())
        flash(f"Created QR codes for {count} table(s)." if count else "Every table already has a QR code.",
              "success")
    return redirect(url_for("tables.qr_codes"))


@tables_bp.post("/admin/tables/<int:table_id>/qr/regenerate")
@permission_required(Permission.TABLES_MANAGE)
def qr_regenerate(table_id: int):
    from app.services import table_qr

    table = _get_table(table_id)
    if CSRFOnlyForm().validate_on_submit():
        table_qr.regenerate(table, get_current_user(), ip_address=client_ip())
        flash(f"New QR code for {table.name}. Printed copies of the old one no longer work.", "success")
    return redirect(url_for("tables.qr_codes"))


@tables_bp.post("/admin/tables/<int:table_id>/qr/active")
@permission_required(Permission.TABLES_MANAGE)
def qr_set_active(table_id: int):
    from app.services import table_qr

    table = _get_table(table_id)
    if CSRFOnlyForm().validate_on_submit():
        active = request.form.get("active") == "1"
        table_qr.set_active(table, active, get_current_user(), ip_address=client_ip())
        flash(f"QR code for {table.name} {'switched on' if active else 'switched off'}.", "success")
    return redirect(url_for("tables.qr_codes"))


@tables_bp.post("/admin/tables/qr/settings")
@permission_required(Permission.SETTINGS_PRICING_MANAGE)
def qr_settings():
    from app.services import table_qr

    if CSRFOnlyForm().validate_on_submit():
        changed = table_qr.update_settings(get_current_user(), {flag: request.form.get(flag) == "1"
                                                               for flag in table_qr.QR_FLAGS},
                                           ip_address=client_ip())
        flash("QR ordering settings saved." if changed else "Nothing changed.", "success")
    return redirect(url_for("tables.qr_codes"))
