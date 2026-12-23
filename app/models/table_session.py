"""A QR guest's ordering session at one table.

Created when a phone scans a table's QR code (app/services/table_qr.py). The
phone keeps the session secret in a cookie; this row keeps only its SHA-256,
so a database read cannot be turned into someone's session. Each session
sees its own orders and bill and nothing else. Sessions expire; they are
never deleted, because orders reference them.
"""

from __future__ import annotations

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db


class TableSession(db.Model):
    __tablename__ = "table_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    table_id: Mapped[int] = mapped_column(
        sa.ForeignKey("restaurant_tables.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(sa.String(64), unique=True, nullable=False)
    # The guest's cart before ordering: {"<menu item id>": quantity}. Server-side,
    # so it survives refreshes and is never shared with another session.
    cart_json: Mapped[str | None] = mapped_column(sa.Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime, server_default=sa.func.now(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)
    # Set when the table goes to its next party and this session's orders were
    # completed and paid (app/services/tables.py): the visit is over. Its bill
    # stays readable until ``expires_at``; ordering does not.
    revoked_at: Mapped[datetime | None] = mapped_column(sa.DateTime, nullable=True)

    table: Mapped["RestaurantTable"] = relationship()  # noqa: F821
