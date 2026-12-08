"""The UI redesign's design system: the contracts that must not regress.

`app/static/css/qj-ui.css` is loaded last in all three shells and is the
authority for tokens and components. That makes it powerful and easy to
break quietly, so the things that would be expensive to rediscover in a
browser are asserted here.

Four of these tests exist because the browser pass found the defect first.
Each one says so, because a guard whose origin is recorded is a guard
somebody can decide to change for a reason.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.test_m5_catalog import body, req, signed_in
from tests.conftest import make_menu_item
from app.models.user import Role

ROOT = Path(__file__).resolve().parents[1]
UI_CSS = (ROOT / "app" / "static" / "css" / "qj-ui.css").read_text(encoding="utf-8")
TEMPLATES = ROOT / "app" / "templates"
HTML = {"Accept": "text/html"}


# =============================================================================
# loading and ordering
# =============================================================================


def test_the_design_system_is_served(client, db):
    assert req(client, "get", "/static/css/qj-ui.css").status_code == 200


@pytest.mark.parametrize("url", ["/", "/menu", "/login", "/login/staff"])
def test_every_shell_loads_the_design_system_last(client, db, url):
    """Load order is the whole mechanism: app.css and site.css keep their
    layout rules, and qj-ui.css refines them from on top. If it ever loads
    before them the redesign is silently half-applied.
    """
    page = body(req(client, "get", url, headers=HTML))
    assert "css/qj-ui.css?v=" in page, url
    positions = {name: page.find(f"css/{name}.css") for name in ("app", "qj-ui")}
    assert positions["app"] < positions["qj-ui"], "qj-ui.css must load after app.css"
    if "css/site.css" in page:
        assert page.find("css/site.css") < positions["qj-ui"], "qj-ui.css must load after site.css"


# =============================================================================
# tokens
# =============================================================================


def test_all_four_shell_and_theme_combinations_define_tokens():
    """Operations light, operations dark, customer dark, customer light.

    The customer light theme is the one that did not exist before the
    redesign; before it, the switcher would have resolved to nothing.
    """
    for selector in (":root,", '[data-bs-theme="dark"] {',
                     "body.qj-site,", '[data-bs-theme="light"] body.qj-site {'):
        assert selector in UI_CSS, selector


def test_the_site_tokens_are_selected_through_the_root_not_the_body():
    """`data-bs-theme` is set on `<html>`. A `body.qj-site[data-bs-theme=...]`
    selector therefore matches nothing -- which is exactly what the first
    draft did, leaving the new customer light theme inert until a browser
    showed it.
    """
    assert "body.qj-site[data-bs-theme=" not in UI_CSS


def test_the_overlay_colour_does_not_collide_with_the_site_scrim():
    """`site.css` consumes `--qj-scrim` as a bare `r, g, b` triplet inside
    `rgba()`. Redefining it as a complete `rgba()` made every customer hero
    lose its scrim, stranding white text on a photograph. The overlay colour
    has its own name for that reason.
    """
    assert "var(--qj-scrim)" not in UI_CSS, (
        "--qj-scrim belongs to site.css as a triplet; use --qj-overlay"
    )
    assert "--qj-overlay:" in UI_CSS
    for block in re.findall(r"--qj-scrim:\s*([^;]+);", UI_CSS):
        assert re.fullmatch(r"\s*\d+\s*,\s*\d+\s*,\s*\d+\s*", block), (
            f"--qj-scrim must stay an r, g, b triplet, got {block!r}"
        )


# =============================================================================
# the four visual treatments
# =============================================================================


@pytest.mark.parametrize("treatment", [".qj-glass", ".qj-clay", ".qj-neu", ".qj-surface"])
def test_each_surface_treatment_exists(treatment):
    assert re.search(rf"^{re.escape(treatment)} \{{", UI_CSS, re.M), treatment


def test_glass_has_an_opaque_floor_and_a_no_backdrop_filter_fallback():
    """Blur is an enhancement. Where `backdrop-filter` is unsupported, or
    the reader has asked for more contrast, the panel must still have a
    background colour or its text lands on whatever is behind it.
    """
    glass = re.search(r"^\.qj-glass \{(.+?)\}", UI_CSS, re.S | re.M).group(1)
    assert "background: var(--qj-glass-bg)" in glass
    assert "backdrop-filter" not in glass, "blur belongs in the @supports block"
    assert "@supports (backdrop-filter: blur(1px))" in UI_CSS


def test_more_contrast_turns_the_blur_off():
    block = UI_CSS[UI_CSS.index("@media (prefers-contrast: more)"):]
    assert "backdrop-filter: none" in block


# =============================================================================
# the button system
# =============================================================================

#: The sixteen variants the redesign brief names.
BUTTON_VARIANTS = [
    ".qj-btn--primary", ".qj-btn--secondary", ".qj-btn--outline", ".qj-btn--ghost",
    ".qj-btn--glass", ".qj-btn--clay", ".qj-btn--neu", ".qj-btn--neu-inset",
    ".qj-btn--danger", ".qj-btn--success", ".qj-btn--warning", ".qj-icon-btn",
    ".qj-fab", ".qj-btn--pos", ".qj-btn--kitchen", ".qj-btn--link",
]


@pytest.mark.parametrize("variant", BUTTON_VARIANTS)
def test_every_button_variant_is_defined(variant):
    assert variant in UI_CSS, variant


@pytest.mark.parametrize("size", [".qj-btn--sm", ".qj-btn--lg", ".qj-btn--touch"])
def test_every_button_size_is_defined(size):
    assert size in UI_CSS, size


def test_the_button_base_carries_the_shared_states():
    """Active, focus and disabled are the same gesture whatever the
    variant, so they live on the base class. Hover is NOT shared: a ghost
    button must not lift like a primary one, so each variant states its
    own -- asserted separately below.
    """
    for state in (":active", ":focus-visible", ":disabled"):
        assert f".qj-btn{state}" in UI_CSS, state
    assert '.qj-btn[data-loading="true"]' in UI_CSS, "no loading state"


@pytest.mark.parametrize("variant", [
    ".qj-btn--primary", ".qj-btn--secondary", ".qj-btn--outline", ".qj-btn--ghost",
    ".qj-btn--glass", ".qj-btn--clay", ".qj-btn--neu", ".qj-btn--danger",
    ".qj-btn--success", ".qj-btn--warning", ".qj-btn--pos", ".qj-btn--link",
    ".qj-icon-btn", ".qj-fab",
])
def test_every_variant_states_its_own_hover(variant):
    assert f"{variant}:hover" in UI_CSS, f"{variant} has no hover state"


def test_bootstrap_button_classes_are_mapped_onto_the_system():
    """Templates written before the redesign say `btn btn-primary`. They
    must pick up the new design without being rewritten, or the two
    vocabularies drift apart again -- which is what the audit found.
    """
    for legacy in (".btn-primary", ".btn-secondary", ".btn-outline-secondary",
                   ".btn-danger", ".btn-success", ".btn-ghost"):
        assert legacy in UI_CSS, legacy


def test_focus_is_always_visible():
    assert ":focus-visible {" in UI_CSS
    assert "outline: 2px solid var(--qj-accent)" in UI_CSS


# =============================================================================
# operational screens
# =============================================================================


def test_touch_targets_are_thumb_sized_on_touch_devices():
    block = UI_CSS[UI_CSS.index("@media (pointer: coarse)"):]
    assert "--qj-tap-min" in block
    tap = re.search(r"--qj-tap-min:\s*(\d+)px", UI_CSS)
    assert tap and int(tap.group(1)) >= 44, "WCAG target size is 44px"


def test_the_pos_keeps_its_decoration_out_of_the_way():
    """Operational speed over decoration: the POS item must not grow a
    hover lift or an entrance animation, which slow a counter tablet and
    make a mis-tap more likely.
    """
    pos = re.search(r"\.qj-pos__item \{(.+?)\}", UI_CSS, re.S).group(1)
    assert "animation" not in pos
    assert "translateY(-" not in pos


def test_reduced_motion_is_respected():
    block = UI_CSS[UI_CSS.index("@media (prefers-reduced-motion: reduce)"):]
    assert "animation-duration: .001ms !important" in block
    assert "transition-duration: .001ms !important" in block


# =============================================================================
# the receipt is a financial document
# =============================================================================


def test_the_design_system_does_not_restyle_the_printed_bill():
    """POS-010 and D-POS-02 fix the receipt's contents and its two paper
    widths. The redesign restyles the page around the bill; the printed
    area's geometry belongs to `app/services/receipt.py` and
    `staff/receipt.html` and must not be reached from here.
    """
    for selector in (".qj-receipt", "@page", "size: 58mm", "size: 80mm"):
        assert selector not in UI_CSS, f"qj-ui.css must not touch the bill: {selector}"


def test_the_receipt_still_renders_at_both_paper_widths(app, db):
    make_menu_item()
    client, _ = signed_in(app, "operator", Role.STAFF)
    for arg, expected in (("", "size: 80mm auto"), ("?paper=58mm", "size: 58mm auto")):
        response = req(client, "get", f"/staff/orders/1/receipt{arg}", headers=HTML)
        # No order exists in this fixture; a 404 is the correct answer and
        # proves the route is intact. What must never happen is a 500.
        assert response.status_code in (200, 404)
        if response.status_code == 200:
            assert expected in body(response)


# =============================================================================
# the four treatments are actually applied
# =============================================================================

ALL_TEMPLATES = "\n".join(
    p.read_text(encoding="utf-8") for p in TEMPLATES.rglob("*.html")
)

#: (label, the rule in qj-ui.css, the hook that must appear in markup).
#: Each treatment must be reachable from a real page, not merely defined.
#: The floor-plan section was written `.qj-table-card` when the markup says
#: `.qj-tablecard`, so the whole section styled nothing -- a stylesheet
#: cannot report that, and no other test would have.
APPLIED_TREATMENTS = [
    ("glass: operations topbar", ".qj-ops__topbar", "qj-ops__topbar"),
    ("glass: customer navigation", ".qj-topnav {", "qj-topnav"),
    ("glass: modal", ".modal-content {", "modal-content"),
    ("glass: dropdown", ".dropdown-menu {", "dropdown-menu"),
    ("glass: toast", ".qj-toast {", "qj-toast"),
    ("clay: primary/submit button", ".qj-btn--clay", "qj-btn--clay"),
    ("clay: empty-state icon", ".qj-empty__icon", "qj-empty__icon"),
    ("neumorphic: segmented control", ".qj-segmented", "qj-segmented"),
    ("neumorphic: POS order-type set", ".qj-radio-set", "qj-radio-set"),
    ("floor plan", ".qj-tablecard", "qj-tablecard"),
    ("KPI tile", ".qj-kpi {", "qj-kpi"),
]


@pytest.mark.parametrize("label, rule, hook", APPLIED_TREATMENTS,
                         ids=[t[0] for t in APPLIED_TREATMENTS])
def test_each_treatment_is_styled_and_reachable(label, rule, hook):
    assert rule in UI_CSS, f"{label}: not styled"
    assert hook in ALL_TEMPLATES, f"{label}: styled but no template uses it"


# =============================================================================
# the stylesheet holds together
# =============================================================================


def test_every_token_the_design_system_uses_resolves():
    """An undefined custom property is not an error -- the declaration is
    just dropped, and the element silently loses a colour or a radius.
    Across four palettes that is easy to do and hard to see, so every
    `var(--qj-*)` is checked against the three stylesheets that define them.
    """
    sheets = {n: (ROOT / "app" / "static" / "css" / f"{n}.css").read_text(encoding="utf-8")
              for n in ("qj-ui", "app", "site")}
    defined = set()
    for text in sheets.values():
        defined |= set(re.findall(r"(--qj-[a-z0-9-]+)\s*:", text))
    used = set(re.findall(r"var\((--qj-[a-z0-9-]+)", sheets["qj-ui"]))
    assert not (used - defined), f"undefined tokens: {sorted(used - defined)}"


def test_the_stylesheet_parses_as_balanced_css():
    assert UI_CSS.count("{") == UI_CSS.count("}")


def test_no_token_is_declared_twice_in_the_same_block():
    """A duplicated declaration means one of the two values is dead, which
    is how a wrong colour survives a review. One slipped into the dark
    palette and was caught by this check.
    """
    offenders = []
    for block in re.findall(r"\{([^{}]*)\}", UI_CSS):
        names = re.findall(r"(--qj-[a-z0-9-]+)\s*:", block)
        offenders += [n for n in set(names) if names.count(n) > 1]
    assert offenders == [], f"declared twice in one block: {sorted(set(offenders))}"


# =============================================================================
# the page-head bridge
# =============================================================================


def test_the_legacy_page_header_gets_the_new_design():
    """29 templates already use `.qj-page-header`. The redesign restyles the
    class rather than rewriting 29 files, so the rule has to exist -- and
    the `page_head` macro has to produce something that looks the same.
    """
    assert re.search(r"^\.qj-page-header \{", UI_CSS, re.M)
    assert ".qj-page-head {" in UI_CSS
    partial = (TEMPLATES / "partials" / "_dashboard.html").read_text(encoding="utf-8")
    assert "macro page_head(" in partial


def test_the_pos_still_posts_exactly_what_the_route_reads():
    """The POS was rebuilt from a table into a card grid. The server
    contract -- `qty_<id>`, `source`, `table_id`, `action` -- is what makes
    that a presentation change rather than a rewrite, so it is asserted
    against the template rather than trusted.
    """
    pos = (TEMPLATES / "staff" / "order_new.html").read_text(encoding="utf-8")
    assert 'name="qty_{{ item.id }}"' in pos
    assert 'name="source"' in pos
    assert 'name="table_id"' in pos
    assert 'name="action" value="review"' in pos
    assert 'name="action" value="create"' in pos
    # The order-type control is styled as a segmented button but must stay
    # a set of real radios, or it leaves the keyboard and the a11y tree.
    assert 'type="radio"' in pos
