"""TAVORA application factory.

Assembly order matters: configuration is resolved and validated before any
extension or handler is attached, so a bad environment fails at startup
rather than at the first request.
"""

from __future__ import annotations

from datetime import datetime

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

#: The application's version, in code (PRODUCTION_READINESS R1 — "version in
#: code and admin view"). Deliberately **not** served by ``/health``, which
#: answers one question and reveals nothing; it is shown on the admin
#: organization page and in the token-gated readiness payload, both of which
#: already require authority to read.
#:
#: Kept here rather than read from package metadata so it is available with
#: no install step, and so a deployment cannot report a version that does
#: not match the code it is running.
__version__ = "1.0.0-dc11"

from app.cli import register_cli
from app.extensions import csrf, db, migrate
from app.routes import register_blueprints
from app.utils.authorization import get_current_user
from app.utils.errors import register_error_handlers
from app.utils.formatting import register_filters
from app.utils.headers import register_security_headers
from app.utils.imagery import register_imagery
from app.utils.locale import register_locale
from app.utils.logging import configure_logging
from app.utils.ratelimit import init_rate_limiting
from config import BaseConfig, database_uses_root, get_config

__all__ = ["create_app"]


from flask import request as _request  # noqa: E402
from flask.sessions import SecureCookieSessionInterface  # noqa: E402


class _GuestAwareSessionInterface(SecureCookieSessionInterface):
    """The session cookie stays Secure everywhere except on QR guest pages
    (``/t/...``) served over plain HTTP on the restaurant LAN (decision
    D-QR-01), where a Secure cookie would be dropped and with it every flash
    message. A guest's session holds no account (guests never sign in), and
    the HTTP listener serves no staff page, so no authenticated cookie is
    ever sent without Secure."""

    def get_cookie_secure(self, app) -> bool:
        secure = super().get_cookie_secure(app)
        if secure and _request and _request.path.startswith("/t/") and not _request.is_secure:
            return False
        return secure


def create_app(config_name: str | None = None) -> Flask:
    """Build a configured Flask application.

    Args:
        config_name: ``development``, ``testing`` or ``production``.
            Defaults to the ``APP_ENV`` environment variable.
    """
    config_class: type[BaseConfig] = get_config(config_name)

    app = Flask(__name__, instance_relative_config=True)
    app.session_interface = _GuestAwareSessionInterface()
    app.config.from_object(config_class)
    config_class.validate()

    configure_logging(app)

    # Forwarded headers are trusted only from the configured number of
    # proxies, and not at all by default -- see TRUSTED_PROXY_COUNT in config.py.
    hops = app.config["TRUSTED_PROXY_COUNT"]
    if hops:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops, x_host=hops)

    # Production refuses this outright (ProductionConfig.validate); elsewhere
    # it is a loud reminder rather than a hard stop, so an existing local
    # setup keeps working while it is migrated to the application account.
    if database_uses_root(app.config.get("SQLALCHEMY_DATABASE_URI")):
        app.logger.warning(
            "DATABASE_URL connects as MySQL 'root'. The application should use its own "
            "least-privilege account -- see docs/MYSQL_SETUP_HANDOFF.md section 5."
        )

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    init_rate_limiting(app)

    # Import for the side effect of registering models on db.metadata, which
    # is what `flask db migrate` inspects.
    from app import models  # noqa: F401

    register_error_handlers(app)
    register_filters(app)
    register_imagery(app)
    register_locale(app)
    # Cosmetic only (the dashboard greeting); business times use db_now().
    app.jinja_env.globals["local_now"] = datetime.now
    register_security_headers(app)
    register_blueprints(app)
    register_cli(app)

    # So a template can show/hide admin-only controls without every route
    # passing the user in explicitly. Still just a display convenience --
    # every route re-checks authorization itself (see app/utils/authorization.py).
    #
    # cart_count drives the navbar badge. It counts quantities in the signed
    # session only -- it touches no database row and grants no authority, so
    # a tampered cookie can at worst show a wrong number on a badge.
    #
    # restaurant is the installed restaurant's identity (M5); "TAVORA"
    # in templates is the software. One cached read per request
    # (app/services/restaurant.py).
    def _template_globals() -> dict:
        from app.services.branding import has_logo
        from app.services.restaurant import get_restaurant
        from app.utils.cart import get_cart

        total = 0
        for quantity in get_cart().values():
            try:
                total += int(quantity)
            except (TypeError, ValueError):
                continue
        user = get_current_user()

        def can(permission: str) -> bool:
            """INT-002: navigation from the same source that gates the
            routes -- the resolved membership permissions
            (``app.services.access.holds``, memoised per request). Display
            convenience only: every route still enforces server-side."""
            from app.services.access import holds
            from app.utils.permissions import Permission

            try:
                return holds(user, Permission(permission))
            except ValueError:
                return False

        return {"current_user": user, "cart_count": total, "restaurant": get_restaurant(),
                # UX-002: one filesystem check per request, so the header
                # and the receipt both know whether to show the logo.
                "has_logo": has_logo(), "can": can}

    app.context_processor(_template_globals)

    # Load the local model in the background so the first explanation request
    # does not pay the ~15 s load cost while someone is watching. Returns
    # immediately; see app/services/local_llm.py::warm_up for the safety
    # argument and the multi-worker caveat.
    from app.services.local_llm import warm_up

    warm_up(app)

    return app
