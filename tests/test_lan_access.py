"""LAN access with no internet (tavora_lan.py): the local CA, the HTTPS
listener other devices use, and the device-setup listener.

These start real listeners on this machine's own LAN address and talk to
them over TLS, verifying against the generated CA -- the same path a POS
terminal or phone takes. No internet, Cloudflare or HQ is involved.
"""

from __future__ import annotations

import datetime as dt
import json
import socket
import ssl
import urllib.error
import urllib.request

import pytest
from cryptography import x509

import tavora_lan


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _sans(cert_path):
    cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return set(san.get_values_for_type(x509.DNSName)), {str(a) for a in san.get_values_for_type(x509.IPAddress)}


def test_certificates_cover_names_and_addresses_and_are_reused(tmp_path):
    ca, cert, key = tavora_lan.ensure_certificates(tmp_path, ["till", "till.local"], ["192.168.1.20"])
    names, ips = _sans(cert)
    assert names == {"till", "till.local"} and ips == {"192.168.1.20", "127.0.0.1"}
    first = cert.read_bytes()
    tavora_lan.ensure_certificates(tmp_path, ["till", "till.local"], ["192.168.1.20"])
    assert cert.read_bytes() == first, "an unchanged network must not re-issue the certificate"
    # The CA is a CA, and the server certificate fits Apple's 825-day limit.
    ca_cert = x509.load_pem_x509_certificate(ca.read_bytes())
    assert ca_cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    server = x509.load_pem_x509_certificate(first)
    assert server.not_valid_after_utc - server.not_valid_before_utc <= dt.timedelta(days=825)


def test_a_new_address_reissues_the_server_certificate_but_keeps_the_ca(tmp_path):
    ca, cert, _ = tavora_lan.ensure_certificates(tmp_path, ["till"], ["192.168.1.20"])
    ca_bytes = ca.read_bytes()
    tavora_lan.ensure_certificates(tmp_path, ["till"], ["10.0.0.5"])
    assert "10.0.0.5" in _sans(cert)[1]
    assert ca.read_bytes() == ca_bytes, "devices must not have to reinstall the CA"


def test_forwarded_headers_from_a_lan_device_are_dropped():
    seen = {}

    def inner(environ, start_response):
        seen.update(environ)
        start_response("200 OK", [])
        return [b""]

    tavora_lan.strip_forwarded_headers(inner)(
        {"HTTP_X_FORWARDED_FOR": "1.2.3.4", "HTTP_X_FORWARDED_PROTO": "https",
         "HTTP_FORWARDED": "for=1.2.3.4", "HTTP_HOST": "till"}, lambda *a: None)
    assert "HTTP_X_FORWARDED_FOR" not in seen and "HTTP_FORWARDED" not in seen
    assert seen["HTTP_HOST"] == "till"


@pytest.fixture
def lan(app, tmp_path):
    address = (tavora_lan.lan_addresses() or ["127.0.0.1"])[0]
    https_port, http_port = _free_port(), _free_port()

    def echo_remote(environ, start_response):
        if environ["PATH_INFO"] == "/whoami":
            body = json.dumps({"remote": environ.get("REMOTE_ADDR"),
                               "xff": environ.get("HTTP_X_FORWARDED_FOR")}).encode()
            start_response("200 OK", [("Content-Type", "application/json")])
            return [body]
        return app.wsgi_app(environ, start_response)

    servers = tavora_lan.start_lan_servers(echo_remote, tmp_path, bind=address,
                                           https_port=https_port, http_port=http_port, threads=2)
    context = ssl.create_default_context(cafile=str(tmp_path / tavora_lan.CA_FILE))
    yield address, https_port, http_port, context
    servers.stop()


def test_the_app_answers_over_https_on_the_lan_address(lan):
    address, https_port, _, context = lan
    with urllib.request.urlopen(f"https://{address}:{https_port}/health", context=context, timeout=10) as r:
        assert r.status == 200


def test_a_spoofed_forwarded_for_does_not_reach_the_app(lan):
    address, https_port, _, context = lan
    request = urllib.request.Request(f"https://{address}:{https_port}/whoami",
                                     headers={"X-Forwarded-For": "8.8.8.8"})
    with urllib.request.urlopen(request, context=context, timeout=10) as r:
        body = json.load(r)
    assert body["xff"] is None and body["remote"] == address


def test_an_untrusted_client_is_refused_by_tls(lan):
    address, https_port, _, _ = lan
    with pytest.raises(urllib.error.URLError):
        urllib.request.urlopen(f"https://{address}:{https_port}/health",
                               context=ssl.create_default_context(), timeout=10)


def test_device_setup_serves_the_ca_and_redirects_everything_else(lan, tmp_path):
    address, https_port, http_port, _ = lan
    with urllib.request.urlopen(f"http://{address}:{http_port}/{tavora_lan.CA_FILE}", timeout=10) as r:
        assert r.read() == (tmp_path / tavora_lan.CA_FILE).read_bytes()
    with urllib.request.urlopen(f"http://{address}:{http_port}/", timeout=10) as r:
        assert b"Download the restaurant certificate" in r.read()

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.build_opener(NoRedirect).open(f"http://{address}:{http_port}/staff/orders?x=1", timeout=10)
    assert caught.value.code == 301
    assert caught.value.headers["Location"] == f"https://{address}:{https_port}/staff/orders?x=1"


def test_the_ca_private_key_is_never_served(lan):
    address, _, http_port, _ = lan
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.build_opener(type("N", (urllib.request.HTTPRedirectHandler,),
                                         {"redirect_request": lambda *a, **k: None})).open(
            f"http://{address}:{http_port}/{tavora_lan.CA_KEY_FILE}", timeout=10)
    assert caught.value.code == 301  # redirected to the app, which has no such file


def test_a_crlf_in_the_path_cannot_inject_a_header(tmp_path):
    ca, _, _ = tavora_lan.ensure_certificates(tmp_path, ["till"], [])
    seen = {}
    tavora_lan.device_setup_app(ca, 443)(
        {"PATH_INFO": "/x\r\nSet-Cookie: evil=1", "QUERY_STRING": "a=1\r\nX: y", "HTTP_HOST": "till"},
        lambda status, headers: seen.update(headers))
    assert "\r" not in seen["Location"] and "\n" not in seen["Location"]
    assert seen["Location"].startswith("https://till/x%0D%0ASet-Cookie")


def test_the_http_listener_serves_guest_qr_pages_and_redirects_staff_pages(tmp_path):
    """QR guests' phones do not trust the restaurant CA (D-QR-01), so the
    plain-HTTP listener hands /t/... and the assets those pages load to the
    app -- and nothing else."""
    ca, _, _ = tavora_lan.ensure_certificates(tmp_path, ["till"], [])
    reached = []

    def guest_app(environ, start_response):
        reached.append(environ["PATH_INFO"])
        start_response("200 OK", [])
        return [b"app"]

    app = tavora_lan.device_setup_app(ca, 443, guest_app)
    statuses = {}
    for path in ("/t/abc", "/t/menu", "/static/css/app.css", "/branding/logo",
                 "/staff/orders", "/admin/tables/qr", "/login", "/tx", "/t"):
        app({"PATH_INFO": path, "HTTP_HOST": "till"}, lambda status, headers, p=path: statuses.__setitem__(p, status))
    assert reached == ["/t/abc", "/t/menu", "/static/css/app.css", "/branding/logo"]
    for path in ("/staff/orders", "/admin/tables/qr", "/login", "/tx", "/t"):
        assert statuses[path].startswith("301"), path


def test_a_guest_orders_over_plain_http_on_the_lan_address(app, tmp_path):
    """The whole QR flow through the real HTTP listener on this machine's
    LAN address: scan, cookie, menu."""
    from app.extensions import db
    from app.models.restaurant_profile import RestaurantProfile
    from app.services.tables import create_table
    import http.cookiejar

    db.create_all()
    table = create_table("L1", 2)
    db.session.add(RestaurantProfile(id=1, name="LAN Test", qr_ordering_enabled=True))
    db.session.commit()
    address = (tavora_lan.lan_addresses() or ["127.0.0.1"])[0]
    https_port, http_port = _free_port(), _free_port()
    servers = tavora_lan.start_lan_servers(app.wsgi_app, tmp_path, bind=address, https_port=https_port,
                                           http_port=http_port, threads=2)
    try:
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        page = opener.open(f"http://{address}:{http_port}/t/{table.qr_token}", timeout=10)
        assert page.status == 200 and page.url.endswith("/t/menu")
        assert "You're ordering from Table L1." in page.read().decode()
    finally:
        servers.stop()
