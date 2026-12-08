"""POS-010 / D-POS-02: how the printed bill is laid out on paper.

This module holds the **paper**, not a printer driver. TAVORA has no
printer integration and makes no ESC/POS claim: the browser's own print
dialog is the print path, and the only thing the application can usefully
control is that the bill fits the roll the till is loaded with. Everything
here is therefore geometry and type size, nothing else.

Two widths, because thermal receipt printers come in two (owner decision,
D-POS-02, 2026-11-20): a 58 mm roll and an 80 mm roll. The width is stored on
the restaurant profile (``restaurant_profile.receipt_paper_width``) since it
is a property of the hardware at this till, and defaults to 80 mm -- the
width the receipt was already laid out for, so an existing installation
prints exactly as it did before.

**The margins are not decoration.** A thermal printer cannot print to the
edge of the roll: a 58 mm roll has roughly 48 mm of printable width and an
80 mm roll roughly 72 mm. ``content_mm`` is that printable figure, and the
page box is sized to it so a long money value is laid out inside the ink
area rather than being silently cropped by the mechanism -- which is how a
total becomes unreadable on paper while looking perfect on screen.

What this module does **not** establish: that any physical printer has been
tested. None has. See docs/TECHNICAL_RISKS.md and the class-E rows in the
verification checklist -- real-hardware verification is still outstanding,
and these figures are the standard printable widths for the two roll sizes,
not a measurement taken from a device on a counter.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.models.enums import ReceiptPaperWidth

#: What an installation gets when it has never chosen: the width the bill was
#: laid out for before D-POS-02 was answered.
DEFAULT_WIDTH = ReceiptPaperWidth.MM80

#: The query-string parameter that previews the other width without saving it.
PAPER_ARG = "paper"


def _css_mm(value: float) -> str:
    """``58.0 -> "58mm"``. ``:g`` drops a trailing ``.0`` and keeps a real
    fraction, so a half-millimetre margin would still survive."""
    return f"{value:g}mm"


def _css_px(value: float) -> str:
    return f"{value:g}px"


@dataclass(frozen=True)
class ReceiptLayout:
    """One roll size, in the units the stylesheet needs.

    Millimetres for the page box (a print stylesheet's only honest unit) and
    pixels for type, which is what browsers scale from. The pixel sizes are
    deliberately not scaled proportionally from the 80 mm layout: shrinking
    everything by the width ratio would put the line notes below the point
    where a thermal head resolves them, so the body text drops one step and
    the financial totals drop least.
    """

    width: ReceiptPaperWidth
    paper_mm: float
    margin_mm: float
    base_px: float
    small_px: float
    total_px: float
    heading_px: float
    logo_max_mm: float

    @property
    def content_mm(self) -> float:
        """The printable width: the roll minus the margin the head cannot reach."""
        return self.paper_mm - 2 * self.margin_mm

    # The CSS forms. Separate properties rather than formatting in the
    # template, because "58.0mm" in a @page rule is valid but reads as a
    # mistake, and the stylesheet is the part a printer installer will open.
    @property
    def paper_css(self) -> str:
        return _css_mm(self.paper_mm)

    @property
    def margin_css(self) -> str:
        return _css_mm(self.margin_mm)

    @property
    def content_css(self) -> str:
        return _css_mm(self.content_mm)

    @property
    def base_css(self) -> str:
        return _css_px(self.base_px)

    @property
    def small_css(self) -> str:
        return _css_px(self.small_px)

    @property
    def total_css(self) -> str:
        return _css_px(self.total_px)

    @property
    def heading_css(self) -> str:
        return _css_px(self.heading_px)

    @property
    def logo_max_css(self) -> str:
        return _css_mm(self.logo_max_mm)

    @property
    def value(self) -> str:
        """``"58mm"`` / ``"80mm"`` -- what the template and the URL use."""
        return self.width.value

    @property
    def label(self) -> str:
        return f"{int(self.paper_mm)} mm"


LAYOUTS: dict[ReceiptPaperWidth, ReceiptLayout] = {
    # Printable width ~48 mm. The narrow roll is the constrained case: the
    # item table still carries name, unit price, quantity and line total, so
    # the body text is a step smaller and the name column is allowed to wrap
    # anywhere (see the stylesheet) rather than push the amount off the ink.
    ReceiptPaperWidth.MM58: ReceiptLayout(
        width=ReceiptPaperWidth.MM58,
        paper_mm=58.0,
        margin_mm=5.0,
        base_px=10.5,
        small_px=9.5,
        total_px=12.0,
        heading_px=13.0,
        logo_max_mm=14.0,
    ),
    # Printable width ~72 mm: the layout the receipt has always had.
    ReceiptPaperWidth.MM80: ReceiptLayout(
        width=ReceiptPaperWidth.MM80,
        paper_mm=80.0,
        margin_mm=4.0,
        base_px=13.0,
        small_px=11.5,
        total_px=15.0,
        heading_px=17.5,
        logo_max_mm=22.0,
    ),
}


def layout_for(width: ReceiptPaperWidth | None) -> ReceiptLayout:
    """The layout for a stored width, falling back to the default.

    Tolerant on purpose: a profile read that could not be completed returns a
    default profile, and a bill that will not render is worse than a bill on
    the wrong paper.
    """
    return LAYOUTS.get(width or DEFAULT_WIDTH, LAYOUTS[DEFAULT_WIDTH])


def resolve_paper_width(requested: str | None, configured: ReceiptPaperWidth | None) -> ReceiptLayout:
    """The layout to print with: an explicit ``?paper=`` wins, else the profile.

    The override exists because a restaurant may run one till with each roll,
    and because an administrator should be able to see the narrow layout
    before buying the paper. It is a **preview**, not a setting: nothing is
    written, so it cannot change what the next bill prints on.

    Anything unrecognised -- a typo, a probe, an empty value -- falls back to
    the configured width rather than raising. This mirrors
    ``app/utils/paging.py::coerce_page``: a query parameter a customer can
    type must not be able to fail a page, and there is no meaning to a 400
    here when a correct bill is available.
    """
    if requested:
        try:
            return LAYOUTS[ReceiptPaperWidth(requested.strip())]
        except (ValueError, KeyError):
            pass
    return layout_for(configured)


def other_layout(current: ReceiptLayout) -> ReceiptLayout:
    """The layout the preview link offers -- with two widths, simply the other."""
    return LAYOUTS[ReceiptPaperWidth.MM58 if current.width is ReceiptPaperWidth.MM80 else ReceiptPaperWidth.MM80]
