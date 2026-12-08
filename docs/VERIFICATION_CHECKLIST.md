# Final verification checklist

**Generated 2026-11-20 from `docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md`,
which stays the authoritative register.** This is a *classification* of what
remains, not a second source of truth: every row's status is copied from the
register, and the five classes below are the question "what would it take to
call this verified?".

No feature work was done to produce this document, and nothing in it is a
claim that TAVORA is production-ready.

**Updated 2026-11-20 after the DC12 completion sweep.** The class counts are
unchanged (76 / 24 / 20 / 1 / 4). Two rows changed meaning rather than
class: CUST-014 was completed (the cross-order payment history) and
CUST-015 was found to have been complete since DC6, its register entry
merely stale. `docs/RMS_FEATURE_INVENTORY.md` is the same 125 requirements
grouped by domain with per-feature evidence, generated from the same
register; the two agree row for row.

## The five classes

| Class | Meaning | Who can clear it |
| --- | --- | --- |
| **A — Implemented and locally verified** | Built, with automated tests that run here and pass. | Nobody; done, subject to the MySQL caveat below. |
| **B — Implemented but externally unverified** | Built and locally tested, but awaiting product-owner review or a verification this environment cannot perform. | Product owner, or CI with MySQL. |
| **C — Blocked by an unresolved product decision** | Deliberately not built. Guessing would bake in a choice that is expensive to reverse. | Product owner only. |
| **D — Requires infrastructure or credentials** | The code exists; the verification needs a key, a server or a service. | Whoever holds the credentials. |
| **E — Requires real-world pilot evidence** | Needs a device, a printer, a display or a restaurant. | The pilot. |

## The caveat that applied to every class-A row — now largely lifted

**Class A now means "verified on SQLite *and* MySQL 8.0.46".** The gap this
caveat described is closed: on 2026-11-21 the whole suite was run against
MySQL 8.0.46 at head `c3a9e5d17f64` on a disposable `quick_junction_test`
database — **5,176 passed, 0 failed**, plus the campaign migration tests
(76), payment-ledger concurrency under real row locks (53), backup and
restore drills (48), real `mysqldump` round trips among them, and all six CI guards at their
exact pinned counts. On SQLite the same suite is **5,151 passed, 0 failed**.

That run was not a formality: it found **nine genuine defects**, two of them
in product code that made the campaign undeployable on MySQL (known issues
#44 and #45). All are fixed but one, which is an open product question
rather than a defect (#51, **D-INV-02**: ingredient-name uniqueness means
different things on the two engines).

**DC15–DC17, the same day, added three narrower things.** Every page was
**rendered in a real browser** at one desktop viewport, across four roles
with the admin console in both themes and a clean console — which found and closed a layout
defect no test could see (#53). **Capacity was measured on MySQL** as well
as SQLite at the approved scale; the two engines agree to within about
1 %. And known issue **#13** was closed, the migration chain re-verified
clean under `-W error::DeprecationWarning` on both engines. The SQLite
figure quoted above is DC14's; the current one is in
`docs/RMS_FINAL_COMPLETION_REPORT.md` §3.

**What class A still does not mean.** It was a **local** run, not CI —
nothing here is committed, so CI's `test-mysql` job has not seen this work.
It does not cover privilege separation (one account held every privilege on
the test database, and `SHOW GRANTS` confirms that account still holds DDL
on the application database), **layout at phone, tablet or wall-display
width**, a device, a printer, a live Gemini call, a deployed installation
or a pilot. Those remain classes C, D and E and the risks in
`docs/TECHNICAL_RISKS.md`.


## Class A — Implemented and locally verified

Built, with automated tests that run and pass in this environment. Read with the MySQL caveat above.

**76 requirement(s).**

| ID | Requirement | Status in the register | What it needs |
| --- | --- | --- | --- |
| ADMIN-001 | Admin dashboard | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| ADMIN-002 | Account management (list, deactivate, reactivate, reset code) | VERIFIED COMPLETE (global-role rules) | MySQL verification (see the caveat) |
| ADMIN-003 | Staff invitation and onboarding | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| ADMIN-004 | Staff approval and revocation | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| ADMIN-005 | Customer management | DELIVERED (DC5) | MySQL verification (see the caveat) |
| ADMIN-007 | Menu and category management | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| ADMIN-008 | Ingredient and recipe management | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| ADMIN-009 | Table management | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| ADMIN-010 | Payments view and refunds | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| ADMIN-011 | Tax and discount-cap settings | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| ADMIN-012 | Sales reports | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| ADMIN-013 | Operational reports | DELIVERED (DC5) | MySQL verification (see the caveat) |
| ADMIN-014 | Audit history view | VERIFIED COMPLETE (reclassified in the v1.0 correction pass | MySQL verification (see the caveat) |
| ADMIN-015 | Restaurant profile | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| ADMIN-017 | Paginated admin lists | DELIVERED (DC5) | MySQL verification (see the caveat) |
| AI-001 | Local Qwen recommendation explanations | VERIFIED COMPLETE (the integration, guards and failure | MySQL verification (see the caveat) |
| AI-003 | AI provider configuration and AI-disabled mode | DELIVERED (DC8) | MySQL verification (see the caveat) |
| AI-004 | Owner/Admin-only AI access | DELIVERED (DC8) | MySQL verification (see the caveat) |
| AI-005 | Restaurant-scoped system instructions | DELIVERED (DC8) | MySQL verification (see the caveat) |
| AI-006 | Business, sales, menu and operational insights | DELIVERED UNDER A STATED ASSUMPTION (DC8) | MySQL verification (see the caveat) |
| AI-007 | Usage metering (tokens, requests, model and provider records) | DELIVERED (DC8) | MySQL verification (see the caveat) |
| AI-009 | Graceful offline behaviour | DELIVERED (DC8) | MySQL verification (see the caveat) |
| AUTH-001 | Global-role authentication, sessions and portals | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| AUTH-002 | Permission catalog and evaluation helpers (O3.2) | VERIFIED COMPLETE (the foundation; used by every workforce route since DC1 — AUTH-008) | MySQL verification (see the caveat) |
| AUTH-003 | Membership role storage and backfill (O3.3) | VERIFIED COMPLETE (storage only — grants nothing) | MySQL verification (see the caveat) |
| AUTH-004 | Membership-aware authorization context resolver (O3.4) | VERIFIED COMPLETE (called by every workforce request since DC1 — AUTH-008/009) | MySQL verification (see the caveat) |
| AUTH-005 | Workforce permission policy (O3.5) | VERIFIED COMPLETE (the authoritative policy; enforced since DC1 through the runtime grant maps — AUTH-007/008) | MySQL verification (see the caveat) |
| AUTH-011 | Shadow evaluation before enforcement | VERIFIED COMPLETE for the shadow stage itself (implemented in | MySQL verification (see the caveat) |
| CUST-001 | Customer registration, sign-in and password change | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| CUST-004 | Menu browsing, categories and dish detail | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| CUST-005 | English and Nepali menu content | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| CUST-009 | Dietary preferences and recommendations | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| CUST-011 | Checkout with server-side pricing and tax | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| CUST-012 | Order history, detail and customer cancellation | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| CUST-014 | Customer payment history | DELIVERED (DC12) | MySQL verification (see the caveat) |
| CUST-015 | Outstanding balance visibility | VERIFIED COMPLETE (corrected in DC12 — the entry was stale) | MySQL verification (see the caveat) |
| CUST-017 | Reservations | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| CUST-020 | Customer dashboard | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| FIN-001 | Payment ledger as the only payment writer | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| FIN-002 | Multiple partial payments per order | VERIFIED COMPLETE — see POS-008. | MySQL verification (see the caveat) |
| FIN-003 | Refunds against a specific payment | VERIFIED COMPLETE — see ADMIN-010. | MySQL verification (see the caveat) |
| INT-001 | Customer → staff → kitchen → payment → report flow | VERIFIED COMPLETE (test-client level) | MySQL verification (see the caveat) |
| INT-003 | Live dashboard updates | DELIVERED (DC11) | MySQL verification (see the caveat) |
| INT-004 | Cross-role financial and stock consistency checks | DELIVERED (DC11) | MySQL verification (see the caveat) |
| INT-005 | Documentation reconciliation | DELIVERED (DC11) | MySQL verification (see the caveat) |
| INT-006 | Final deferred-work list | DELIVERED (DC11) | MySQL verification (see the caveat) |
| INV-002 | Stock movements (purchase, restock, waste, adjustment) | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| INV-003 | Stock movement history view | DELIVERED (DC7) | MySQL verification (see the caveat) |
| INV-004 | Automatic deduction on completed sales | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| INV-005 | Low-stock indicators | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| INV-006 | Inventory and ingredient-usage reports | DELIVERED (DC7) | MySQL verification (see the caveat) |
| INV-008 | Consistent stock calculation | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| KITCHEN-001 | Kitchen display queue | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| KITCHEN-002 | Preparation status, timestamps and stats | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| KITCHEN-003 | Automatic refresh | DELIVERED (DC4 — verified) | MySQL verification (see the caveat) |
| KITCHEN-004 | New-order notification | DELIVERED (DC4) | MySQL verification (see the caveat) |
| KITCHEN-005 | Kitchen-visible order notes | DELIVERED (DC4; unblocked by POS-006) | MySQL verification (see the caveat) |
| ORG-001 | Installation, organization and branch identity (O1) | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| ORG-002 | Memberships and branch assignments (O2) | VERIFIED COMPLETE (data and services; no UI — AUTH-017) | MySQL verification (see the caveat) |
| ORG-004 | Organization and branch information in the admin interface | DELIVERED (DC9) | MySQL verification (see the caveat) |
| POS-001 | Staff dashboard | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| POS-002 | Staff order entry (dine-in and takeaway) | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| POS-003 | Table assignment and table board | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| POS-004 | Order workflow (status transitions) | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| POS-005 | Open-order editing (add/remove items) | DELIVERED (DC3) | MySQL verification (see the caveat) |
| POS-006 | Order notes and special instructions | DELIVERED (DC3) | MySQL verification (see the caveat) |
| POS-008 | Payment collection (full and partial) | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| POS-009 | Authorized discounts | VERIFIED COMPLETE (global-role caps) | MySQL verification (see the caveat) |
| POS-011 | Live operational updates for staff | DELIVERED (DC3) | MySQL verification (see the caveat) |
| POS-012 | Staff sold-out control | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| POS-013 | Staff reservation handling | VERIFIED COMPLETE | MySQL verification (see the caveat) |
| POS-014 | Staff order queue pagination | DELIVERED (DC3) | MySQL verification (see the caveat) |
| UX-002 | Branding and logo | DELIVERED (DC10) | MySQL verification (see the caveat) |
| UX-006 | Reservation slot configuration | DELIVERED (DC10) | MySQL verification (see the caveat) |
| UX-008 | Receipt formatting | DELIVERED with POS-010 (DC3; paper width DC13) — was BLOCKED by POS-010 and D-POS-02 | MySQL verification (see the caveat) |
| UX-013 | Helpful errors and empty states | DELIVERED (DC10 — now verified) | MySQL verification (see the caveat) |

## Class B — Implemented but externally unverified

Complete in the working tree. What is missing is a review or a verification this environment cannot perform, not code.

**24 requirement(s).**

| ID | Requirement | Status in the register | What it needs |
| --- | --- | --- | --- |
| ADMIN-006 | Role and permission management UI | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| AUTH-006 | Global-role representation of Owner and Branch Manager | IMPLEMENTED, NOT COMMITTED — resolver recognition complete; awaiting product-owner review. SQLite only; MySQL not verified. | product-owner review |
| AUTH-007 | How membership-role grants combine with compatibility grants | IMPLEMENTED, NOT COMMITTED — membership-based resolution complete; awaiting product-owner review. SQLite only; MySQL not verified. | product-owner review |
| AUTH-008 | Runtime permission enforcement on routes | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| AUTH-009 | Service-level authorization for the O3.1 gap findings | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| AUTH-010 | HTTP handling of `WorkforceContextError` | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| AUTH-012 | Target-aware enforcement of R1–R3 | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| AUTH-013 | Enforcement of R5 (Branch Manager discount cap = staff cap) | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| AUTH-014 | Owner designation and transfer (R4, CLI-only) | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| AUTH-015 | Owner recovery | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| AUTH-016 | Branch Manager assignment and recognition | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| AUTH-017 | Workforce management UI (memberships and branch assignments) | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| AUTH-018 | Branch-scoped authorization | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| AUTH-019 | Policy representation once it decides access | NOT DECIDED (D-AUTH-08 open, non-blocking) — proceeding | product-owner review |
| CUST-003 | Customer profile management | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| CUST-007 | In-page dish search | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. (was IMPLEMENTED, NOT VERIFIED for lack of a test) | product-owner review |
| CUST-008 | Server-side search and attribute filters | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| CUST-010 | Session cart | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| CUST-013 | Live order status | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| FIN-004 | Ledger corrections and adjustments | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| FIN-005 | Post-completion order balance (one order) | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| FIN-008 | Consistent financial figures across interfaces | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| FIN-009 | Financial reporting for refunds/corrections | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |
| INT-002 | Access-aware navigation | IMPLEMENTED, NOT VERIFIED — complete in the working tree; awaiting product-owner review, commit and CI. SQLite only; MySQL and CI not verified. | product-owner review |

## Class C — Blocked by an unresolved product decision

Deliberately not built. The decision is named for each; see `docs/DECISIONS_PENDING.md` for the question, the choices and a recommendation.

**20 requirement(s).**

| ID | Requirement | Status in the register | What it needs |
| --- | --- | --- | --- |
| ADMIN-016 | Administrative notifications | NOT DECIDED | decision **see the register** |
| AI-008 | Cost estimates in USD and NPR | NOT DECIDED — DELIBERATELY NOT BUILT | decision **D-AI-03** |
| CUST-002 | Customer self-service password reset | NOT DECIDED | decision **see the register** |
| CUST-006 | Nepali user-interface text | NOT DECIDED | decision **see the register** |
| CUST-016 | Customer-initiated payment (incl. partial) | NOT DECIDED | decision **see the register** |
| CUST-018 | Customer notifications | NOT DECIDED | decision **see the register** |
| FIN-006 | Visit/table bills and split bills | NOT DECIDED | decision **see the register** |
| FIN-007 | Customer-level outstanding balance (aggregate across orders) | NOT DECIDED | decision **see the register** |
| INV-007 | Ingredient costs and stock valuation | NOT DECIDED | decision **D-INV-01** |
| KITCHEN-006 | Item-level preparation status | NOT DECIDED | decision **see the register** |
| NFR-001 | Minimum customer capacity | MEASURED AT SCALE, ACCEPTANCE BLOCKED ON D-NFR-01 | decision **see the register** |
| ORG-005 | Branch data scoping | NOT DECIDED — DELIBERATELY NOT BUILT | decision **D-ORG-01** |
| ORG-006 | Organization-level shared customer identity foundation | BLOCKED ON D-ORG-02 — DELIBERATELY NOT BUILT (DC9) | decision **D-ORG-02** |
| ORG-007 | Optional organization-level shared menu templates | BLOCKED ON D-ORG-03 — DELIBERATELY NOT BUILT (DC9) | decision **D-ORG-03** |
| POS-007 | Customer lookup and attribution at the POS | NOT DECIDED | decision **see the register** |
| UX-003 | Currency configuration | NOT DECIDED | decision **D-CFG-01** |
| UX-005 | Menu display settings | NOT DECIDED | decision **D-CFG-02** |
| UX-009 | Language preferences | PARTIALLY IMPLEMENTED — the remainder is BLOCKED on D-CUST-02 | decision **D-CUST-02** |
| UX-010 | Operational settings | NOT DECIDED | decision **D-CFG-03** |
| UX-011 | Installation and onboarding experience | PARTIALLY IMPLEMENTED — the remainder is BLOCKED on D-CFG-04 | decision **D-CFG-04** |

## Class D — Requires infrastructure or credentials

The code exists and is locally tested against a substitute. The real thing has never been contacted.

**1 requirement(s).**

| ID | Requirement | Status in the register | What it needs |
| --- | --- | --- | --- |
| AI-002 | Gemini provider integration | DELIVERED, LIVE CALL NOT VERIFIED (DC8) | a Gemini API key; the provider has never been called |

## Class E — Requires real-world pilot evidence

Needs a device, a printer, a display or a restaurant. No claim is made about any of these.

**4 requirement(s).**

| ID | Requirement | Status in the register | What it needs |
| --- | --- | --- | --- |
| CUST-019 | Responsive customer interface | DELIVERED; **rendered in a real browser (DC15)**, DEVICE CHECK OUTSTANDING | a real phone. The home page, menu, cart, checkout and the order page were rendered in Chrome on 2026-11-21 with a clean console; the narrow-viewport check (390 px / 768 px) could not be run -- see `docs/TECHNICAL_RISKS.md` section 6 |
| KITCHEN-007 | Screen-appropriate kitchen layout | DELIVERED; **rendered in a real browser (DC15)**, DEVICE CHECK OUTSTANDING | the wall display the kitchen will use. The board was rendered in Chrome on 2026-11-21 at 1265 px with a live order in it, lanes, waiting times and the new-order banner all legible, console clean. Reading distance is a property of the display, not of the page, so the wall-display check stands |
| POS-010 | Receipts and bill printing | DELIVERED (DC3; numbering and 58/80 mm paper width DC13, owner-approved) | **a real 58 mm and 80 mm thermal printer.** Both layouts are implemented and tested as page geometry; no physical printer has been tested. Separately, the **statutory receipt fields are still unresolved (D-POS-02) and block the pilot** |
| UX-012 | Responsive staff, admin and kitchen interfaces | DELIVERED; **rendered in a real browser (DC15) -- which found and fixed a real defect**, DEVICE CHECK OUTSTANDING | a real tablet and phone. 16 staff and admin pages were rendered in Chrome on 2026-11-21, the admin console in both the light and the dark theme, console clean throughout. The operations report's KPI tiles were collapsing to 40 px slivers with their labels clipped (known issue #53): invisible in the template source and in every test, visible immediately in a browser. Fixed and guarded. The narrow-viewport check (390 px / 768 px) could not be run -- see `docs/TECHNICAL_RISKS.md` section 6 |

## Summary

| Class | Count | Share |
| --- | --- | --- |
| A — locally verified | 76 | 60% |
| B — externally unverified | 24 | 19% |
| C — blocked on a decision | 20 | 16% |
| D — needs infrastructure or credentials | 1 | 0% |
| E — needs pilot evidence | 4 | 3% |
| **Total** | **125** | |

**How to read this.** Classes A and B are engineering that is done. Class C is
**not** engineering debt — it is 20 questions only the
product owner can answer, and several of them are cheap to answer. Classes D
and E are the gap between "the tests pass" and "a restaurant can trade on
it", and neither can be closed from a development machine.

**Nothing here supports a production-readiness claim.** The evidence that
would support one — MySQL verification, a live provider call, a device check
and a pilot installation — is precisely what classes B through E say does not
exist yet.
