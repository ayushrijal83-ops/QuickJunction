"""DC10 / UX-002 — the restaurant logo.

An upload is the only place this application accepts a *file*, so most of
what follows is about the ways that can go wrong rather than about the
happy path:

* a renamed file (``payload.html`` → ``logo.png``) must not get through;
* **SVG must not get through at all**, because it can carry script and the
  logo is served from this application's own origin under a CSP that
  allows ``script-src 'self'``;
* the uploaded filename must never reach the filesystem, so traversal and
  overwriting are impossible rather than filtered;
* a failed upload must leave the previous logo working;
* a row pointing at a missing file (restore a database backup without the
  upload directory) must leave the pages working.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from flask import g

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.restaurant_profile import RestaurantProfile
from app.models.user import Role
from app.services.branding import (
    MAX_LOGO_BYTES,
    BrandingError,
    clear_logo,
    has_logo,
    logo_content_type,
    logo_path,
    set_logo,
    upload_dir,
)
from app.utils.permissions import PermissionDenied
from tests.authz_baseline_world import build_world, sign_in

HTML = {"Accept": "text/html"}

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF" + b"\x40\x00\x00\x00" + b"WEBP" + b"\x00" * 64


@pytest.fixture
def w(db, app, tmp_path):
    """Uploads go to a throwaway directory, never the real instance folder."""
    app.config["LOGO_UPLOAD_DIR"] = str(tmp_path / "branding")
    world = build_world()
    # UX-002 attaches to the restaurant profile, which the world does not create.
    if _db.session.get(RestaurantProfile, 1) is None:
        _db.session.add(RestaurantProfile(id=1, name="TAVORA"))
        _db.session.commit()
    return world


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


def _file(data=PNG, name="logo.png"):
    class _Upload:
        filename = name

        def __init__(self, payload):
            self.stream = io.BytesIO(payload)

    return _Upload(data)


def _refused(text=None):
    class _Ctx:
        def __enter__(self):
            self._cm = pytest.raises(BrandingError)
            self.exc = self._cm.__enter__()
            return self

        def __exit__(self, *args):
            result = self._cm.__exit__(*args)
            if text:
                assert text in json.dumps(self.exc.value.errors), self.exc.value.errors
            return result
    return _Ctx()


# --- accepting a real image ------------------------------------------------------------


@pytest.mark.parametrize("data, name, content_type", [
    (PNG, "logo.png", "image/png"),
    (JPEG, "logo.jpg", "image/jpeg"),
    (JPEG, "logo.jpeg", "image/jpeg"),
    (WEBP, "logo.webp", "image/webp"),
])
def test_each_accepted_type_is_stored_and_served_as_itself(w, data, name, content_type):
    set_logo(_file(data, name), w.accounts["admin"])
    assert has_logo() is True
    assert logo_path().read_bytes() == data
    assert logo_content_type() == content_type


def test_the_stored_name_is_generated_not_taken_from_the_upload(w):
    """So the uploaded name never reaches the filesystem, and traversal and
    overwriting are impossible rather than filtered."""
    set_logo(_file(PNG, "../../etc/passwd.png"), w.accounts["admin"])

    stored = _db.session.get(RestaurantProfile, 1).logo_filename
    assert stored.startswith("logo-") and stored.endswith(".png")
    assert "/" not in stored and "\\" not in stored and ".." not in stored
    assert logo_path().parent == upload_dir()


def test_two_uploads_do_not_collide(w):
    set_logo(_file(PNG), w.accounts["admin"])
    first = _db.session.get(RestaurantProfile, 1).logo_filename
    set_logo(_file(JPEG, "other.jpg"), w.accounts["admin"])
    second = _db.session.get(RestaurantProfile, 1).logo_filename
    assert first != second


def test_replacing_removes_the_previous_file(w):
    set_logo(_file(PNG), w.accounts["admin"])
    first = logo_path()
    set_logo(_file(JPEG, "other.jpg"), w.accounts["admin"])

    assert not first.exists()                      # no litter accumulates
    assert logo_path().exists()
    assert len(list(upload_dir().iterdir())) == 1


def test_an_upload_is_audited(w):
    set_logo(_file(PNG), w.accounts["admin"],
             audit=lambda change: _db.session.add(AuditLog(
                 event_type=AuditEvent.BRANDING_CHANGED, success=True,
                 user_id=w.accounts["admin"].id, metadata_json=json.dumps(change))))
    rows = _db.session.query(AuditLog).filter_by(event_type=AuditEvent.BRANDING_CHANGED).all()
    assert len(rows) == 1
    recorded = json.loads(rows[0].metadata_json)
    assert recorded["logo"].startswith("logo-")
    assert recorded["bytes"] == len(PNG)
    assert recorded["replaced"] is None


# --- refusing what must be refused -----------------------------------------------------


def test_an_svg_is_refused(w):
    """Not an oversight: an SVG is a document that can carry <script>, and
    this logo is served from the application's own origin under a CSP that
    allows script-src 'self'."""
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    with _refused("PNG, JPEG or WebP"):
        set_logo(_file(svg, "logo.svg"), w.accounts["admin"])
    assert has_logo() is False


def test_a_renamed_file_is_refused(w):
    """The commonest way past an extension check."""
    payload = b"<html><script>alert(1)</script></html>"
    with _refused("not a valid"):
        set_logo(_file(payload, "logo.png"), w.accounts["admin"])
    assert has_logo() is False


@pytest.mark.parametrize("data, name", [
    (PNG, "logo.jpg"),          # a PNG claiming to be a JPEG
    (JPEG, "logo.png"),
    (JPEG, "logo.webp"),
    (b"RIFFxxxxNOTWEBP" + b"\x00" * 32, "logo.webp"),
])
def test_bytes_must_match_the_claimed_type(w, data, name):
    with _refused("not a valid"):
        set_logo(_file(data, name), w.accounts["admin"])


@pytest.mark.parametrize("name", ["logo.exe", "logo.php", "logo", "logo.PNG.html", "logo.gif"])
def test_a_disallowed_extension_is_refused(w, name):
    with _refused():
        set_logo(_file(PNG, name), w.accounts["admin"])


def test_an_oversized_file_is_refused(w):
    too_big = PNG + b"\x00" * (MAX_LOGO_BYTES + 1)
    with _refused("smaller than"):
        set_logo(_file(too_big), w.accounts["admin"])
    assert has_logo() is False


def test_a_file_at_the_limit_is_accepted(w):
    exact = PNG + b"\x00" * (MAX_LOGO_BYTES - len(PNG))
    set_logo(_file(exact), w.accounts["admin"])
    assert has_logo() is True


def test_an_empty_file_is_refused(w):
    with _refused("empty"):
        set_logo(_file(b"", "logo.png"), w.accounts["admin"])


def test_no_file_is_refused(w):
    with _refused("Choose an image"):
        set_logo(None, w.accounts["admin"])


def test_a_refused_upload_leaves_the_previous_logo_working(w):
    set_logo(_file(PNG), w.accounts["admin"])
    good = logo_path()

    with _refused():
        set_logo(_file(b"nonsense", "logo.png"), w.accounts["admin"])

    assert logo_path() == good and good.exists()
    assert logo_path().read_bytes() == PNG


def test_a_refused_upload_writes_no_file(w):
    with _refused():
        set_logo(_file(b"nonsense", "logo.png"), w.accounts["admin"])
    assert list(upload_dir().iterdir()) == []


# --- removal ---------------------------------------------------------------------------


def test_removing_the_logo_deletes_the_file_and_the_row(w):
    set_logo(_file(PNG), w.accounts["admin"])
    path = logo_path()

    assert clear_logo(w.accounts["admin"]) is True
    assert not path.exists()
    assert has_logo() is False
    assert _db.session.get(RestaurantProfile, 1).logo_filename is None


def test_removing_nothing_is_not_an_error(w):
    assert clear_logo(w.accounts["admin"]) is False


# --- a missing file --------------------------------------------------------------------


def test_a_row_pointing_at_a_missing_file_reads_as_no_logo(w):
    """Restoring a database backup without the upload directory must leave
    the pages working, not failing."""
    set_logo(_file(PNG), w.accounts["admin"])
    logo_path().unlink()

    assert has_logo() is False
    assert logo_path() is None


def test_the_header_falls_back_when_the_file_is_missing(w, client):
    set_logo(_file(PNG), w.accounts["admin"])
    Path(upload_dir() / _db.session.get(RestaurantProfile, 1).logo_filename).unlink()

    _as(client, w.accounts["customer"])
    page = client.get("/menu", headers=HTML)
    assert page.status_code == 200
    assert "qj-brand__logo" not in page.get_data(as_text=True)


# --- serving ---------------------------------------------------------------------------


def test_the_logo_is_served_with_its_own_content_type(w, client):
    set_logo(_file(PNG), w.accounts["admin"])
    response = client.get("/branding/logo")
    assert response.status_code == 200
    assert response.mimetype == "image/png"
    assert response.data == PNG


def test_the_browser_is_told_not_to_sniff(w, client):
    set_logo(_file(PNG), w.accounts["admin"])
    response = client.get("/branding/logo")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Content-Disposition"] == "inline"


def test_the_url_carries_no_path(w, client):
    """There is nothing for a caller to traverse: the route takes no
    parameter and the filename comes from the database."""
    from app import create_app

    rules = [str(r) for r in create_app("testing").url_map.iter_rules()
             if str(r).startswith("/branding")]
    assert rules == ["/branding/logo"]
    assert "<" not in rules[0]


def test_no_logo_is_a_404(w, client):
    assert client.get("/branding/logo").status_code == 404


def test_the_logo_is_public(w, client):
    """It appears in the header of customer pages and on printed receipts,
    so requiring a session would break both."""
    set_logo(_file(PNG), w.accounts["admin"])
    assert client.get("/branding/logo").status_code == 200       # no session at all


# --- where it appears ------------------------------------------------------------------


def test_the_header_shows_the_logo_instead_of_the_initial(w, client):
    _as(client, w.accounts["customer"])
    before = client.get("/menu", headers=HTML).get_data(as_text=True)
    assert "qj-brand__mark" in before

    set_logo(_file(PNG), w.accounts["admin"])
    after = client.get("/menu", headers=HTML).get_data(as_text=True)
    assert "/branding/logo" in after
    assert "qj-brand__logo" in after


def test_the_name_is_still_text_beside_the_logo(w, client):
    """So the header reads correctly if the image fails to load, and a
    screen reader does not hear the restaurant named twice."""
    set_logo(_file(PNG), w.accounts["admin"])
    _as(client, w.accounts["customer"])
    page = client.get("/menu", headers=HTML).get_data(as_text=True)
    assert "qj-brand__word" in page
    assert 'alt=""' in page


def test_the_receipt_prints_the_logo_above_the_name(w, client):
    set_logo(_file(PNG), w.accounts["admin"])
    _as(client, w.accounts["staff"])
    page = client.get(f"/staff/orders/{w.order.id}/receipt", headers=HTML).get_data(as_text=True)
    assert "/branding/logo" in page
    assert page.index("/branding/logo") < page.index("<h1>")


def test_the_receipt_still_names_the_restaurant_without_a_logo(w, client):
    _as(client, w.accounts["staff"])
    page = client.get(f"/staff/orders/{w.order.id}/receipt", headers=HTML).get_data(as_text=True)
    assert "/branding/logo" not in page
    assert "<h1>" in page


# --- authorization ---------------------------------------------------------------------


def test_only_the_profile_capability_may_change_the_logo(w):
    for actor in (w.accounts["staff"], w.accounts["customer"]):
        with pytest.raises(PermissionDenied):
            set_logo(_file(PNG), actor)
        with pytest.raises(PermissionDenied):
            clear_logo(actor)
    assert has_logo() is False


def test_a_manager_cannot_change_the_logo(w):
    """branch.profile.manage is denied to a Manager by policy: the
    customer-facing identity is not a shift decision."""
    from app.services.workforce import change_role

    change_role(w.target_staff, Role.MANAGER.value, actor=w.accounts["admin"])
    _db.session.refresh(w.target_staff)
    with pytest.raises(PermissionDenied):
        set_logo(_file(PNG), w.target_staff)


@pytest.mark.parametrize("path", ["/admin/settings/logo", "/admin/settings/logo/remove"])
@pytest.mark.parametrize("actor", ["staff", "customer"])
def test_the_routes_are_gated(w, client, path, actor):
    _as(client, w.accounts[actor])
    assert client.post(path, data={}, headers=HTML).status_code == 403


def test_the_upload_route_stores_a_posted_file(w, client):
    _as(client, w.accounts["admin"])
    response = client.post("/admin/settings/logo", headers=HTML, data={
        "logo": (io.BytesIO(PNG), "logo.png"),
    }, content_type="multipart/form-data")

    assert response.status_code == 302
    assert has_logo() is True
    assert logo_path().read_bytes() == PNG


def test_the_upload_route_reports_a_refusal(w, client):
    _as(client, w.accounts["admin"])
    response = client.post("/admin/settings/logo", headers=HTML, data={
        "logo": (io.BytesIO(b"<script>alert(1)</script>"), "logo.png"),
    }, content_type="multipart/form-data", follow_redirects=True)

    assert "not a valid PNG, JPEG or WebP image" in response.get_data(as_text=True)
    assert has_logo() is False


def test_the_remove_route_works(w, client):
    set_logo(_file(PNG), w.accounts["admin"])
    _as(client, w.accounts["admin"])
    assert client.post("/admin/settings/logo/remove", data={}, headers=HTML).status_code == 302
    assert has_logo() is False


def test_the_profile_page_offers_the_upload(w, client):
    _as(client, w.accounts["admin"])
    page = client.get("/admin/settings/restaurant", headers=HTML).get_data(as_text=True)
    assert 'enctype="multipart/form-data"' in page
    assert 'name="logo"' in page
    assert "SVG files are not accepted" in page
