"""Admin-only pricing settings: the tax rate and the staff discount cap.

GET shows the current values; POST (CSRF-protected app-wide) validates and
saves them through app/services/pricing.py and audits old -> new. Changing a
setting affects only orders placed/discounted afterwards -- every order keeps
its own snapshot.

M5 adds ``/admin/settings/restaurant``: the restaurant profile (name,
tagline, contact details, default menu language). ADMIN only, POST + CSRF,
no id in the URL or form -- there is exactly one profile -- and the changed
fields are audited (old -> new) in the same transaction.
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.models.audit_log import AuditEvent
from app.models.user import Role
from app.services.errors import ValidationError
from app.services.reservations import (
    reservation_settings,
    update_reservation_settings,
    upcoming_outside_the_slots,
)
from app.routes.forms import (
    PricingSettingsForm,
    ReservationSettingsForm,
    RestaurantProfileForm,
)
from app.services.audit import record_event
from app.services.branding import BrandingError, clear_logo, set_logo
from app.services.pricing import PricingError, current_settings, update_settings
from app.services.restaurant import RestaurantError, RestaurantInput, get_restaurant, update_restaurant
from app.utils.authorization import get_current_user
from app.utils.permissions import Permission, permission_required
from app.utils.request_meta import client_ip, user_agent

admin_settings_bp = Blueprint("admin_settings", __name__, url_prefix="/admin/settings")


@admin_settings_bp.route("", methods=["GET", "POST"])
@permission_required(Permission.SETTINGS_PRICING_MANAGE)
def pricing():
    form = PricingSettingsForm()
    if form.validate_on_submit():
        actor = get_current_user()
        try:
            update_settings(form.tax_rate.data, form.staff_max_discount.data, actor,
                            audit=lambda change: record_event(
                                AuditEvent.PRICING_SETTINGS_CHANGED, success=True, user_id=actor.id,
                                ip_address=client_ip(), user_agent=user_agent(), metadata=change))
        except PricingError as exc:
            for messages in exc.errors.values():
                for message in messages:
                    flash(message, "error")
        else:
            flash("Pricing settings saved. They apply to new orders only.", "success")
            return redirect(url_for("admin_settings.pricing"))
    tax_rate, staff_max = current_settings()
    return render_template("admin/settings.html", form=form, tax_rate=tax_rate, staff_max=staff_max)


@admin_settings_bp.route("/restaurant", methods=["GET", "POST"])
@permission_required(Permission.BRANCH_PROFILE_MANAGE)
def restaurant():
    form = RestaurantProfileForm() if request.method == "POST" else RestaurantProfileForm(obj=get_restaurant())
    if form.validate_on_submit():
        actor = get_current_user()
        try:
            changed = update_restaurant(
                actor,
                RestaurantInput(name=form.name.data, tagline=form.tagline.data, address=form.address.data,
                                phone=form.phone.data, email=form.email.data, default_locale=form.default_locale.data,
                                receipt_paper_width=form.receipt_paper_width.data),
                audit=lambda change: record_event(
                    AuditEvent.RESTAURANT_PROFILE_CHANGED, success=True, user_id=actor.id,
                    ip_address=client_ip(), user_agent=user_agent(), metadata={"changed": change}))
        except RestaurantError as exc:
            for field_name, messages in exc.errors.items():
                target = getattr(form, field_name, None)
                if target is not None and hasattr(target, "errors"):
                    target.errors = list(target.errors) + messages
                else:
                    for message in messages:
                        flash(message, "error")
        else:
            flash("Restaurant profile saved." if changed else "Nothing changed.", "success")
            return redirect(url_for("admin_settings.restaurant"))
    return render_template("admin/restaurant.html", form=form)

@admin_settings_bp.route("/reservations", methods=["GET", "POST"])
@permission_required(Permission.SETTINGS_PRICING_MANAGE)
def reservations():
    """UX-006: when this restaurant takes bookings, and how far ahead.

    Gated on ``settings.pricing.manage`` -- the capability that already
    means "the operating settings of this branch". A Manager is denied it
    (so it cannot raise the discount cap that limits the role), and the
    same reasoning applies here: changing when the restaurant seats people
    is an owner's decision, not a shift decision.

    **Existing bookings are untouched.** These settings are read when a new
    booking is validated and nowhere else, so a reservation already taken
    keeps its time and can still be seated or cancelled even if that
    sitting is no longer offered. The page says so, because an
    administrator narrowing the hours would otherwise reasonably fear they
    had just cancelled someone's table.
    """
    current = reservation_settings()
    form = (ReservationSettingsForm() if request.method == "POST"
            else ReservationSettingsForm(obj=current))
    if form.validate_on_submit():
        actor = get_current_user()
        try:
            update_reservation_settings(
                form.first_slot_hour.data, form.last_slot_hour.data,
                form.slot_length_hours.data, form.max_days_ahead.data, actor,
                audit=lambda change: record_event(
                    AuditEvent.RESERVATION_SETTINGS_CHANGED, success=True, user_id=actor.id,
                    ip_address=client_ip(), user_agent=user_agent(), metadata=change))
        except ValidationError as exc:
            for field_name, messages in exc.errors.items():
                target = getattr(form, field_name, None)
                for message in messages:
                    if target is not None and hasattr(target, "errors"):
                        target.errors.append(message)
                    else:
                        flash(message, "error")
        else:
            flash("Booking times saved. Reservations already taken are unchanged.", "success")
            return redirect(url_for("admin_settings.reservations"))
        current = reservation_settings()
    return render_template("admin/reservation_settings.html", form=form, settings=current,
                           upcoming=upcoming_outside_the_slots())

@admin_settings_bp.route("/logo", methods=["POST"])
@permission_required(Permission.BRANCH_PROFILE_MANAGE)
def logo():
    """UX-002: upload or replace the restaurant's logo.

    Gated on ``branch.profile.manage`` -- the same capability as the rest of
    the customer-facing restaurant profile, since the logo is part of it.
    The service authorizes the actor again (AUTH-009) and does every check
    on the file itself.
    """
    actor = get_current_user()
    try:
        set_logo(request.files.get("logo"), actor,
                 audit=lambda change: record_event(
                     AuditEvent.BRANDING_CHANGED, success=True, user_id=actor.id,
                     ip_address=client_ip(), user_agent=user_agent(), metadata=change))
    except BrandingError as exc:
        for messages in exc.errors.values():
            for message in messages:
                flash(message, "error")
    else:
        flash("Logo saved. It now appears on customer pages and receipts.", "success")
    return redirect(url_for("admin_settings.restaurant"))


@admin_settings_bp.route("/logo/remove", methods=["POST"])
@permission_required(Permission.BRANCH_PROFILE_MANAGE)
def remove_logo():
    """UX-002: go back to showing the restaurant's name as text."""
    actor = get_current_user()
    removed = clear_logo(actor, audit=lambda change: record_event(
        AuditEvent.BRANDING_CHANGED, success=True, user_id=actor.id,
        ip_address=client_ip(), user_agent=user_agent(), metadata=change))
    flash("Logo removed." if removed else "There was no logo to remove.",
          "success" if removed else "info")
    return redirect(url_for("admin_settings.restaurant"))
