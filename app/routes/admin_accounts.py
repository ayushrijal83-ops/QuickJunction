"""Admin account management (M4): list accounts, invite staff, issue
password-reset codes, activate, deactivate, and change a workforce member's
role (DC1: AUTH-016/017, ADMIN-006).

Gated by ``accounts.manage`` -- role changes by ``organization.admins.manage``
or ``branch.members.manage``, whichever the change needs -- POST + CSRF for
every change, and the services re-check the actor and the target themselves
(AUTH-009/012). The subject account comes from the URL's
``<int:...>`` converter and is re-fetched; no route reads a role, status or
user id from the form, so there is nothing to escalate with.

A one-time code is rendered once, directly in the POST response: never
flashed (the flash store is the signed-but-readable session cookie), never
redirected through a URL, never logged. Signed-in pages are ``no-store``
(app/utils/headers.py), so the browser does not cache it either.
"""

from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.extensions import db
from app.models.audit_log import AuditEvent
from app.models.user import Role, User
from app.routes.forms import InviteStaffForm
from app.services.accounts import (
    AccountError,
    invite_staff,
    issue_password_reset,
    account_history,
    list_accounts,
    search_accounts,
    open_invitation_user_ids,
    set_active,
)
from app.services.audit import record_event
from app.services.workforce import WorkforceError, allowed_targets, change_role
from app.utils.authorization import get_current_user
from app.utils.permissions import Permission, permission_required
from app.utils.request_meta import client_ip, user_agent

admin_accounts_bp = Blueprint("admin_accounts", __name__, url_prefix="/admin/accounts")


def _audit(event: AuditEvent, target: User, **extra):
    """Business-event audit row, added inside the service's transaction."""
    return record_event(event, success=True, user_id=get_current_user().id, ip_address=client_ip(),
                        user_agent=user_agent(), metadata={"target_user_id": target.id, **extra})


def _target(user_id: int) -> User:
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    return user


def _flash_errors(exc: AccountError) -> None:
    for messages in exc.errors.values():
        for message in messages:
            flash(message, "error")


@admin_accounts_bp.get("")
@permission_required(Permission.ACCOUNTS_MANAGE)
def account_list():
    raw_role = request.args.get("role", "")
    role = Role(raw_role) if raw_role in {r.value for r in Role} else None
    # ADMIN-005: search, so finding one customer among many does not mean
    # reading the whole list.
    query_text = (request.args.get("q") or "").strip()[:60]
    return render_template("admin/accounts.html",
                           accounts=search_accounts(role, query_text) if query_text else list_accounts(role),
                           role=role, roles=list(Role), query_text=query_text,
                           invited=open_invitation_user_ids(), me=get_current_user(),
                           allowed_targets=allowed_targets)


@admin_accounts_bp.get("/<int:user_id>")
@permission_required(Permission.ACCOUNTS_MANAGE)
def account_detail(user_id: int):
    """ADMIN-005: one account, and everything the restaurant knows about
    them -- orders, money and bookings on one page.

    Read-only. Every action (deactivate, reset, change role) stays on its
    own POST route with its own target rules (AUTH-009), so opening a
    colleague's page can never become a way to act on them.

    Money comes from the ledger projection, never recomputed here."""
    account = _target(user_id)
    return render_template("admin/account_detail.html",
                           history=account_history(account), account=account,
                           invited=user_id in open_invitation_user_ids(),
                           me=get_current_user(), allowed_targets=allowed_targets)


@admin_accounts_bp.route("/invite", methods=["GET", "POST"])
@permission_required(Permission.ORGANIZATION_MEMBERS_MANAGE)
def invite():
    form = InviteStaffForm()
    if form.validate_on_submit():
        try:
            user, code = invite_staff(get_current_user(), form.username.data, form.email.data,
                                      audit=lambda u: _audit(AuditEvent.STAFF_INVITED, u))
        except AccountError as exc:
            for field_name, messages in exc.errors.items():
                target = getattr(form, field_name, None)
                if target is not None and hasattr(target, "errors"):
                    target.errors = list(target.errors) + messages
                else:
                    for message in messages:
                        flash(message, "error")
        else:
            return render_template("admin/account_code.html", user=user, code=code, purpose="invite")
    return render_template("admin/account_invite.html", form=form)


@admin_accounts_bp.post("/<int:user_id>/reset")
@permission_required(Permission.ACCOUNTS_MANAGE)
def reset(user_id: int):
    target = _target(user_id)  # CSRF: app-wide CSRFProtect, as for admin_staff
    try:
        code = issue_password_reset(get_current_user(), target,
                                    audit=lambda t: _audit(AuditEvent.PASSWORD_RESET_ISSUED, t))
    except AccountError as exc:
        _flash_errors(exc)
        return redirect(url_for("admin_accounts.account_list"))
    return render_template("admin/account_code.html", user=target, code=code, purpose="reset")


def _set_active(user_id: int, active: bool):
    target = _target(user_id)  # CSRF: app-wide CSRFProtect, as for admin_staff
    event = AuditEvent.ACCOUNT_ACTIVATED if active else AuditEvent.ACCOUNT_DEACTIVATED
    try:
        changed = set_active(get_current_user(), target, active,
                             audit=lambda t: _audit(event, t, role=t.role.value))
    except AccountError as exc:
        _flash_errors(exc)
    else:
        if changed:
            flash(f"{target.username} is now {'active' if active else 'deactivated'}.", "success")
    return redirect(url_for("admin_accounts.account_list"))


@admin_accounts_bp.post("/<int:user_id>/deactivate")
@permission_required(Permission.ACCOUNTS_MANAGE)
def deactivate(user_id: int):
    return _set_active(user_id, False)


@admin_accounts_bp.post("/<int:user_id>/activate")
@permission_required(Permission.ACCOUNTS_MANAGE)
def activate(user_id: int):
    return _set_active(user_id, True)


@admin_accounts_bp.post("/<int:user_id>/role")
@permission_required(Permission.ACCOUNTS_MANAGE)
def set_role(user_id: int):
    """Change a workforce member's role (AUTH-016/017, ADMIN-006).

    The route's own gate is ``accounts.manage``; the *change* is authorized
    by ``app.services.workforce.change_role``, which requires
    ``organization.admins.manage`` or ``branch.members.manage`` as the
    change demands and applies the target rules R1-R3 and D-AUTH-09. The
    Owner role is never assignable here (CLI only, AUTH-014)."""
    target = _target(user_id)
    try:
        changed = change_role(target, request.form.get("role"), actor=get_current_user())
    except WorkforceError as exc:
        _flash_errors(exc)
    else:
        if changed:
            flash(f"{target.username} is now {target.role.value}.", "success")
    return redirect(url_for("admin_accounts.account_list"))
