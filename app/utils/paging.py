"""Bounded paging for every list a human reads.

Why this exists rather than ``.limit(N)``: a `.limit` with no offset is not
paging -- it silently hides the rest, which is how an admin ends up unable
to reach a payment from last week (ADMIN-017) and how a busy service turns
a queue render into an unbounded query (NFR-001, POS-014).

The contract here is deliberately small:

* one extra row is fetched to learn whether a next page exists, so no
  ``COUNT(*)`` is needed over a table that only grows;
* ``page_size`` is clamped, so a hand-edited ``?page_size=100000`` cannot
  turn one request into a full-table read;
* a page past the end is an empty page, not an error -- the caller's
  controls simply offer "previous".

Introduced for POS-014 inside ``app.services.orders`` and lifted here
unchanged when the admin lists needed the same thing.
"""

from __future__ import annotations

from dataclasses import dataclass

PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
#: Upper bound on ``?page=``. Without it ``coerce_page`` returns whatever
#: integer the query string held, and ``paged`` multiplies it into an
#: OFFSET: ``?page=99999999999999999999`` then overflows the database
#: driver's integer and raises, turning a crawler's bad URL into a 500 on
#: every paged list (the audit trail, payments, inventory, the staff queue
#: and a customer's history). A page this far out is empty regardless, so
#: clamping loses nothing a human could reach.
MAX_PAGE = 1_000_000


@dataclass(frozen=True)
class Page:
    """One page of rows, and just enough to render the controls."""

    rows: list
    page: int
    page_size: int
    has_next: bool
    filters: dict

    @property
    def has_previous(self) -> bool:
        return self.page > 1

    @property
    def first_index(self) -> int:
        """1-based index of the first row on this page, for "showing x-y"."""
        return (self.page - 1) * self.page_size + 1 if self.rows else 0

    @property
    def last_index(self) -> int:
        return self.first_index + len(self.rows) - 1 if self.rows else 0


def coerce_page(raw) -> int:
    """A page number from a query string: anything unusable is page 1.

    Never raises -- a bad ``?page=`` is a typo or a crawler, not an error
    worth showing a member of staff mid-service. That includes an absurdly
    large one: it is clamped to ``MAX_PAGE`` rather than passed on to become
    an OFFSET the driver cannot represent.""" 
    try:
        page = int(raw)
    except (TypeError, ValueError, OverflowError):
        return 1
    if page < 1:
        return 1
    return min(page, MAX_PAGE)


def paged(query, page: int, page_size: int = PAGE_SIZE, filters: dict | None = None) -> Page:
    """``query`` must already be ordered; an unordered page is not stable
    between requests."""
    page_size = max(1, min(int(page_size), MAX_PAGE_SIZE))
    rows = query.limit(page_size + 1).offset((page - 1) * page_size).all()
    return Page(rows=rows[:page_size], page=page, page_size=page_size,
                has_next=len(rows) > page_size, filters=filters or {})
