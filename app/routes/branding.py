"""UX-002 — serving the restaurant's logo.

Its own blueprint, with no URL prefix, because this is the one uploaded
file the application serves and it is **public**: the logo appears in the
header of customer pages and on printed receipts, so requiring a session
would break both.

What makes serving an upload safe here:

* **The URL carries no path.** It is a single fixed route. The filename is
  read from the database, and only its basename is used against the
  configured upload directory, so no request can contribute a path
  component. Traversal is not filtered out; there is nothing to filter.
* **The content type is ours, not the uploader's.** It is derived from the
  stored extension, which the branding service generated from a
  three-entry allow-list, so it can only ever be ``image/png``,
  ``image/jpeg`` or ``image/webp``. The browser is also told not to sniff.
* **Nothing is parsed.** The bytes are read from disk and written to the
  response. The application never decodes, renders or interprets them.
* **A missing file is a 404, not an error.** Restoring a database backup
  without the upload directory leaves a row pointing at nothing; the pages
  must keep working, so the logo simply is not there.

See `app/services/branding.py` for what an upload must satisfy to get here
at all -- notably that SVG is refused, because an SVG can carry script and
this route serves from the application's own origin.
"""

from __future__ import annotations

from flask import Blueprint, abort, send_file

from app.services.branding import logo_content_type, logo_path

branding_bp = Blueprint("branding", __name__)


@branding_bp.get("/branding/logo")
def logo():
    """The configured logo, or 404 when there is none."""
    path = logo_path()
    if path is None:
        abort(404)

    response = send_file(path, mimetype=logo_content_type(), conditional=True)
    # The type is this application's, from its own allow-list; sniffing
    # could only ever disagree with it, so forbid it explicitly even though
    # the global security headers also set this.
    response.headers["X-Content-Type-Options"] = "nosniff"
    # Shown in a page and on a receipt, never offered as a download.
    response.headers["Content-Disposition"] = "inline"
    # A logo changes rarely but must not be cached so long that replacing
    # it appears not to have worked. Five minutes, revalidated.
    response.headers["Cache-Control"] = "public, max-age=300, must-revalidate"
    return response
