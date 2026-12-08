"""Real-HTTP smoke test against a running TAVORA server.

Why this exists
---------------
The whole test suite drives the application through Flask's **test client**,
which never opens a socket. That leaves a band of behaviour no test covers,
because it only exists when a real server is running:

* response headers as actually sent on the wire (the CSP, anti-framing and
  `nosniff` headers are asserted here against the real response);
* session cookies through a real cookie jar, across a real sign-in POST
  with a real CSRF token;
* static files served from disk -- including the vendored Bootstrap, whose
  path is easy to break in a template and which no unit test would notice;
* redirects as a browser would meet them.

It is not a browser: it does not execute JavaScript, lay anything out, or
prove a page is legible. Browser and device verification remain outstanding
(docs/TECHNICAL_RISKS.md section 6).

**One trap worth knowing**, because it produced a false "security failure"
the first time this ran: a client that follows redirects turns the
authorization check for a guarded page into HTTP 200 on /login, which looks
exactly like the page having been served. The guarded-page check below
therefore uses an opener that refuses to follow redirects, and asserts the
3xx and its Location.

What it needs
-------------
A server running against a **throwaway** database, seeded by
`scripts/seed_demo.py` (whose demo accounts this signs in with). Never point
it at a real installation: it signs in and loads every page.

    # a scratch database, migrated and seeded
    DATABASE_URL="sqlite:///C:/temp/smoke.db" APP_ENV=development         python -m flask --app run.py db upgrade
    DATABASE_URL="sqlite:///C:/temp/smoke.db" APP_ENV=development         python scripts/seed_demo.py
    DATABASE_URL="sqlite:///C:/temp/smoke.db" APP_ENV=development         python -m flask --app run.py run --port 5055 --host 127.0.0.1

    python scripts/http_smoke.py http://127.0.0.1:5055

Exits non-zero and lists every failure. Last run: 2026-11-21, **55 checks,
all passed**, server log clean (no 5xx, no traceback).
"""
from __future__ import annotations

import http.cookiejar
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:5055"

CSRF = re.compile(r'name="csrf_token"[^>]*value="([^"]+)"')
TITLE = re.compile(r"<title>(.*?)</title>", re.S)

PUBLIC = ["/", "/menu", "/login", "/register", "/health", "/cart"]

AS_CUSTOMER = ["/account/", "/account/password", "/account/profile", "/orders",
               "/orders/payments", "/preferences", "/recommendations", "/reservations",
               "/reservations/new", "/checkout"]

AS_STAFF = ["/staff/orders", "/staff/orders/new", "/staff/kitchen", "/staff/menu",
            "/staff/inventory"]

AS_ADMIN = ["/admin/menu", "/admin/categories", "/admin/staff", "/admin/accounts",
            "/admin/audit", "/admin/payments", "/admin/reports",
            "/admin/reports/inventory", "/admin/reports/operations", "/admin/settings",
            "/admin/settings/restaurant", "/admin/settings/reservations",
            "/admin/organization", "/admin/assistant", "/admin/inventory/new",
            "/admin/tables/new", "/admin/menu/create"]

# Headers every HTML response must carry (app/utils/headers.py).
REQUIRED_HEADERS = {
    "Content-Security-Policy": "script-src 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": None,
}

failures: list[str] = []
checked = 0


def client():
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar)), jar


def get(opener, path, expect=200):
    global checked
    checked += 1
    url = BASE + path
    try:
        with opener.open(urllib.request.Request(url, headers={"Accept": "text/html"}), timeout=30) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        if e.code != expect:
            failures.append(f"GET {path} -> HTTP {e.code} (wanted {expect})")
        return e.code, dict(e.headers), body
    except Exception as exc:
        failures.append(f"GET {path} -> {type(exc).__name__}: {exc}")
        return None, {}, ""


def check_page(opener, path, label):
    status, headers, body = get(opener, path)
    if status is None:
        return
    if status != 200:
        failures.append(f"[{label}] GET {path} -> HTTP {status}")
        return
    if "text/html" in headers.get("Content-Type", ""):
        for header, must_contain in REQUIRED_HEADERS.items():
            value = headers.get(header)
            if value is None:
                failures.append(f"[{label}] {path} missing header {header}")
            elif must_contain and must_contain not in value:
                failures.append(f"[{label}] {path} header {header} lacks {must_contain!r}")
        # The CSP forbids inline script; a page carrying one would be broken in a browser.
        if re.search(r"<script(?![^>]*\ssrc=)[^>]*>\s*\S", body):
            failures.append(f"[{label}] {path} contains an inline <script> (CSP is script-src 'self')")
        if "onclick=" in body or "onsubmit=" in body:
            failures.append(f"[{label}] {path} contains an inline event handler")
        if "Traceback (most recent call last)" in body:
            failures.append(f"[{label}] {path} rendered a traceback")
    return body


def sign_in(username, password):
    opener, _ = client()
    status, _, body = get(opener, "/login")
    if status != 200:
        failures.append(f"sign-in: /login -> HTTP {status}")
        return None
    token = CSRF.search(body)
    if not token:
        failures.append("sign-in: no csrf_token on /login")
        return None
    data = urllib.parse.urlencode({
        "csrf_token": token.group(1), "username": username, "password": password}).encode()
    try:
        with opener.open(urllib.request.Request(
                BASE + "/login", data=data, headers={"Accept": "text/html"}), timeout=30) as r:
            landed = r.geturl()
    except urllib.error.HTTPError as e:
        failures.append(f"sign-in {username}: HTTP {e.code}")
        return None
    if landed.endswith("/login"):
        failures.append(f"sign-in {username}: still on /login (credentials rejected)")
        return None
    return opener


print(f"target: {BASE}\n")

anon, _ = client()
print("-- public pages (signed out)")
for path in PUBLIC:
    check_page(anon, path, "anon")

print("-- protected pages must redirect an anonymous client, not serve them")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_plain = urllib.request.build_opener(_NoRedirect)
for guarded in ("/admin/audit", "/admin/accounts", "/admin/payments", "/staff/orders"):
    # Redirects must NOT be followed here: a client that follows one lands on
    # /login with HTTP 200, which looks exactly like the page being served.
    try:
        with _plain.open(urllib.request.Request(
                BASE + guarded, headers={"Accept": "text/html"}), timeout=20) as r:
            failures.append(f"SECURITY: {guarded} served to an anonymous client (HTTP {r.status})")
    except urllib.error.HTTPError as e:
        if e.code not in (301, 302, 303, 307, 308):
            failures.append(f"{guarded} -> HTTP {e.code} for an anonymous client (wanted a redirect)")
        elif "/login" not in (e.headers.get("Location") or ""):
            failures.append(f"{guarded} redirected to {e.headers.get('Location')!r}, not /login")
    checked += 1

print("-- /readyz stays invisible to an unauthorised caller (deliberate 404, not 401)")
try:
    with _plain.open(urllib.request.Request(BASE + "/readyz"), timeout=20) as r:
        failures.append(f"/readyz answered HTTP {r.status} to an unauthorised caller; "
                        "app/routes/readiness.py returns 404 on purpose so its existence is not disclosed")
except urllib.error.HTTPError as e:
    if e.code != 404:
        failures.append(f"/readyz -> HTTP {e.code} for an unauthorised caller (wanted 404)")
checked += 1

for user, paths in (("customer", AS_CUSTOMER), ("staff", AS_STAFF), ("admin", AS_ADMIN)):
    print(f"-- as {user}")
    opener = sign_in(user, "demo-password-1")
    if opener is None:
        continue
    for path in paths:
        check_page(opener, path, user)

print("-- the receipt, on both paper widths (D-POS-02)")
staff = sign_in("staff", "demo-password-1")
if staff is not None:
    _, _, queue = get(staff, "/staff/orders?status=all")
    order_ids = re.findall(r"/staff/orders/(\d+)", queue or "")
    if not order_ids:
        print("   (no orders in the seeded data; receipt not exercised)")
    else:
        oid = order_ids[0]
        for arg, expect_css in (("", "size: 80mm auto"), ("?paper=58mm", "size: 58mm auto"),
                                ("?paper=80mm", "size: 80mm auto")):
            body = check_page(staff, f"/staff/orders/{oid}/receipt{arg}", "staff")
            if body and expect_css not in body:
                failures.append(f"receipt{arg}: expected {expect_css!r} in the stylesheet")

print("-- static assets are served from disk")
for asset in ("/static/css/app.css", "/static/js/receipt.js",
              "/static/vendor/bootstrap.min.css",
              "/static/vendor/bootstrap-icons/bootstrap-icons.min.css"):
    status, headers, _ = get(anon, asset)
    if status != 200:
        failures.append(f"static {asset} -> HTTP {status}")

print(f"\nrequests: {checked}")
if failures:
    print(f"FAILURES ({len(failures)}):")
    for f in failures:
        print("   -", f)
    sys.exit(1)
print("all checks passed")
