"""Markup defects the UI redesign introduced or left behind, found in the
browser during the UI completion pass (2026-11-22) and pinned here.

Two separate regressions, both about ``csrf_token`` in a template:

1. **An unguarded call 500s whenever CSRF is disabled.** The redesign
   changed ``{{ form.csrf_token }}`` to ``{{ form.csrf_token(id=False) }}``
   in fourteen templates to stop duplicate ``id="csrf_token"`` attributes.
   But ``WTF_CSRF_ENABLED = False`` -- which is how the whole test suite
   runs -- means ``FlaskForm`` never creates the field, so the name is
   Jinja's ``Undefined``. Printing Undefined yields an empty string;
   *calling* it raises ``UndefinedError``. Every route rendering one of
   those templates returned 500, which is what 121 suite failures were.

2. **Duplicate element ids.** A form macro rendered once per menu card or
   once per order line emits the same ``id="csrf_token"`` many times over.
   ``label[for]`` and ``aria-labelledby`` resolve to whichever element
   comes first, so duplicate ids are an accessibility defect and not only
   an HTML-validity one. The customer menu carried seventeen.

The first test is a source sweep, so a template added later is covered
without anyone remembering this module exists. The second renders real
pages and counts ids in the output, which is the only way to catch a
duplicate produced by a loop.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest

from tests.authz_baseline_world import build_world, sign_in

TEMPLATES = Path(__file__).resolve().parents[1] / "app" / "templates"
HTML = {"Accept": "text/html"}

#: ``{{ anything.csrf_token(...) }}`` -- a call, not a plain print.
CSRF_CALL = re.compile(r"\{\{\s*([A-Za-z_][\w]*)\.csrf_token\s*\(")

#: ``id="..."`` in rendered output. Good enough: the templates never build
#: an id from a quoted expression.
ID_ATTR = re.compile(r"""\bid=["']([^"']+)["']""")


def _templates():
    for path in sorted(TEMPLATES.rglob("*.html")):
        yield path.relative_to(TEMPLATES).as_posix(), path.read_text(encoding="utf-8")


def test_every_csrf_token_call_is_guarded():
    """A bare ``form.csrf_token(...)`` raises when CSRF is disabled.

    The guard is the inline conditional: ``{{ f.csrf_token(id=False) if
    f.csrf_token }}``. Undefined is falsy, so the call is skipped and the
    expression renders empty -- exactly what the plain print used to do.
    """
    unguarded = []
    for rel, body in _templates():
        for match in CSRF_CALL.finditer(body):
            var = match.group(1)
            line_start = body.rfind("\n", 0, match.start()) + 1
            line_end = body.find("\n", match.end())
            line = body[line_start: line_end if line_end != -1 else len(body)]
            if f"if {var}.csrf_token" not in line:
                unguarded.append(f"{rel}: {line.strip()}")
    assert not unguarded, (
        "these call csrf_token without a guard, so the route 500s whenever "
        "WTF_CSRF_ENABLED is false:\n  " + "\n  ".join(unguarded)
    )


#: (path, which signed-in account). Pages that render a form more than
#: once, which is where a duplicate id comes from.
REPEATED_FORM_PAGES = [
    ("/menu", None),
    ("/menu", "customer"),
    ("/cart", "customer"),
    ("/staff/kitchen", "staff"),
    ("/staff/tables", "staff"),
    ("/staff/orders/new", "staff"),
    ("/staff/menu", "staff"),
    ("/admin/accounts", "admin"),
]


@pytest.mark.parametrize("path,account", REPEATED_FORM_PAGES)
def test_rendered_pages_have_no_duplicate_element_ids(app, client, path, account):
    with app.app_context():
        world = build_world()
        user = world.accounts[account] if account else None
        sign_in(client, user)

    response = client.get(path, headers=HTML)
    assert response.status_code == 200, f"{path} -> {response.status_code}"

    counts = Counter(ID_ATTR.findall(response.get_data(as_text=True)))
    duplicates = {name: n for name, n in counts.items() if n > 1}
    assert not duplicates, f"{path} repeats these ids: {duplicates}"
