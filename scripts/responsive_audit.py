"""Responsive and accessibility audit harness for the UI redesign.

Why this exists
---------------
Verifying a layout at 390 px needs a 390 px viewport. Three obvious routes
are unavailable in a headless-ish automation environment:

* the browser window often cannot be resized below the screen width, and
  never above it;
* rendering a live page inside a narrow iframe is refused by Quick
  Junction's own anti-framing header -- and weakening that header to take
  a screenshot would be trading a real security control for a picture;
* ``window.open`` with a size is blocked by popup policy.

So this script does not try to resize anything. It takes a **snapshot** of
the real application -- the server's own rendered HTML for each page, for
each role, plus a copy of ``app/static`` -- and writes it to a throwaway
directory. A plain static server (no anti-framing header, because it is
not the application) then serves those files, and a harness page frames
them at whatever width is being tested.

What that buys, and what it does not:

* The HTML is the application's real output, including role-dependent
  navigation and server-rendered state. The CSS is the real stylesheet.
  The layout engine is real Chrome, and an iframe of width 390 gives the
  framed document a **real 390 px viewport**, so ``@media`` queries,
  container queries, flex and grid all resolve exactly as they would on a
  phone.
* It is **not** an interaction test. Links inside a snapshot go nowhere,
  and behaviour that needs a live server (submitting, polling, the theme
  switch writing to localStorage) is not exercised here. Those are covered
  by the live-browser pass and the test suite.

Nothing in the application is modified, and no security header is relaxed:
the anti-framing header still protects every live page. The snapshot is a
separate, static, read-only copy.

Usage::

    # with the dev server already running and seeded
    python scripts/responsive_audit.py --base http://127.0.0.1:5057 \\
        --out /path/to/scratch/snapshot

Then serve the output directory and point the harness at it::

    python -m http.server 5058 --directory /path/to/scratch/snapshot
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HTML = {"Accept": "text/html"}

#: One id per snapshot build, stamped onto every static asset URL.
BUILD = str(int(time.time()))
CSRF = re.compile(r'name="csrf_token"[^>]*value="([^"]+)"')

#: The critical screens named in the completion directive, by the role that
#: can reach them. `anon` is signed out.
PAGES: dict[str, list[tuple[str, str]]] = {
    "anon": [
        ("customer-home", "/"),
        ("customer-menu", "/menu"),
        ("auth-login", "/login"),
        ("auth-register", "/register"),
        ("auth-login-staff", "/login/staff"),
        ("error-404", "/this-page-does-not-exist"),
    ],
    "customer": [
        ("customer-dashboard", "/account/"),
        ("customer-cart", "/cart"),
        ("customer-checkout", "/checkout"),
        ("customer-orders", "/orders"),
        # Order 1 is the one the customer placed; order 2 is the staff
        # dine-in and 404s for this account, which is correct but makes a
        # useless snapshot.
        ("customer-order-detail", "/orders/1"),
        ("customer-payments", "/orders/payments"),
        ("customer-reservations", "/reservations"),
        ("customer-reservation-new", "/reservations/new"),
        ("customer-recommendations", "/recommendations"),
        ("customer-preferences", "/preferences"),
        ("customer-profile", "/account/profile"),
        ("customer-password", "/account/password"),
    ],
    "staff": [
        ("staff-dashboard", "/account/"),
        ("pos", "/staff/orders/new"),
        ("staff-queue", "/staff/orders"),
        ("staff-order-detail", "/staff/orders/1"),
        ("staff-order-dinein", "/staff/orders/2"),
        ("kitchen", "/staff/kitchen"),
        ("floor-plan", "/staff/tables"),
        ("staff-reservations", "/staff/reservations"),
        ("inventory", "/staff/inventory"),
        ("menu-availability", "/staff/menu"),
        ("receipt-58", "/staff/orders/2/receipt?paper=58mm"),
        ("receipt-80", "/staff/orders/2/receipt?paper=80mm"),
    ],
    "admin": [
        ("admin-dashboard", "/account/"),
        ("reports-sales", "/admin/reports"),
        ("reports-operations", "/admin/reports/operations"),
        ("reports-inventory", "/admin/reports/inventory"),
        ("menu-management", "/admin/menu"),
        ("menu-create", "/admin/menu/create"),
        ("admin-categories", "/admin/categories"),
        ("admin-accounts", "/admin/accounts"),
        ("admin-accounts-invite", "/admin/accounts/invite"),
        ("admin-staff", "/admin/staff"),
        ("admin-organization", "/admin/organization"),
        ("admin-payments", "/admin/payments"),
        ("admin-audit", "/admin/audit"),
        ("admin-assistant", "/admin/assistant"),
        ("admin-table-new", "/admin/tables/new"),
        ("admin-inventory-new", "/admin/inventory/new"),
        ("settings-restaurant", "/admin/settings/restaurant"),
        ("settings-reservations", "/admin/settings/reservations"),
        ("settings-pricing", "/admin/settings"),
    ],
}

PASSWORD = "demo-password-1"


def _opener():
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def _get(opener, base: str, path: str) -> tuple[int, str]:
    try:
        with opener.open(urllib.request.Request(base + path, headers=HTML), timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:          # 404 pages are pages too
        return e.code, e.read().decode("utf-8", "replace")


def sign_in(base: str, username: str, portal: str = ""):
    """Returns an opener holding the session, or None."""
    opener = _opener()
    status, page = _get(opener, base, "/login" + portal)
    token = CSRF.search(page)
    if status != 200 or not token:
        print(f"  ! cannot reach the sign-in page for {username}", file=sys.stderr)
        return None
    data = urllib.parse.urlencode(
        {"csrf_token": token.group(1), "username": username, "password": PASSWORD}
    ).encode()
    request = urllib.request.Request(base + "/login" + portal, data=data, headers=HTML)
    with opener.open(request, timeout=30) as r:
        if r.url.rstrip("/").endswith("/login"):
            print(f"  ! sign-in refused for {username}", file=sys.stderr)
            return None
    return opener


def snapshot(base: str, out: Path) -> dict:
    """Write every page for every role, plus a copy of the real static tree."""
    if out.exists():
        shutil.rmtree(out)
    (out / "pages").mkdir(parents=True)

    # The real stylesheets, scripts, fonts and images, so the snapshot is
    # same-origin with its own assets and nothing is blocked by CORS.
    shutil.copytree(REPO / "app" / "static", out / "static")

    written: dict[str, dict] = {}
    for role, pages in PAGES.items():
        if role == "anon":
            opener = _opener()
        else:
            portal = "" if role == "customer" else f"/{role}"
            opener = sign_in(base, role, portal)
            if opener is None:
                continue
        for name, path in pages:
            status, body = _get(opener, base, path)
            if status not in (200, 404):
                print(f"  ! {role}/{name} -> HTTP {status}", file=sys.stderr)
                continue
            # The application stamps each asset with its mtime. Those
            # exact numbers are meaningless here, but stripping the query
            # outright meant every snapshot build reused the browser's
            # cached stylesheet, and a sweep run after a CSS edit silently
            # measured the previous build. Each build gets one id instead,
            # so assets are re-fetched exactly once per snapshot and the
            # harness never has to swap an href mid-measurement.
            body = re.sub(r'(href|src)="(/static/[^"?]+)\?v=\d+"', rf'\1="\2?v={BUILD}"', body)
            target = out / "pages" / f"{role}--{name}.html"
            target.write_text(body, encoding="utf-8")
            written[f"{role}--{name}"] = {"role": role, "path": path, "status": status,
                                          "file": f"pages/{target.name}"}
            print(f"  {role:<9} {name:<24} {status}  {len(body):>7} bytes")

    (out / "manifest.json").write_text(json.dumps(written, indent=2), encoding="utf-8")
    # The harness that frames these at an exact width. It ships with the
    # repo so the audit is re-runnable, not rebuilt from memory each time.
    shutil.copy(REPO / "scripts" / "responsive_harness.html", out / "harness.html")
    shutil.copy(REPO / "scripts" / "a11y_probe.js", out / "a11y_probe.js")
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://127.0.0.1:5057")
    parser.add_argument("--out", required=True, help="throwaway snapshot directory")
    args = parser.parse_args()

    out = Path(args.out)
    print(f"snapshotting {args.base} -> {out}")
    written = snapshot(args.base, out)
    print(f"\n{len(written)} pages written")
    print(f"serve with: python -m http.server 5058 --directory {out}")
    return 0 if written else 1


if __name__ == "__main__":
    raise SystemExit(main())
