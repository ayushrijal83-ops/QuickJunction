"""Centralised error handling.

Two audiences, one set of handlers.

**API clients** receive a short, generic JSON body. Stack traces, file paths,
SQL statements and configuration values stay on the server, in the log.

**Browsers** receive a styled HTML page extending ``base.html``, because a raw
JSON body rendered in a browser tab is not a product. The choice is made by
content negotiation, never by guessing from the URL.

The negotiation rule is deliberately conservative: HTML is served only when
the client says it *prefers* HTML over JSON. That keeps three cases correct:

===========================  ==================  ========
Client                       ``Accept``          Served
===========================  ==================  ========
Browser                      ``text/html`` 1.0,  HTML
                             ``*/*`` 0.8
``curl`` (no preference)     ``*/*`` (1.0 both)  JSON
API client / test client     absent or JSON      JSON
===========================  ==================  ========

An equal-quality match therefore falls through to JSON, which is why adding
HTML pages could not change the behaviour any existing API client or test
already depends on.
"""

from __future__ import annotations

import math

from flask import Flask, jsonify, make_response, render_template, request
from werkzeug.exceptions import HTTPException

_GENERIC_MESSAGE = "An internal error occurred."

# Status codes that have a dedicated template. Anything else falls back to the
# generic page so a rare 405 or 429 still renders as a product page.
_ERROR_TEMPLATES = {403: "errors/403.html", 404: "errors/404.html", 500: "errors/500.html"}


def wants_html() -> bool:
    """True when the caller prefers HTML over JSON.

    Strict ``>`` is load-bearing: with ``Accept: */*`` both media types score
    1.0, and with no ``Accept`` header at all both score 0. Neither is a
    browser navigating, so both correctly receive JSON.
    """
    accept = request.accept_mimetypes
    return accept["text/html"] > accept["application/json"]


def _json_error(status: int, message: str):
    return jsonify(error={"status": status, "message": message}), status


def _html_error(status: int, message: str):
    template = _ERROR_TEMPLATES.get(status, "errors/generic.html")
    return render_template(template, status=status, message=message), status


def render_error(status: int, message: str):
    """Render ``status`` in whichever form the caller asked for."""
    if wants_html():
        return _html_error(status, message)
    return _json_error(status, message)


def with_retry_after(response, decision):
    """Make ``response`` a 429 carrying ``Retry-After`` (whole seconds,
    rounded up, at least 1) when the limiter knows when a slot frees up.
    ``response`` is anything ``make_response`` accepts."""
    response = make_response(response)
    response.status_code = 429
    if decision.retry_after is not None:
        response.headers["Retry-After"] = str(max(1, math.ceil(decision.retry_after)))
    return response


def render_rate_limited(message: str, decision):
    """A rate-limited request, in whichever form the caller asked for (the
    generic error page or the JSON error body), with ``Retry-After``. The
    message is the caller's fixed sentence: nothing about the store, the key
    or the counts is ever included."""
    return with_retry_after(render_error(429, message), decision)


# D-AUTH-04 (approved 2026-11-17), verbatim. Shown to an authenticated
# workforce user whose organization context is missing, revoked or
# inconsistent. Nothing about *why* is ever shown: the reason code goes to
# the server log only.
WORKPLACE_ACCESS_MESSAGE = ("Your workplace access could not be verified. "
                            "Please contact your administrator.")
PERMISSION_DENIED_MESSAGE = "You do not have access to this resource."


def register_error_handlers(app: Flask) -> None:
    # Imported here, not at module scope: both modules import Flask-side
    # helpers that import this one.
    from app.services.auth_context import WorkforceContextError
    from app.utils.permissions import PermissionDenied

    @app.errorhandler(WorkforceContextError)
    def handle_workforce_context_error(exc: WorkforceContextError):
        """AUTH-010 (D-AUTH-04): a broken workforce context is a 403 with a
        fixed message -- never a 500, never a fallback to compatibility
        permissions. The reason code and account id are logged for an
        operator; the client sees neither. JSON callers get a structured
        body with a stable code."""
        from app.utils.authorization import get_current_user

        user = get_current_user()
        app.logger.warning("Workforce context refused (code=%s, user_id=%s)", exc.code,
                           getattr(user, "id", None))
        if wants_html():
            return render_template("errors/workplace_access.html", status=403,
                                   message=WORKPLACE_ACCESS_MESSAGE), 403
        return jsonify(error={"status": 403, "code": "workplace_access_unverified",
                              "message": WORKPLACE_ACCESS_MESSAGE}), 403

    @app.errorhandler(PermissionDenied)
    def handle_permission_denied(exc: PermissionDenied):
        """AUTH-009: a service refused an actor that lacks the permission.
        Reached only when a route did not gate first (a bypass, or a new
        caller), so it is logged; the response is the ordinary 403."""
        app.logger.warning("Service-level permission denied (%s)",
                           getattr(getattr(exc, "permission", None), "value", None))
        return render_error(403, PERMISSION_DENIED_MESSAGE)

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        # Werkzeug's own descriptions are safe: they never include internals.
        return render_error(exc.code or 500, exc.description or exc.name)

    @app.errorhandler(Exception)
    def handle_unexpected(exc: Exception):
        # Full detail to the log, nothing but a generic message to the client.
        # The HTML page shows the same generic sentence -- switching format
        # must never widen what is disclosed.
        app.logger.exception("Unhandled exception: %s", type(exc).__name__)
        return render_error(500, _GENERIC_MESSAGE)
