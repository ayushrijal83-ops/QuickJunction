"""Restaurant-network (LAN) access with no internet.

Other devices -- POS terminals, staff phones, the kitchen screen -- reach
TAVORA directly over the restaurant's own network:

* ``https://<server>:<TAVORA_HTTPS_PORT>`` (default 443): the application,
  over TLS, so passwords never cross the Wi-Fi in clear.
* ``http://<server>:<TAVORA_LAN_HTTP_PORT>`` (default 80): the device-setup
  page, the restaurant's certificate authority (CA) file, and the QR table
  ordering pages for guests (``/t/...`` plus the static files and logo they
  use) -- guests' phones do not trust the restaurant's CA (decision D-QR-01).
  Every other path, including every staff and admin page, redirects to HTTPS.

The CA is created on this server, once, and never leaves it except as its
public certificate. Each device installs that certificate once; after that
the server certificate (re-issued automatically when the server's name or
LAN address changes) is trusted with no warning. Nothing here needs the
internet, Cloudflare, or HQ.

The CA private key is kept in ``instance/tls`` (git-ignored, preserved on
upgrade). Losing it only means devices must install a new CA certificate.
"""

from __future__ import annotations

import datetime as dt
import html
import ipaddress
import socket
import threading
from pathlib import Path
from urllib.parse import quote

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

CA_FILE = "tavora-ca.crt"
CA_KEY_FILE = "tavora-ca.key"
CERT_FILE = "server.crt"
KEY_FILE = "server.key"
# Apple devices refuse server certificates valid for more than 825 days.
SERVER_CERT_DAYS = 800
RENEW_BEFORE_DAYS = 30


def lan_addresses() -> list[str]:
    """This computer's IPv4 addresses other than loopback."""
    found = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.add(info[4][0])
    except OSError:
        pass
    # The address the OS would route out of; no packet is sent by a UDP connect.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            found.add(probe.getsockname()[0])
    except OSError:
        pass
    return sorted(a for a in found if not ipaddress.ip_address(a).is_loopback)


def server_names() -> list[str]:
    host = socket.gethostname().lower()
    return [host, f"{host}.local", "localhost"]


def _write_key(path: Path, key) -> None:
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                       serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))


def _load_or_create_ca(tls_dir: Path, now: dt.datetime):
    ca_cert_path, ca_key_path = tls_dir / CA_FILE, tls_dir / CA_KEY_FILE
    if ca_cert_path.exists() and ca_key_path.exists():
        return (x509.load_pem_x509_certificate(ca_cert_path.read_bytes()),
                serialization.load_pem_private_key(ca_key_path.read_bytes(), None))
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"TAVORA Local CA ({socket.gethostname()})")])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                         content_commitment=False, key_encipherment=False,
                                         data_encipherment=False, key_agreement=False,
                                         encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256()))
    _write_key(ca_key_path, key)
    ca_cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert, key


def _needs_new_server_cert(cert_path: Path, names: list[str], ips: list[str], now: dt.datetime) -> bool:
    if not cert_path.exists():
        return True
    cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    if cert.not_valid_after_utc - now < dt.timedelta(days=RENEW_BEFORE_DAYS):
        return True
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    have_names = set(san.get_values_for_type(x509.DNSName))
    have_ips = {str(a) for a in san.get_values_for_type(x509.IPAddress)}
    return not (set(names) <= have_names and set(ips) <= have_ips)


def ensure_certificates(tls_dir: Path, names: list[str] | None = None,
                        ips: list[str] | None = None) -> tuple[Path, Path, Path]:
    """Create the CA once and (re)issue the server certificate when it is
    missing, close to expiry, or does not cover a current name or address.
    Returns (ca certificate, server certificate, server key) paths."""
    tls_dir.mkdir(parents=True, exist_ok=True)
    names = names if names is not None else server_names()
    ips = sorted(set((ips if ips is not None else lan_addresses()) + ["127.0.0.1"]))
    now = dt.datetime.now(dt.timezone.utc)
    ca_cert, ca_key = _load_or_create_ca(tls_dir, now)
    cert_path, key_path = tls_dir / CERT_FILE, tls_dir / KEY_FILE
    if _needs_new_server_cert(cert_path, names, ips, now):
        key = ec.generate_private_key(ec.SECP256R1())
        san = [x509.DNSName(n) for n in names] + [x509.IPAddress(ipaddress.ip_address(a)) for a in ips]
        cert = (x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0])]))
                .issuer_name(ca_cert.subject).public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - dt.timedelta(days=1))
                .not_valid_after(now + dt.timedelta(days=SERVER_CERT_DAYS))
                .add_extension(x509.SubjectAlternativeName(san), critical=False)
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                               critical=False)
                .sign(ca_key, hashes.SHA256()))
        _write_key(key_path, key)
        cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return tls_dir / CA_FILE, cert_path, key_path


def strip_forwarded_headers(wsgi_app):
    """Devices on the LAN talk to this listener directly, with no proxy in
    between, so any X-Forwarded-* header is the client's own invention.
    Dropping them stops a device spoofing its IP (which keys the login
    limiter and the audit log) even when TRUSTED_PROXY_COUNT is set for the
    Cloudflare tunnel on the loopback listener."""
    def app(environ, start_response):
        for key in [k for k in environ if k.startswith("HTTP_X_FORWARDED_") or k == "HTTP_FORWARDED"]:
            del environ[key]
        return wsgi_app(environ, start_response)
    return app


# What the plain-HTTP listener hands to the application: the guest QR pages and
# the assets they load. Nothing a staff account uses is on this list.
GUEST_HTTP_PREFIXES = ("/t/", "/static/", "/branding/logo")


def device_setup_app(ca_path: Path, https_port: int, guest_app=None):
    """The plain-HTTP listener: the CA certificate, a short setup page, the
    QR guest pages (when ``guest_app`` is given) and a redirect to HTTPS for
    everything else. Serves nothing secret."""
    def app(environ, start_response):
        path = environ.get("PATH_INFO", "/")
        if guest_app is not None and path.startswith(GUEST_HTTP_PREFIXES):
            return guest_app(environ, start_response)
        host = (environ.get("HTTP_HOST") or environ.get("SERVER_NAME", "")).split(":")[0]
        https = f"https://{host}" + ("" if https_port == 443 else f":{https_port}")
        if path == "/" + CA_FILE:
            body = ca_path.read_bytes()
            start_response("200 OK", [("Content-Type", "application/x-x509-ca-cert"),
                                      ("Content-Disposition", f'attachment; filename="{CA_FILE}"'),
                                      ("Content-Length", str(len(body)))])
            return [body]
        if path in ("/", "/device-setup"):
            body = _SETUP_PAGE.format(https=html.escape(https), ca=CA_FILE).encode()
            start_response("200 OK", [("Content-Type", "text/html; charset=utf-8"),
                                      ("Content-Length", str(len(body)))])
            return [body]
        # Re-encode: a decoded %0d%0a in the path must not become a header break.
        query = quote(environ.get("QUERY_STRING", ""), safe="=&;%+")
        location = https + quote(path, safe="/%") + (f"?{query}" if query else "")
        start_response("301 Moved Permanently", [("Location", location),
                                                  ("Content-Length", "0")])
        return [b""]
    return app


_SETUP_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Connect this device to TAVORA</title>
<style>body{{font:18px/1.5 system-ui,sans-serif;max-width:40em;margin:2em auto;padding:0 1em}}
a.button{{display:inline-block;padding:.8em 1.2em;margin:.3em 0;background:#1f4e79;color:#fff;border-radius:8px;text-decoration:none}}</style>
</head><body><h1>Connect this device to TAVORA</h1>
<p>Do this once on each phone, tablet or computer.</p>
<ol><li><a class="button" href="/{ca}">Download the restaurant certificate</a></li>
<li>Install it as a trusted certificate (see the LAN guide for Android, iPhone and Windows steps).</li>
<li><a class="button" href="{https}/">Open TAVORA</a> and add it to the home screen.</li></ol>
<p>Already done? Go straight to <a href="{https}/">{https}</a>.</p></body></html>"""


class LanServers:
    """The two LAN listeners, each on its own thread."""

    def __init__(self, servers):
        self.servers = servers

    def stop(self) -> None:
        for server in self.servers:
            server.stop()


def start_lan_servers(wsgi_app, tls_dir: Path, *, bind: str = "0.0.0.0", https_port: int = 443,
                      http_port: int | None = 80, threads: int = 16) -> LanServers:
    from cheroot import wsgi
    from cheroot.ssl.builtin import BuiltinSSLAdapter

    ca_path, cert_path, key_path = ensure_certificates(tls_dir)
    https = wsgi.Server((bind, https_port), strip_forwarded_headers(wsgi_app), numthreads=threads)
    https.ssl_adapter = BuiltinSSLAdapter(str(cert_path), str(key_path))
    servers = [https]
    if http_port:
        servers.append(wsgi.Server((bind, http_port),
                                   device_setup_app(ca_path, https_port, strip_forwarded_headers(wsgi_app)),
                                   numthreads=max(2, threads // 2)))
    for server in servers:
        server.prepare()  # binds now, so a port already in use fails loudly here
        threading.Thread(target=server.serve, daemon=True, name=f"lan-{server.bind_addr[1]}").start()
    return LanServers(servers)
