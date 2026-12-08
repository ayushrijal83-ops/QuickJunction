"""DC9 / ORG-004 — the installation's organization and branch identity in
the admin interface.

Until now this existed only as `flask installation show` and
`flask organization members`, which means an owner or administrator had to
have shell access to answer "which branch is this, and who belongs to it?".
This page shows the same information, read from the same services, to
someone holding ``organization.view``.

**Read-only, deliberately and completely.** No form, no POST, no action.
Every change to this data has its own gated route or is CLI-only by
decision:

* the organization and branch identity is created once at installation and
  is never edited through the application (`app/services/installation.py`
  reads; it does not create or repair);
* Owner designation, transfer and recovery are **CLI-only** (D-AUTH-06),
  and nothing here offers them;
* role changes go through the workforce process on
  `/admin/accounts/<id>/role` with its own target rules (AUTH-016/017);
* membership consistency issues are *reported* here and repaired by an
  operator, because an automatic repair of an identity relationship is
  exactly the kind of silent change an audit could never explain.

Scope: this is the **local** organization and branch. Branch-to-HQ
synchronization is deferred (§C.2), so "HQ ID" is shown only to say whether
this installation has ever been linked — nothing here contacts anything.
"""

from __future__ import annotations

from flask import Blueprint, render_template

from app import __version__

from app.services.installation import InstallationIdentityError, get_installation
from app.services.organization import check_consistency, list_members
from app.utils.permissions import Permission, permission_required

organization_bp = Blueprint("organization", __name__, url_prefix="/admin/organization")


@organization_bp.get("")
@permission_required(Permission.ORGANIZATION_VIEW)
def overview():
    """ORG-004: the organization, the branch, and who belongs to them.

    A missing or broken identity is reported on the page rather than
    raising: an administrator who needs to *see* that the identity is
    unhealthy is precisely the person this page exists for, and a 500 would
    tell them less than the error does.
    """
    try:
        identity = get_installation()
        problem = None
    except InstallationIdentityError as exc:
        identity, problem = None, str(exc)

    return render_template(
        "admin/organization.html",
        app_version=__version__,
        identity=identity,
        problem=problem,
        members=list_members() if identity else [],
        issues=check_consistency() if identity else [],
    )
