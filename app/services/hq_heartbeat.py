"""Outbound heartbeat to TAVORA HQ (HQ v1: "see all branches").

The installation calls HQ; HQ never calls in (docs/HQ_HANDOFF.md section 4).
Nothing here is in a request path: it runs on a daemon thread started by
tavora_server.py, and any failure is logged and retried next minute, so a
restaurant trades exactly the same with HQ or the internet down.

The payload is identity, version and backup health only -- no customer,
order, staff or money data leaves the premises. Backup health is two values
(did the last backup succeed, and when did one last succeed), read from
instance/backup_status.json; never a file name, path or database content.
"""

from __future__ import annotations

import json
from pathlib import Path
import threading
import time
import urllib.request

import sqlalchemy as sa
from flask import Flask

from app import __version__
from app.extensions import db
from app.services.installation import get_installation

INTERVAL_SECONDS = 60
TIMEOUT_SECONDS = 10


def build_payload(app: Flask) -> dict:
    with app.app_context():
        try:
            identity = get_installation()
            revision = db.session.execute(sa.text("SELECT version_num FROM alembic_version")).scalar()
        finally:
            db.session.remove()
    return {
        "installation_public_id": identity.installation_public_id,
        "branch_public_id": identity.branch_public_id,
        "branch_name": identity.branch_name,
        "organization_name": identity.organization_name,
        "app_version": __version__,
        "db_revision": revision,
        **backup_health(app),
    }


def backup_health(app: Flask) -> dict:
    """``backup_ok`` / ``last_backup_at`` from the scheduled backup's status
    file; both None until a backup has run."""
    try:
        status = json.loads((Path(app.instance_path) / "backup_status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        status = {}
    ok = status.get("ok")
    return {"backup_ok": ok if isinstance(ok, bool) else None,
            "last_backup_at": status.get("last_success_at") if isinstance(status.get("last_success_at"), str) else None}


def send_heartbeat(app: Flask) -> int:
    """POST one heartbeat; returns HQ's HTTP status. Raises on network errors."""
    request = urllib.request.Request(
        app.config["HQ_URL"].rstrip("/") + "/api/v1/heartbeat",
        data=json.dumps(build_payload(app)).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {app.config['HQ_TOKEN']}",
            "Content-Type": "application/json",
            "User-Agent": "TAVORA/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return response.status


def start_heartbeat(app: Flask) -> threading.Thread | None:
    if not (app.config.get("HQ_URL") and app.config.get("HQ_TOKEN")):
        return None

    def loop() -> None:
        while True:
            try:
                send_heartbeat(app)
            except Exception as exc:  # never let HQ trouble reach the restaurant
                # Class name only: a URL error message could echo the HQ address and path.
                app.logger.warning("HQ heartbeat failed (%s); retrying in %ss",
                                   type(exc).__name__, INTERVAL_SECONDS)
            time.sleep(INTERVAL_SECONDS)

    thread = threading.Thread(target=loop, name="hq-heartbeat", daemon=True)
    thread.start()
    return thread
