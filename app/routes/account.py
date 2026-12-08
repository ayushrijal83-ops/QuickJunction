"""The role dashboard (``/account/``), self-service password change
(``/account/password``) and one-time code redemption (``/account/setup``,
M4 -- staff invitations and admin-issued resets).

The M02 probe endpoints (``/account/me``, ``/account/staff``,
``/account/admin``) were removed in M2: they were test scaffolding, not
product. The tests use an equivalent test-only blueprint (tests/conftest.py).
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.models.account_token import TokenPurpose
from app.models.audit_log import AuditEvent
from app.models.user import Role
from app.routes.forms import AccountSetupForm, PasswordChangeForm, ProfileForm
from app.services import dashboard
from app.services.accounts import (
    AccountError,
    CodeRejected,
    change_password,
    redeem_code,
    update_own_profile,
)
from app.services.audit import record_event
from app.services.access import context_for
from app.utils.authorization import _forbidden, get_current_user, login_required, login_user
from app.utils.permissions import Permission, permissions_for
from app.utils.errors import with_retry_after
from app.utils.ratelimit import account_setup_limiter, password_change_limiter
from app.utils.request_meta import client_ip, user_agent

account_bp = Blueprint("account", __name__, url_prefix="/account")


@account_bp.get("/")
@login_required
def index():
    """Role-aware dashboard every login redirects to (M15): the customer,
    staff and admin views are built by app/services/dashboard.py, whose data
    scope follows RBAC (customer: own data only; staff: operational counts,
    no money; admin: the business view)."""
    user = get_current_user()
    if user.role == Role.CUSTOMER:
        return render_template("dashboard/customer.html", user=user, **dashboard.customer(user))
    # Workforce (DC1): the view follows the resolved membership permissions,
    # not a role-keyed table -- which raised KeyError (HTTP 500) for the
    # Owner and Manager roles. A broken context raises WorkforceContextError,
    # answered with the D-AUTH-04 403 (AUTH-010).
    held = permissions_for(context_for(user))
    if Permission.REPORTS_VIEW in held:          # Owner, Admin, Manager: the business view
        return render_template("dashboard/admin.html", user=user, **dashboard.admin())
    if Permission.ORDERS_VIEW in held:           # Staff: operational, no money
        return render_template("dashboard/staff.html", user=user, **dashboard.staff())
    return _forbidden()


def _form_errors(form, errors: dict[str, list[str]]) -> None:
    for field_name, messages in errors.items():
        target = getattr(form, field_name, None)
        if target is not None and hasattr(target, "errors"):
            target.errors = list(target.errors) + messages
        else:
            for message in messages:
                flash(message, "error")


@account_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """CUST-003: view and edit your own account details.

    The signed-in account is the only subject -- no user id, role or status
    is read from the request -- and the service applies the same username,
    email and uniqueness rules registration does. Every change is audited
    old -> new. Workforce accounts may use it too: it changes nothing an
    authorization decision depends on.
    """
    user = get_current_user()
    form = ProfileForm(obj=user) if request.method == "GET" else ProfileForm()
    if form.validate_on_submit():
        try:
            changed = update_own_profile(
                user, form.username.data, form.email.data,
                audit=lambda fields: record_event(
                    AuditEvent.CUSTOMER_PROFILE_CHANGED, success=True, user_id=user.id,
                    ip_address=client_ip(), user_agent=user_agent(), metadata={"changed": fields}))
        except AccountError as exc:
            _form_errors(form, exc.errors)
        else:
            flash("Your details have been updated." if changed else "Nothing to change.", "success")
            return redirect(url_for("account.profile"))
    return render_template("account/profile.html", form=form, user=user)


@account_bp.route("/password", methods=["GET", "POST"])
@login_required
def password():
    """Change your own password. Wrong current passwords are counted by the
    password-change limiter (keyed per account), so a stolen session cannot be used to
    brute-force the password. Success revokes every other session of this
    account and keeps this one signed in."""
    user = get_current_user()
    form = PasswordChangeForm()
    if form.validate_on_submit():
        key = f"password-change:{user.id}"  # the authenticated account, from the session
        # Atomic check-and-count, as at login: a wrong current password
        # leaves this reservation as the failure; success resets the key; any
        # other outcome (a new password the policy rejects, an error) releases it.
        reservation = password_change_limiter.try_reserve(key)
        if not reservation.allowed:
            flash("Too many attempts. Try again later.", "error")
            return with_retry_after(render_template("account/password.html", form=form), reservation)
        try:
            change_password(user, form.current_password.data, form.password.data, form.password_confirm.data,
                            audit=lambda u: record_event(AuditEvent.PASSWORD_CHANGED, success=True, user_id=u.id,
                                                         ip_address=client_ip(), user_agent=user_agent()))
        except AccountError as exc:
            if "current_password" not in exc.errors:
                password_change_limiter.release(key, reservation.token)
            else:
                record_event(AuditEvent.PASSWORD_CHANGED, success=False, user_id=user.id, ip_address=client_ip(),
                             user_agent=user_agent(), metadata={"reason": "wrong_current_password"}, commit=True)
            _form_errors(form, exc.errors)
        except BaseException:
            password_change_limiter.release(key, reservation.token)  # no verdict: not a failure
            raise
        else:
            password_change_limiter.reset(key)
            login_user(user)  # re-stamp this session with the new version
            flash("Password changed. You have been signed out everywhere else.", "success")
            return redirect(url_for("account.index"))
    return render_template("account/password.html", form=form)


@account_bp.route("/setup", methods=["GET", "POST"])
def setup():
    """Redeem a one-time code from an administrator: accept a staff
    invitation or complete a password reset. Public by necessity; the code
    itself (256 random bits, single use, expiring) is the credential."""
    if get_current_user() is not None:
        flash("Sign out before using a one-time code.", "error")
        return redirect(url_for("account.index"))
    form = AccountSetupForm()
    if request.method == "POST":
        # Every submission counts, keyed by IP alone -- never by the code,
        # which would give each guess a fresh allowance.
        decision = account_setup_limiter.attempt(client_ip() or "unknown")
        if not decision.allowed:
            flash("Too many attempts. Try again later.", "error")
            return with_retry_after(render_template("account/setup.html", form=form), decision)
    if form.validate_on_submit():
        def audit(user, purpose):
            event = (AuditEvent.STAFF_INVITATION_ACCEPTED if purpose == TokenPurpose.STAFF_INVITE
                     else AuditEvent.PASSWORD_RESET)
            return record_event(event, success=True, user_id=user.id, ip_address=client_ip(), user_agent=user_agent())

        try:
            user, purpose = redeem_code(form.code.data, form.password.data, form.password_confirm.data, audit=audit)
        except CodeRejected as exc:
            record_event(AuditEvent.ACCOUNT_TOKEN_REJECTED, success=False, ip_address=client_ip(),
                         user_agent=user_agent(),
                         metadata={"purpose": exc.purpose.value} if exc.purpose else None, commit=True)
            _form_errors(form, exc.errors)
        except AccountError as exc:
            _form_errors(form, exc.errors)
        else:
            portal = "staff" if user.role == Role.STAFF else ("admin" if user.role == Role.ADMIN else "customer")
            flash("Your password is set. Sign in with it now.", "success")
            return redirect(url_for("auth.login", portal=portal))
    return render_template("account/setup.html", form=form)
