"""User account and role.

Role is a constrained string, not a table: three fixed roles with no
per-role attributes do not earn a join. ``enum_column`` (see
app/models/enums.py) stores it as ``VARCHAR`` with a ``CHECK`` constraint,
so adding a role later is a plain column-constraint migration instead of an
``ALTER TYPE``.
"""

from __future__ import annotations

import enum
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class Role(str, enum.Enum):
    ADMIN = "admin"
    STAFF = "staff"
    CUSTOMER = "customer"
    # DC1 S1 (D-AUTH-01): the global account types for Owner and Manager. The
    # schema accepts them from migration 6c2d9e4f7a13; no code path writes them
    # yet, and the resolver still refuses them (AUTH-006, stage S2).
    OWNER = "owner"
    MANAGER = "manager"


class User(db.Model):
    __tablename__ = "users"

    __table_args__ = (
        # Exact-value role CHECK. The text is the one migration 6c2d9e4f7a13
        # writes. MySQL compares the value as bytes (a plain IN would follow the
        # column's case- and accent-insensitive collation); see role_check_sql in
        # app/models/organization.py.
        sa.CheckConstraint("role IN ('admin', 'staff', 'customer', 'owner', 'manager')",
                           name="ck_users_role").ddl_if(dialect="sqlite"),
        sa.CheckConstraint("CAST(role AS BINARY) IN ('admin', 'staff', 'customer', 'owner', 'manager')",
                           name="ck_users_role").ddl_if(dialect="mysql"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    # Case-sensitive as stored; uniqueness is compared on the lowercased
    # value the application always writes (see app/utils/security.py).
    username: Mapped[str] = mapped_column(sa.String(32), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(sa.String(255), unique=True, nullable=False)

    # Argon2id encoded hash (~100 chars); 255 leaves headroom for parameter
    # changes without a migration.
    password_hash: Mapped[str] = mapped_column(sa.String(255), nullable=False)

    role: Mapped[Role] = mapped_column(
        # VARCHAR(16) with no generated constraint: the dialect-specific CHECK is
        # declared in __table_args__ above (create_constraint=False avoids a
        # second, plain-IN constraint with the same name on MySQL).
        sa.Enum(Role, name="ck_users_role", native_enum=False, create_constraint=False, length=16,
                validate_strings=True, values_callable=lambda cls: [member.value for member in cls]),
        nullable=False,
        server_default=Role.CUSTOMER.value,
    )

    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.true())

    # Server-side session revocation (M09).
    #
    # Flask's session is a signed cookie with no server-side store, so
    # ``session.clear()`` on logout can only clear the *client's* copy -- a
    # cookie captured beforehand replayed successfully (see docs/SECURITY.md
    # §6). This counter is the server-side state that makes revocation real:
    # ``login_user`` copies the current value into the session, every request
    # compares the two, and ``logout_user`` increments it, so every session
    # issued before that logout stops validating.
    #
    # Deliberately a counter, not a token: nothing secret is stored here or
    # placed in the cookie, so there is no session secret to leak.
    session_version: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=sa.text("0")
    )

    # Admin approval for STAFF accounts. A staff account with this false
    # cannot sign in and holds no session (see get_current_user), so it has
    # no staff access -- and no customer access either. Meaningless for other
    # roles: by the approved eligibility policy (2026-11-14) an active ADMIN
    # is eligible whatever this says, and ``flask create-admin`` leaves it
    # false. Defaults false so an account can only become working staff
    # through an explicit admin action (app/routes/admin_staff.py).
    staff_approved: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, default=False, server_default=sa.false()
    )

    created_at: Mapped[datetime] = mapped_column(sa.DateTime, server_default=sa.func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime, server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False
    )

    @property
    def is_pending_staff(self) -> bool:
        return self.role == Role.STAFF and not self.staff_approved

    def __repr__(self) -> str:  # pragma: no cover - debug aid only
        return f"<User id={self.id} username={self.username!r} role={self.role.value}>"
