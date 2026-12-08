"""Security audit trail.

Append-only, and deliberately narrow: an identifier, an outcome, and enough
network/context detail to investigate abuse. No credential, token, or
request body is ever eligible for a column here -- see
``app/services/audit.py``, the only writer.

Retention: not enforced in code yet. Treat these rows as sensitive
(source IPs + login activity) with a defined retention window (90 days is a
reasonable starting point) and access restricted to operators -- see
docs/SECURITY.md.
"""

from __future__ import annotations

import enum
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db
from app.models.enums import enum_column


class AuditEvent(str, enum.Enum):
    REGISTER_SUCCESS = "register_success"
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    LOGIN_RATE_LIMITED = "login_rate_limited"
    LOGOUT = "logout"

    # Admin menu-management actions. user_id is the acting admin, not a
    # subject account; the affected category/menu item id lives in
    # metadata_json (see app/services/menu.py).
    CATEGORY_CREATED = "category_created"
    CATEGORY_UPDATED = "category_updated"
    CATEGORY_DEACTIVATED = "category_deactivated"
    MENU_ITEM_CREATED = "menu_item_created"
    MENU_ITEM_UPDATED = "menu_item_updated"
    MENU_ITEM_AVAILABILITY_CHANGED = "menu_item_availability_changed"
    INGREDIENT_CHANGED = "ingredient_changed"

    # Checkout. user_id is the customer placing the order; the order id and
    # total live in metadata_json (see app/services/orders.py).
    ORDER_CREATED = "order_created"
    ORDER_CREATION_FAILED = "order_creation_failed"

    # Order status changes. user_id is the acting account -- staff/admin for
    # the kitchen workflow, or the customer for a self-service cancellation;
    # metadata_json carries the order id, from/to statuses and an "actor"
    # role (see app/routes/staff_orders.py, app/routes/orders.py).
    ORDER_STATUS_CHANGED = "order_status_changed"
    ORDER_STATUS_CHANGE_REJECTED = "order_status_change_rejected"

    # Staff approval. STAFF_REGISTERED's user_id is the new (pending) account;
    # for approve/revoke user_id is the acting admin and the subject staff id
    # lives in metadata_json (see app/routes/admin_staff.py).
    STAFF_REGISTERED = "staff_registered"
    STAFF_APPROVED = "staff_approved"
    STAFF_APPROVAL_REVOKED = "staff_approval_revoked"

    # Restaurant tables. user_id is the acting staff/admin member; the table
    # id (and from/to status) live in metadata_json (see app/routes/tables.py).
    TABLE_CREATED = "table_created"
    TABLE_UPDATED = "table_updated"
    TABLE_STATUS_CHANGED = "table_status_changed"

    # Reservations. user_id is the acting account (the booking customer, or
    # the staff/admin member changing its status); reservation/table ids,
    # from/to status and the actor's role live in metadata_json.
    RESERVATION_CREATED = "reservation_created"
    RESERVATION_STATUS_CHANGED = "reservation_status_changed"

    # Payments. user_id is the acting staff/admin member; order/payment ids,
    # method and amounts (as strings) live in metadata_json.
    PAYMENT_RECORDED = "payment_recorded"
    PAYMENT_REFUNDED = "payment_refunded"

    # Pricing (M12). user_id is the acting staff/admin member; the order id
    # and discount figures, or the old/new settings, live in metadata_json.
    ORDER_DISCOUNT_APPLIED = "order_discount_applied"
    PRICING_SETTINGS_CHANGED = "pricing_settings_changed"

    # Inventory (M13). user_id is the acting staff/admin member. Automatic
    # sale deductions are not audited separately: each is a stock_movements
    # row carrying its order id, and the order completion itself is audited.
    STOCK_ITEM_SAVED = "stock_item_saved"
    STOCK_MOVEMENT_RECORDED = "stock_movement_recorded"
    RECIPE_UPDATED = "recipe_updated"

    # Admin bootstrap (M1, ``flask create-admin``). user_id is the new admin;
    # there is no acting account -- the operator is whoever has a shell on
    # the server -- so metadata only records the source.
    ADMIN_CREATED = "admin_created"

    # Account security (M4). user_id is the acting account: the user for a
    # self-service change or a code redemption, the admin for an invitation,
    # reset or (de)activation, with the subject account's id in
    # metadata_json as "target_user_id". No password, hash or code is ever
    # recorded -- not even a prefix.
    PASSWORD_CHANGED = "password_changed"
    PASSWORD_RESET_ISSUED = "password_reset_issued"
    PASSWORD_RESET = "password_reset"
    STAFF_INVITED = "staff_invited"
    STAFF_INVITATION_ACCEPTED = "staff_invitation_accepted"
    ACCOUNT_TOKEN_REJECTED = "account_token_rejected"
    ACCOUNT_DEACTIVATED = "account_deactivated"
    ACCOUNT_ACTIVATED = "account_activated"

    # Restaurant identity (M5). user_id is the admin; metadata_json holds
    # {"changed": {field: {"from": old, "to": new}}} for the fields that
    # changed -- business contact details only, nothing secret.
    RESTAURANT_PROFILE_CHANGED = "restaurant_profile_changed"

    # Organization membership and branch assignment (O2). user_id is the
    # acting admin, or NULL for a command-line path with no acting account
    # (flask create-admin, scripts/seed_demo.py); membership/assignment ids,
    # the subject account ("target_user_id") and organization/branch ids live
    # in metadata_json. These record membership only -- they grant nothing.
    MEMBERSHIP_CREATED = "membership_created"
    MEMBERSHIP_REVOKED = "membership_revoked"
    MEMBERSHIP_REINSTATED = "membership_reinstated"
    BRANCH_ASSIGNMENT_CREATED = "branch_assignment_created"
    BRANCH_ASSIGNMENT_REVOKED = "branch_assignment_revoked"
    BRANCH_ASSIGNMENT_REINSTATED = "branch_assignment_reinstated"
    # DC1 S1 (D-AUTH-05, D-AUTH-06): approved event types. No code path records
    # them yet; the owner events are for the CLI stage (S11), the shadow event
    # for the shadow stage (S6). Refusal events are deliberately NOT here
    # (D-S10 is undecided).
    OWNER_DESIGNATED = "owner_designated"
    OWNER_TRANSFERRED = "owner_transferred"
    OWNER_RECOVERED = "owner_recovered"
    AUTHZ_SHADOW_DISAGREEMENT = "authz_shadow_disagreement"
    # Completion campaign (migration 7d3e1f5a9c20), each for an approved
    # requirement: role changes (AUTH-016/017), ledger corrections (FIN-004),
    # open-order edits and notes (POS-005/006), the customer profile
    # (CUST-003), reservation and branding settings (UX-006/002), AI settings
    # and the manually verified AI plan, menu templates (ORG-007), and the
    # audit-retention job.
    WORKFORCE_ROLE_CHANGED = "workforce_role_changed"
    LEDGER_ADJUSTMENT_RECORDED = "ledger_adjustment_recorded"
    LEDGER_CORRECTION_RECORDED = "ledger_correction_recorded"
    ORDER_ITEMS_CHANGED = "order_items_changed"
    ORDER_NOTES_CHANGED = "order_notes_changed"
    CUSTOMER_PROFILE_CHANGED = "customer_profile_changed"
    RESERVATION_SETTINGS_CHANGED = "reservation_settings_changed"
    BRANDING_CHANGED = "branding_changed"
    AI_SETTINGS_CHANGED = "ai_settings_changed"
    AI_PLAN_CHANGED = "ai_plan_changed"
    MENU_TEMPLATE_CHANGED = "menu_template_changed"
    AUDIT_RETENTION_APPLIED = "audit_retention_applied"


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)

    event_type: Mapped[AuditEvent] = mapped_column(
        enum_column(AuditEvent, 32, name="ck_audit_logs_event_type"), nullable=False, index=True
    )

    # The account the event is about (auth events) or the acting admin
    # (menu-management events). Null when the event names no account, e.g.
    # a failed login for a username that does not exist. ondelete=SET NULL
    # keeps the audit row (and its metadata) after an account is removed.
    user_id: Mapped[int | None] = mapped_column(
        sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    success: Mapped[bool] = mapped_column(sa.Boolean, nullable=False)

    ip_address: Mapped[str | None] = mapped_column(sa.String(45), nullable=True)  # IPv6 max length
    user_agent: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)

    # Small, non-sensitive context only, e.g. {"username": "alice"} on a
    # failed login. Never a password, hash, token, or full request body.
    metadata_json: Mapped[str | None] = mapped_column(sa.Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, server_default=sa.func.now(), nullable=False, index=True
    )

    def __repr__(self) -> str:  # pragma: no cover - debug aid only
        return f"<AuditLog id={self.id} event={self.event_type.value} success={self.success}>"
