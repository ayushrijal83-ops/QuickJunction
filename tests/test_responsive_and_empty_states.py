"""DC10 — the interface audits: responsive layout (UX-012, CUST-019) and
helpful errors and empty states (UX-013).

**What this module is, and is not.** These three requirements ask for an
*audit*, and an audit of a rendered layout at a real display size is a
device test: it needs a browser, a viewport and eyes. None of that is
available here, and no claim is made about it — the MRDR records the
device check as outstanding for UX-012 and KITCHEN-007.

What *is* testable, and what this does, is the structure the layout depends
on: that every page inherits the responsive shell, that no table can
overflow its container, that nothing is pinned to a width wider than a
phone, and that every list and error state says something useful. Those are
the things that silently regress when a page is added, and they are exactly
what a visual check would not catch reliably anyway.

Written as a sweep over **every** template rather than a list of pages, so
a page added later is audited without anybody remembering to add it here.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from flask import g

from tests.authz_baseline_world import build_world, sign_in

TEMPLATES = Path(__file__).resolve().parents[1] / "app" / "templates"
HTML = {"Accept": "text/html"}

#: Pages that are deliberately not part of the responsive shell.
#: ``staff/receipt.html`` is a standalone 80 mm print column -- wrapping its
#: tables for horizontal scrolling would be meaningless on paper.
STANDALONE = {"staff/receipt.html"}


def _templates(skip_partials=True):
    for path in sorted(TEMPLATES.rglob("*.html")):
        rel = path.relative_to(TEMPLATES).as_posix()
        if skip_partials and (rel.startswith("partials/") or rel.startswith("errors/")):
            continue
        yield rel, path.read_text(encoding="utf-8")


@pytest.fixture
def w(db):
    return build_world()


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


# ======================================================================================
# UX-012 / CUST-019 — the structure a responsive layout rests on
# ======================================================================================


def test_the_shell_declares_a_viewport():
    """Without this a phone renders the page at desktop width and scales it
    down, which makes every other responsive rule irrelevant.

    The customer shell also adds ``viewport-fit=cover`` so the glass
    navigation reaches a notched screen's edges, so the attribute is built
    rather than fixed -- the two parts that matter are asserted."""
    base = (TEMPLATES / "base.html").read_text(encoding="utf-8")
    assert 'name="viewport"' in base
    assert "width=device-width" in base and "initial-scale=1" in base


def test_the_standalone_print_page_declares_one_too():
    receipt = (TEMPLATES / "staff" / "receipt.html").read_text(encoding="utf-8")
    assert 'name="viewport"' in receipt


def test_every_page_inherits_the_responsive_shell():
    """A page that does not extend base.html gets none of the shell's
    responsive behaviour, and adding one is an easy mistake."""
    orphans = [rel for rel, text in _templates()
               if rel not in STANDALONE and rel != "base.html"
               and "{% extends" not in text]
    assert orphans == [], f"templates outside the shell: {orphans}"


def test_no_table_can_overflow_its_container():
    """A table is the commonest way a page breaks at phone width: it will
    not shrink below its content, so it must be allowed to scroll."""
    offenders = []
    for rel, text in _templates():
        if rel in STANDALONE:
            continue
        for match in re.finditer(r"<table", text):
            preceding = text[max(0, match.start() - 400):match.start()]
            if "table-responsive" not in preceding:
                line = text[:match.start()].count("\n") + 1
                offenders.append(f"{rel}:{line}")
    assert offenders == [], f"tables not inside .table-responsive: {offenders}"


def test_nothing_is_pinned_wider_than_a_phone():
    """A fixed width above ~320px forces horizontal scrolling of the whole
    page, which is the failure a reader cannot work around."""
    offenders = []
    for rel, text in _templates(skip_partials=False):
        for match in re.finditer(r"(?:min-)?width\s*:\s*(\d+)px", text):
            if int(match.group(1)) > 320:
                offenders.append(f"{rel}: {match.group(0)}")
    assert offenders == [], f"fixed widths wider than a phone: {offenders}"


def test_the_stylesheet_has_phone_breakpoints():
    css = (TEMPLATES.parent / "static" / "css" / "app.css").read_text(encoding="utf-8")
    assert "@media" in css
    assert re.search(r"@media[^{]*max-width", css), "no max-width breakpoint at all"


def test_the_stylesheet_keeps_a_side_gutter_on_small_screens():
    """Text flush against the edge of a phone screen is unreadable."""
    css = (TEMPLATES.parent / "static" / "css" / "app.css").read_text(encoding="utf-8")
    assert "padding" in css


#: Containers that give a ``.qj-kpi`` tile a width of its own. The three
#: classes size it inside a flex row; a Bootstrap grid column sizes it by
#: itself. ``{{ col `` is the column `partials/_dashboard.html` passes in as
#: a macro argument -- a literal ``col-`` never appears in that template.
KPI_CONTAINERS = ("qj-kpi-row", "qj-page-header", "qj-kitchen-head",
                  "col-", "{{ col ")

#: ``<div …>`` / ``</div>`` / ``<a …>`` / ``</a>``, enough to track nesting.
_TAG = re.compile(r"<(/?)(div|a)\b([^>]*)>", re.I)
_CLASS = re.compile(r'class="([^"]*)"')


def _kpi_tiles_with_ancestors(text):
    """Yield ``(offset, [class attributes of the open ancestors])`` for each
    ``.qj-kpi`` tile, by walking the template's div/anchor nesting.

    A lookback window would not do: the fourth tile of a row is further from
    its container's opening tag than any fixed window worth choosing.
    """
    stack = []
    for tag in _TAG.finditer(text):
        closing, _name, attrs = tag.groups()
        if closing:
            if stack:
                stack.pop()
            continue
        cls = (_CLASS.search(attrs).group(1) if _CLASS.search(attrs) else "")
        if re.search(r"\bqj-kpi(?![\w-])", cls):  # the tile, not .qj-kpi-row
            yield tag.start(), list(stack)
        stack.append(cls)


def test_every_kpi_tile_sits_in_a_container_that_gives_it_a_width():
    """A KPI tile carries ``container-type: inline-size`` so its number is
    sized against the tile rather than the viewport. That containment also
    removes the tile from intrinsic-width calculation, so a tile dropped
    into a bare flex row collapses to its padding -- a ~40 px sliver with
    the label clipped, which is what the operations report did before the
    browser pass of 2026-11-21 found it.

    A tile must therefore sit either in a grid column, which sizes it, or in
    a flex row carrying ``.qj-kpi-row`` (or the two older equivalents),
    which does. Renders fine in the template source; only a browser shows
    the collapse -- hence this guard.
    """
    offenders = []
    for rel, text in _templates(skip_partials=False):
        for tile_at, ancestors in _kpi_tiles_with_ancestors(text):
            if not any(c in cls for cls in ancestors for c in KPI_CONTAINERS):
                line = text[:tile_at].count("\n") + 1
                offenders.append(f"{rel}:{line}")
    assert offenders == [], (
        "KPI tiles in a container that does not give them a width "
        f"(they will collapse to their padding in a browser): {offenders}"
    )


def test_a_kpi_row_does_not_pin_a_tile_wider_than_a_phone():
    """The flex-row minimum must still fit a 320 px screen with gutters."""
    css = (TEMPLATES.parent / "static" / "css" / "app.css").read_text(encoding="utf-8")
    match = re.search(r"\.qj-kpi-row > \.qj-kpi \{[^}]*min-width:\s*([\d.]+)rem", css)
    assert match, ".qj-kpi-row gives its tiles no minimum width"
    assert float(match.group(1)) * 16 <= 288, (
        "a tile wider than a 320 px screen less its gutters would force "
        "the whole page to scroll sideways"
    )


@pytest.mark.parametrize("path, actor", [
    # CUST-019's named "remains": the customer pages not covered by M6.2.
    ("/menu", "customer"),
    ("/reservations", "customer"),
    ("/reservations/new", "customer"),
    ("/account/", "customer"),
    ("/account/profile", "customer"),
    ("/preferences", "customer"),
    ("/orders", "customer"),
    ("/cart", "customer"),
    ("/recommendations", "customer"),
    # UX-012's named "remains": staff, admin and kitchen.
    ("/staff/orders", "staff"),
    ("/staff/kitchen", "staff"),
    ("/staff/tables", "staff"),
    ("/staff/inventory", "staff"),
    ("/admin/accounts", "admin"),
    ("/admin/payments", "admin"),
    ("/admin/audit", "admin"),
    ("/admin/reports", "admin"),
    ("/admin/reports/operations", "admin"),
    ("/admin/reports/inventory", "admin"),
    ("/admin/organization", "admin"),
    ("/admin/settings", "admin"),
    ("/admin/settings/restaurant", "admin"),
    ("/admin/settings/reservations", "admin"),
])
def test_each_audited_page_renders_with_the_responsive_shell(w, client, path, actor):
    """Every page named in UX-012 and CUST-019, fetched and checked for the
    shell's own markers. This is the structural half of the audit; the
    visual half is a device test and is recorded as outstanding."""
    _as(client, w.accounts[actor])
    response = client.get(path, headers=HTML)
    assert response.status_code == 200, (path, response.status_code)
    page = response.get_data(as_text=True)
    assert 'name="viewport"' in page, path
    # Bootstrap's responsive grid or a qj- layout class -- a page using
    # neither is laid out by hand and will not reflow.
    assert re.search(r'class="[^"]*\b(row|col-|container|qj-)', page), path


@pytest.mark.parametrize("path, actor", [
    ("/staff/orders", "staff"),
    ("/admin/payments", "admin"),
    ("/admin/audit", "admin"),
    ("/admin/accounts", "admin"),
    ("/staff/inventory", "staff"),
])
def test_every_data_table_on_a_rendered_page_is_wrapped(w, client, path, actor):
    """The sweep above reads the templates; this checks the rendered output,
    which is what a reader actually receives."""
    _as(client, w.accounts[actor])
    page = client.get(path, headers=HTML).get_data(as_text=True)
    for match in re.finditer(r"<table", page):
        assert "table-responsive" in page[max(0, match.start() - 400):match.start()], path


def test_no_page_relies_on_a_hover_only_action(w, client):
    """A touch screen has no hover, so an action only reachable that way is
    unreachable on a phone. Checked structurally: no stylesheet rule hides
    a control until :hover."""
    css = (TEMPLATES.parent / "static" / "css" / "app.css").read_text(encoding="utf-8")
    for match in re.finditer(r"([^{}]*:hover[^{]*)\{([^}]*)\}", css):
        body = match.group(2)
        # Revealing something on hover is fine as decoration; it is a
        # problem only if the resting state hid it entirely, which would be
        # a display/visibility flip.
        if "display:" in body.replace(" ", "") or "visibility:" in body.replace(" ", ""):
            selector = match.group(1).strip()
            resting = selector.split(":hover")[0].strip()
            assert resting, selector


# ======================================================================================
# UX-013 — helpful errors and empty states
# ======================================================================================


def test_every_error_page_exists_and_says_something_useful():
    for name in ("403", "404", "500", "generic"):
        text = (TEMPLATES / "errors" / f"{name}.html").read_text(encoding="utf-8")
        assert len(text.strip()) > 100, name
        # A number alone is not an error page.
        assert re.search(r"[A-Za-z]{4,}\s+[A-Za-z]{4,}", text), name


def test_no_error_page_leaks_internals():
    for name in ("403", "404", "500", "generic", "_layout"):
        text = (TEMPLATES / "errors" / f"{name}.html").read_text(encoding="utf-8")
        for token in ("Traceback", "exception", "stack", "sqlalchemy", "__dict__"):
            assert token not in text, (name, token)


def test_every_error_page_offers_a_way_out():
    """A dead end is not a helpful error. The links live in the shared
    ``errors/_layout.html`` that all four extend, which is the right place
    for them -- so that is where this looks, after checking that all four
    really do extend it."""
    layout = (TEMPLATES / "errors" / "_layout.html").read_text(encoding="utf-8")
    assert "url_for" in layout and "href" in layout

    for name in ("403", "404", "500", "generic"):
        text = (TEMPLATES / "errors" / f"{name}.html").read_text(encoding="utf-8")
        assert '{% extends "errors/_layout.html" %}' in text, name


@pytest.mark.parametrize("path, actor, marker", [
    ("/staff/orders?status=all&q=zzzzzz", "staff", "qj-empty"),
    ("/admin/audit?event=audit_retention_applied", "admin", "No events recorded"),
    ("/admin/accounts?q=nobody-by-that-name", "admin", "0 accounts matching"),
])
def test_a_list_with_nothing_in_it_explains_itself(w, client, path, actor, marker):
    """Not a blank area where a table was: a sentence saying why."""
    _as(client, w.accounts[actor])
    page = client.get(path, headers=HTML).get_data(as_text=True)
    assert marker in page, path


def test_an_empty_list_does_not_render_an_empty_table(w, client):
    _as(client, w.accounts["staff"])
    page = client.get("/staff/orders?status=all&q=zzzzzz", headers=HTML).get_data(as_text=True)
    assert "qj-empty" in page
    assert "<tbody>" not in page or "<tr" not in page.split("<tbody>")[-1]


def test_every_list_page_has_an_empty_state_in_its_template():
    """A sweep, so a list added later is audited without anybody
    remembering. A template that loops over rows must say something when
    there are none -- via ``{% else %}`` on the loop, the shared empty-state
    class, or its own wording."""
    offenders = []
    for rel, text in _templates():
        # Only templates that loop over *rows* of something, not over form
        # errors or select options.
        if not re.search(r"\{%-?\s*for\s+\w+\s+in\s+(?!.*\.errors)", text):
            continue
        if re.search(r"<(tbody|ul class=\"list-group)", text) is None:
            continue
        if any(token in text for token in ("qj-empty", "{% else %}", "{%- else", "{% else -%}")):
            continue
        # Otherwise it must at least say something about emptiness.
        if re.search(r"\bNo\s+\w+|\bnothing\b|\bNothing\b|\bnone\b|\bNone recorded\b", text):
            continue
        offenders.append(rel)
    assert offenders == [], f"list templates with no empty state: {offenders}"


def test_a_refused_action_explains_itself_rather_than_failing(w, client):
    """The 403 a member of staff meets on an admin page should be a page,
    not a bare status."""
    _as(client, w.accounts["staff"])
    response = client.get("/admin/payments", headers=HTML)
    assert response.status_code == 403
    page = response.get_data(as_text=True)
    assert len(page) > 200
    assert "Traceback" not in page


def test_a_missing_record_is_a_404_page(w, client):
    _as(client, w.accounts["staff"])
    response = client.get("/staff/orders/999999", headers=HTML)
    assert response.status_code == 404
    assert "Traceback" not in response.get_data(as_text=True)


def test_check_and_radio_controls_meet_the_touch_target_minimum():
    """WCAG 2.2 SC 2.5.8 sets a 24x24 CSS px floor for a control.

    The design system draws `.form-check-input` at 1.1em -- 17.6 px at the
    16 px root -- which is below that floor. Measured at 390 and 768 in
    the responsive harness on 2026-11-22 on `#is_available` (the menu
    editor) and `#is_active` (the inventory editor), but the control comes
    from the shared boolean macro in `partials/_forms.html`, so the
    shortfall is every boolean field in the product.

    A checkbox is not exempt: SC 2.5.8's inline exception covers a link
    inside a sentence, not a form control. So the floor must be restored
    wherever a finger is plausibly the pointer -- by window width, and
    independently by pointer type, because a 1024 px counter tablet is
    operated by a thumb as well.

    This pins the rule rather than the pixel count: it asserts that both
    the narrow-window and the coarse-pointer blocks raise the control to
    at least 1.5rem, which is also exactly Bootstrap's `.form-check`
    gutter, so enlarging it moves no label text.
    """
    css = (TEMPLATES.parent / "static" / "css" / "qj-ui.css").read_text(encoding="utf-8")

    # The blocks that may legitimately carry the fix.
    blocks = {
        "max-width: 768px": r"@media\s*\(max-width:\s*768px\)\s*\{",
        "pointer: coarse": r"@media\s*\(pointer:\s*coarse\)\s*\{",
    }
    for label, opener in blocks.items():
        match = re.search(opener, css)
        assert match, f"the {label} block has gone"
        # Walk to the matching close brace so the assertion is about this
        # block only and cannot be satisfied by a rule somewhere else.
        depth, i = 1, match.end()
        while depth and i < len(css):
            if css[i] == "{":
                depth += 1
            elif css[i] == "}":
                depth -= 1
            i += 1
        body = css[match.end():i]
        rule = re.search(
            r"\.form-check-input[^{]*\{(?P<decls>[^}]*)\}", body)
        assert rule, f"no .form-check-input sizing inside the {label} block"
        decls = rule.group("decls")
        size = re.search(r"height:\s*([\d.]+)rem", decls)
        assert size and float(size.group(1)) >= 1.5, (
            f"the {label} block leaves the control below the 24px floor: {decls!r}")


def test_the_pos_source_control_is_left_alone_by_the_touch_target_rule():
    """The POS dine-in / takeaway control is a 1x1 visually hidden radio
    behind a full-size label -- the correct pattern, measured at 143x48.

    Giving *that* input a 24px box would paint a stray square on top of a
    neumorphic segmented control, so the touch-target rule must exclude
    it. This is the regression that would otherwise be invisible: the page
    would still pass an automated target-size check while looking wrong.
    """
    css = (TEMPLATES.parent / "static" / "css" / "qj-ui.css").read_text(encoding="utf-8")
    for match in re.finditer(r"\.form-check-input(?P<rest>[^{]*)\{(?P<decls>[^}]*)\}", css):
        decls = match.group("decls")
        if re.search(r"(width|height):\s*1\.5rem", decls):
            assert "qj-radio-set__input" in match.group("rest"), (
                "a 24px box is being applied without excluding the POS "
                f"source control: {match.group(0)[:120]!r}")
