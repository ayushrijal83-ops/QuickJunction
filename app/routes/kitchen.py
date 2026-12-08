"""Kitchen screen (M14). STAFF and ADMIN only; read-only here -- its buttons
post to the existing ``/staff/orders/<id>/status`` route (CSRF, workflow
allow-list, atomic transition, audit) with ``return_to=kitchen``.

Privacy: the kitchen sees what it cooks (items, quantities, table/source,
timings), never who ordered it -- no username, email or other customer data.
"""

from __future__ import annotations

from flask import Blueprint, render_template

from app.models.user import Role
from app.routes.forms import OrderStatusForm
from app.models.order import OrderStatus
from app.services.kitchen import KITCHEN_COLUMNS, KITCHEN_NEXT, minutes, queue, stats

from app.utils.permissions import Permission, permission_required
from app.utils.clock import db_now

kitchen_bp = Blueprint("kitchen", __name__, url_prefix="/staff/kitchen")


@kitchen_bp.get("")
@permission_required(Permission.ORDERS_VIEW)
def board():
    now = db_now()
    columns = queue()
    # KITCHEN-004: orders that have arrived and nobody has confirmed yet,
    # and how long the oldest has waited -- what the alert announces.
    waiting_orders = columns[OrderStatus.PENDING]
    return render_template(
        "kitchen/board.html",
        waiting=len(waiting_orders),
        oldest_wait=minutes(now - waiting_orders[0].created_at) if waiting_orders else None,
        columns=columns,
        column_order=KITCHEN_COLUMNS,
        next_status=KITCHEN_NEXT,
        stats=stats(columns, now.date()),
        now=now,
        minutes=minutes,
        form=OrderStatusForm(),
    )
