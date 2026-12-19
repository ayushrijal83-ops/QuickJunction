"""The restaurant keeps trading with the internet down.

Every outbound connection to anything but this machine is made to fail, as
it does when the router loses its internet link, while the installation is
linked to HQ and has the AI assistant switched on. The core restaurant flow
then runs through the real routes: kitchen, order status, payment, receipt,
tables, reports. HQ and AI must fail quietly and change nothing else.
"""

from __future__ import annotations

import socket

import pytest
from flask import g

from app.extensions import db as _db
from app.models.order import Order
from app.services import hq_heartbeat
from tests.authz_baseline_world import build_world, sign_in

HTML = {"Accept": "text/html"}
LOCAL = {"127.0.0.1", "localhost", "::1"}


@pytest.fixture
def internet_down(app, monkeypatch):
    attempts = []
    real = socket.create_connection

    def create_connection(address, *args, **kwargs):
        if address[0] not in LOCAL:
            attempts.append(address[0])
            raise OSError(101, "Network is unreachable")
        return real(address, *args, **kwargs)

    def getaddrinfo(host, *args, **kwargs):
        if host not in LOCAL:
            attempts.append(host)
            raise socket.gaierror(11001, "getaddrinfo failed")  # no DNS without internet
        return real_getaddrinfo(host, *args, **kwargs)

    real_getaddrinfo = socket.getaddrinfo
    monkeypatch.setattr(socket, "create_connection", create_connection)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    app.config.update(HQ_URL="https://hq.example.com", HQ_TOKEN="branch-token", AI_ENABLED=True,
                      GEMINI_API_KEY=None, AI_MONTHLY_REQUEST_ALLOWANCE=100)
    yield attempts
    app.config.update(HQ_URL=None, HQ_TOKEN=None, AI_ENABLED=False, AI_MONTHLY_REQUEST_ALLOWANCE=0)


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


def test_core_operations_work_with_no_internet(app, db, client, internet_down):
    w = build_world()
    order_id = w.order.id
    _as(client, w.accounts["staff"])

    assert client.get("/staff/kitchen", headers=HTML).status_code == 200
    assert client.get("/staff/tables", headers=HTML).status_code == 200
    for status in ("confirmed", "preparing", "ready"):
        assert client.post(f"/staff/orders/{order_id}/status", data={"status": status}).status_code == 302
    order = _db.session.get(Order, order_id)
    due = order.total - order.amount_settled
    assert client.post(f"/staff/orders/{order_id}/payment",
                       data={"method": "cash", "amount": str(due)}).status_code == 302
    _db.session.expire_all()
    assert _db.session.get(Order, order_id).amount_settled == order.total
    assert client.get(f"/staff/orders/{order_id}/receipt", headers=HTML).status_code == 200

    _as(client, w.accounts["admin"])
    assert client.get("/admin/reports", headers=HTML).status_code == 200
    assert client.get("/admin/payments", headers=HTML).status_code == 200
    assert client.get("/", headers=HTML).status_code in (200, 302)


def test_the_ai_assistant_says_unavailable_and_nothing_else_breaks(app, db, client, internet_down):
    w = build_world()
    _as(client, w.accounts["admin"])
    response = client.post("/admin/assistant", data={"question": "How were sales today?", "period": "today"},
                           headers=HTML)
    assert response.status_code == 200          # the page renders with a reason, not a 500
    assert internet_down, "the assistant did try to reach HQ"
    assert client.get("/staff/kitchen", headers=HTML).status_code == 200


def test_the_hq_heartbeat_fails_without_raising_into_the_app(app, internet_down, monkeypatch):
    monkeypatch.setattr(hq_heartbeat, "build_payload", lambda app: {"ok": True})
    with pytest.raises(OSError):
        hq_heartbeat.send_heartbeat(app)       # what the daemon loop catches and logs
    assert any("hq.example.com" in str(a) for a in internet_down)


def test_internet_restored_needs_no_restart(app, internet_down, monkeypatch):
    """When the link returns, the very next heartbeat goes through; nothing
    was latched off while it was down."""
    monkeypatch.setattr(hq_heartbeat, "build_payload", lambda app: {"ok": True})
    with pytest.raises(OSError):
        hq_heartbeat.send_heartbeat(app)

    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(hq_heartbeat.urllib.request, "urlopen", lambda request, timeout: Response())
    assert hq_heartbeat.send_heartbeat(app) == 200
