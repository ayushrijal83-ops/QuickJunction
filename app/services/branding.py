"""UX-002 — the restaurant's logo.

An upload is the only place in this application where a member of staff
hands it a *file*, so the rules are stated here rather than spread across a
route and a template.

What is accepted, and why only this
-----------------------------------
PNG, JPEG and WebP. **Not SVG**, deliberately: an SVG is a document, not an
image — it can carry ``<script>`` — and serving one from this application's
own origin would be a stored cross-site-scripting vector that the CSP's
``script-src 'self'`` would happily allow. A restaurant that only has an
SVG logo can export a PNG; that is a smaller cost than the alternative.

Three independent checks, because any one of them alone is weak:

1. **Extension** — from an allow-list, never from the upload's own name.
2. **Magic bytes** — the file's first bytes must match the type its
   extension claims, so renaming ``payload.html`` to ``logo.png`` fails.
3. **Size** — capped well below the global request limit, since a logo is
   a logo.

There is no full image decode: Pillow is not a dependency of this project,
and adding one for this feature would be a poor trade. The file is
therefore treated as **untrusted bytes that are never executed**: it is
stored outside the package, served with an explicit content type by a route
that takes no path from the caller, and never parsed.

Where it is stored, and why not in ``static/``
----------------------------------------------
In a configured directory outside the application package
(``LOGO_UPLOAD_DIR``). Writing into ``app/static`` would put uploaded bytes
inside the deployed code tree, where a redeploy wipes them and where the
static handler serves whatever is present. Here, the **filename is
generated server-side** (``logo-<random>.<ext>``) and the serving route
looks it up from the database, so no request ever contributes a path
component. Path traversal is not defended against; it is impossible.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from flask import current_app

from app.extensions import db
from app.models.restaurant_profile import RestaurantProfile
from app.services.access import authorize
from app.services.audit import commit_with
from app.services.errors import ValidationError
from app.models.user import User
from app.utils.permissions import Permission

#: The one-row profile, as `app/services/restaurant.py` keys it.
_PROFILE_ID = 1

#: ``extension -> (content type, (magic prefixes...))``. WebP's signature is
#: split: ``RIFF`` then four size bytes then ``WEBP``, so it is checked in
#: two parts below.
ALLOWED_IMAGE_TYPES: dict[str, str] = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}

_MAGIC: dict[str, tuple[bytes, ...]] = {
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
}

#: A logo is a logo. Comfortably under the global ``MAX_CONTENT_LENGTH``,
#: so an oversized file is refused with a useful message rather than by the
#: server dropping the request.
MAX_LOGO_BYTES = 512 * 1024


class BrandingError(ValidationError):
    """The upload was refused. Nothing was written."""


def _fail(field: str, message: str):
    raise BrandingError({field: [message]})


def upload_dir() -> Path:
    """The directory uploads live in, created on first use.

    Outside the application package, so uploaded bytes never sit inside the
    deployed code tree.
    """
    configured = current_app.config.get("LOGO_UPLOAD_DIR")
    path = Path(configured) if configured else Path(current_app.instance_path) / "branding"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _extension_of(filename: str | None) -> str:
    """The claimed type, from an allow-list.

    Only the text after the final dot is consulted, lower-cased; the rest of
    the uploaded name is discarded entirely and never reaches the
    filesystem.
    """
    name = (filename or "").strip()
    if "." not in name:
        _fail("logo", "Choose a PNG, JPEG or WebP image.")
    extension = name.rsplit(".", 1)[1].lower()
    if extension not in ALLOWED_IMAGE_TYPES:
        _fail("logo", "The logo must be a PNG, JPEG or WebP image.")
    return extension


def _looks_like(extension: str, head: bytes) -> bool:
    """Whether the bytes match the type the extension claims."""
    if extension == "webp":
        # RIFF <4 size bytes> WEBP
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    return any(head.startswith(prefix) for prefix in _MAGIC[extension])


def _read_upload(upload) -> tuple[bytes, str]:
    if upload is None or not getattr(upload, "filename", ""):
        _fail("logo", "Choose an image to upload.")
    extension = _extension_of(upload.filename)

    stream = upload.stream
    stream.seek(0)
    # One byte beyond the cap, so "too large" is detected without reading an
    # arbitrarily large body into memory.
    data = stream.read(MAX_LOGO_BYTES + 1)
    stream.seek(0)

    if not data:
        _fail("logo", "That file is empty.")
    if len(data) > MAX_LOGO_BYTES:
        _fail("logo", f"The logo must be smaller than {MAX_LOGO_BYTES // 1024} KB.")
    if not _looks_like(extension, data):
        # The commonest cause is a renamed file; the message says so rather
        # than blaming the extension, which looked fine.
        _fail("logo", "That file is not a valid PNG, JPEG or WebP image.")
    return data, extension


def _discard(filename: str | None) -> None:
    """Remove a previously stored logo.

    Only ever called with a name this module generated and stored, and the
    path is rebuilt from ``upload_dir()`` rather than trusted, so nothing
    outside the upload directory can be reached. A failure to delete is not
    worth failing the save for -- the orphan is harmless and unreferenced.
    """
    if not filename:
        return
    try:
        candidate = upload_dir() / os.path.basename(filename)
        if candidate.is_file():
            candidate.unlink()
    except OSError:
        current_app.logger.warning("branding: could not remove the previous logo")


def logo_path() -> Path | None:
    """The stored logo's path, or None when there is none or it is missing.

    "Missing" is treated as "none": a database row pointing at a file a
    backup restore did not bring along should leave the pages working
    without a logo, not failing.
    """
    profile = db.session.get(RestaurantProfile, _PROFILE_ID)
    filename = getattr(profile, "logo_filename", None)
    if not filename:
        return None
    candidate = upload_dir() / os.path.basename(filename)
    return candidate if candidate.is_file() else None


def logo_content_type() -> str:
    """The content type to serve the stored logo with.

    Taken from the stored name's extension, which this module generated
    from an allow-list, so it can only ever be one of the three accepted
    types -- never anything a caller supplied.
    """
    path = logo_path()
    if path is None:
        return "application/octet-stream"
    return ALLOWED_IMAGE_TYPES.get(path.suffix.lstrip(".").lower(), "application/octet-stream")


def has_logo() -> bool:
    return logo_path() is not None


def set_logo(upload, actor: User, *, audit=None) -> str:
    """Store ``upload`` as this restaurant's logo and return its filename.

    Requires ``branch.profile.manage`` -- the same capability as the rest of
    the customer-facing restaurant profile. Authorized here as well as at
    the route (AUTH-009).

    The new file is written **before** the row is updated and the old file
    removed only after the row has been committed, so a failure at any
    point leaves a working logo rather than a row pointing at nothing.
    """
    authorize(actor, Permission.BRANCH_PROFILE_MANAGE)
    data, extension = _read_upload(upload)

    profile = db.session.get(RestaurantProfile, _PROFILE_ID)
    if profile is None:
        _fail("logo", "Set the restaurant profile before uploading a logo.")
    previous = profile.logo_filename

    # Generated, not derived from the upload: the uploaded name never
    # touches the filesystem, so there is no traversal or overwrite to
    # defend against.
    filename = f"logo-{secrets.token_hex(16)}.{extension}"
    target = upload_dir() / filename
    try:
        target.write_bytes(data)
    except OSError:
        _fail("logo", "The logo could not be saved. Check the server's storage.")

    profile.logo_filename = filename
    profile.updated_by_id = actor.id
    db.session.add(profile)
    try:
        commit_with(audit, {"logo": filename, "replaced": previous, "bytes": len(data)})
    except Exception:
        # The row did not change, so the new file is an orphan. Remove it
        # rather than leaving litter behind a failed save.
        _discard(filename)
        raise

    if previous and previous != filename:
        _discard(previous)
    return filename


def clear_logo(actor: User, *, audit=None) -> bool:
    """Remove the logo. Returns False when there was none (nothing written)."""
    authorize(actor, Permission.BRANCH_PROFILE_MANAGE)
    profile = db.session.get(RestaurantProfile, _PROFILE_ID)
    previous = getattr(profile, "logo_filename", None)
    if profile is None or not previous:
        return False

    profile.logo_filename = None
    profile.updated_by_id = actor.id
    db.session.add(profile)
    commit_with(audit, {"logo": None, "replaced": previous})
    _discard(previous)
    return True
