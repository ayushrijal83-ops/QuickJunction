# Quick Junction — Project Completion Execution Log

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


Persistent log for the autonomous completion campaign started 2026-11-19
under the product owner's *Final Master Execution Prompt*. **Read this first
after any interruption or context compaction, then continue from "Next
exact action".** Never restart from the beginning.

## Ground rules in force

- No commit or push without explicit product-owner approval (prompt §14).
  All work accumulates in the working tree; commit proposals are prepared.
- Never touch the developer database (`DATABASE_URL` in `.env`). Tests use
  in-memory SQLite; MySQL only through a disposable `*_test` database.
- Preserve `.agents/` and `docs/DEVELOPMENT_MEGA_PROMPT.md` (untracked user work).
- Never weaken a test, guard, CHECK or security control to pass.
- Undecided scope (prompt §5) is deferred, not built.

## Product decisions received 2026-11-19 (prompt §2) — recorded as approvals

| Decision | Resolution (prompt §) |
| --- | --- |
| D-FIN-01 post-completion balance | Retain and collect: a completed order keeps its per-order balance, visible and collectible by staff; visible to the customer (§2.2) |
| D-FIN-02 visit/table tabs, split bills | **Not approved** — per-order only (§2.2) |
| D-FIN-03 customer-initiated payment | **Not approved** — deferred (§5) |
| D-FIN-04 corrections/adjustments | Auditable ledger entries, mandatory actor + reason, bounded by the original payment (§2.2) |
| D-FIN-05 customer-level balance | Per-order first; no stored aggregate (§2.2) |
| D-AI-01..04, AI allowance | Gemini primary; Owner/Admin only; monthly hard allowance per restaurant by tier; pause at 100 %; manual subscription verification; never fabricate usage/cost (§2.4) |
| D-ORG-01..03 | Hybrid org/branch model; no HQ sync (§2.5) |
| D-UX-02 live updates | Lightweight mechanism, offline-compatible (§2.6) |
| Workforce authorization | Complete AUTH-007..018 per approved G1 decisions (§2.3) |

## Blockers (external)

| # | Blocker | Minimum needed | Affects |
| --- | --- | --- | --- |
| B1 | No disposable MySQL `*_test` database or credentials (only the developer DB is configured, which must not be used) | A `TEST_DATABASE_URL=mysql+pymysql://<user>:<pw>@127.0.0.1:3306/quickjunction_test` with a user owning that DB | MySQL verification of every milestone, NFR-001 on MySQL |
| B2 | No Redis server locally | CI Redis job (needs push approval) or a local Redis | Redis limiter verification |
| B3 | Push/CI requires product-owner approval | Approval to commit + push | CI evidence for all work after `a517260` |
| B4 | No Gemini API key | A key in the environment (`GEMINI_API_KEY`) | Live Gemini verification (code is testable with a fake transport) |
| B5 | Real pilot needs physical hardware | Restaurant site | Gate J |

## Status board

Legend: ✅ done (working tree) · 🔧 in progress · ⏳ queued · ⛔ blocked/deferred

### DC1 — Workforce authorization
- ✅ AUTH-007 membership grants replace compatibility grants (Phase 2, awaiting commit approval)
- ✅ Harness: `make_user` enrolls workforce accounts like production (lazy identity;
  only on the current schema; `enroll=False` in the 5 membership-managing files)
- ✅ Owner/Manager `/account/` 500 → dashboard chosen from resolved permissions;
  `_actor_for` KeyError → `CANCELLATION_ACTOR_FOR_ROLE` covers every role
- ✅ AUTH-010: `WorkforceContextError` → D-AUTH-04 403 (HTML page
  `errors/workplace_access.html`, JSON `code=workplace_access_unverified`);
  `PermissionDenied` → 403 (`app/utils/errors.py`)
- ✅ AUTH-008: all 41 workforce views (54 rule/method pairs) on
  `@permission_required`, which authorizes via `app/services/access.py`
  (resolved context, per-request memo). **O3.1 route baseline (809 cases)
  passed unchanged under enforcement.** Portals: staff portal admits MANAGER,
  admin portal admits OWNER.
- ✅ AUTH-011 reconciled: workforce routes no longer shadow (enforcement is the
  policy); evaluator kept and tested directly; disagreement rows preserved.
- ✅ AUTH-009: every state-changing workforce service authorizes via
  `app/services/access.py` (`authorize`, `authorize_actor` — `actor=None`
  only outside a request); 5 actor-less services gained `actor=`; routes pass
  `get_current_user()`; core `checkout()` guards the order owner;
  `accounts.set_staff_approval` added and used by `admin_staff` route.
  App handlers map `PermissionDenied` → 403.
- ✅ AUTH-012: `authorize_target` (self rule, R1, R2, R3; `TargetRefused.rule`)
  wired into account + membership services.
- ✅ AUTH-013: `pricing.discount_cap_for(context)` — org roles 100 %, branch roles staff cap.
- ✅ Tests: new `tests/test_service_authorization.py`; all 11 `test_gap_*`
  re-pointed to `test_closed_*` in `test_authz_baseline_services.py`;
  re-points in test_permissions, test_m3/m4/m5, test_inventory, test_sales,
  test_organization (boss enrolled, `_BOSS_ROWS` baseline filter),
  test_membership_roles, ledger refund tests (`admin_actor()` helper);
  `seeding_a_historical_schema()` in conftest for pre-O2 migration seeds.
- ⏳ NOT YET RE-RUN AS A FULL SUITE after the last batch (all touched files
  pass individually; last full run had 50 failures, all since fixed in-file).
- ✅ AUTH-014/015: `app/services/ownership.py` + `flask owner show|designate|transfer|recover`
  (CLI-only, at most one Owner, eligible Admins only, atomic, audited;
  recovery stops with no eligible Admin). `tests/test_ownership.py` (16).
- ✅ AUTH-016/017 + ADMIN-006: `app/services/workforce.py::change_role`
  (Staff/Manager/Admin only — never Owner; moves users.role + membership role
  + branch roles in one transaction; `workforce_role_changed` audit) and
  `POST /admin/accounts/<id>/role` with the role selector.
  `tests/test_workforce_roles.py` (26).
- ✅ AUTH-018: branch-scoped permissions need the branch in the context;
  non-local assignment → `wrong_branch`.
- ✅ INT-002: `can("<permission>")` template helper drives the sidebar,
  the business dashboard shortcuts and per-page admin actions.
- ✅ Migration `7d3e1f5a9c20` (new head): widens the audit-event allow-list
  for the whole remaining campaign (12 events), reusing S1's SQLite-safe
  rebuild. `tests/test_campaign_events_migration.py` (6).
- ✅ Route counts now 72 rules / 55 workforce pairs (was 71/54) — O3.1
  baseline, `ROUTE_PERMISSIONS` and both pinned counts updated.
- ✅ Docs: SECURITY.md §4.4 (enforcement) + §4/§4.1 corrected; MRDR AUTH-008…019,
  ADMIN-006, INT-002, AI-004 and the §D.1 preamble.

### DC6 — Financial completion
- ✅ FIN-005 (D-FIN-01 retain-and-collect): a completed order keeps a
  collectable balance; staff form stays, "Balance due" badge, customer sees
  paid/still-to-pay, report shows `outstanding_completed` (amount, not count).
- ✅ FIN-004: `record_ledger_adjustment` + `correct_ledger_payment`
  (append-only, signed, actor + reason mandatory, bounded by the payment's
  effective amount and by the order), routes
  `POST /staff/orders/<id>/adjustment` and `…/payments/<entry_id>/correction`,
  forms on the staff order page, two new audit events.
- ✅ FIN-008: customer page now lists refunds and the balance; the
  paid-then-fully-refunded badge gap (DOC-13) fixed; legacy
  "Needs reconciliation" still outranks the new labels.
- ✅ FIN-009: `corrections` / `corrections_count` in the report, separate
  from payments and refunds.
- ✅ Tests: `tests/test_order_balances.py` (12), `tests/test_ledger_corrections.py` (21).
- ⏳ FIN-006 (visit/split bills) and FIN-007 (customer-level balance):
  **not approved** — per-order only (prompt §2.2). Deferred, not built.
- Route counts now 74 rules / 57 workforce pairs.

### DC2 — Customer application
- ✅ CUST-003 profile editing (`/account/profile`, `update_own_profile`,
  audited; no role field, own values excluded from the duplicate check).
- ✅ CUST-007 the in-page filter now has tests.
- ✅ CUST-008 server-side search + cuisine/diet/spice filters: allow-listed
  enum values, `%`/`_` escaped, matches translations, plain GET form (no JS),
  controls re-render only what was applied, distinct empty states.
- ✅ CUST-010 cart survives sign-in (`merge_carts`, larger quantity per item,
  re-bounded; closes known issue #3).
- ✅ CUST-013 order page auto-refreshes while active, stops when finished.
- ✅ CUST-014/015 already delivered by FIN-008/FIN-005.
- ✅ Tests: `tests/test_customer_experience.py` (40).
- ⏳ CUST-019 responsive audit (DC10). Undecided/excluded (§5): CUST-002
  self-service reset, CUST-006 Nepali UI, CUST-016 customer payment,
  CUST-018 notifications.
- Route counts now 75 rules / 57 workforce pairs.

### DC3 — Point of sale ✅
- ✅ Migration `8e4f2a6b1d37`: `orders.notes` (500), `orders.items_changed_at`,
  `order_items.notes` (255). Plain `ADD COLUMN`, idempotent, downgrade drops
  them. Head moved `7d3e1f5a9c20` → `8e4f2a6b1d37`.
- ✅ POS-006 notes on an order and on a line (`set_order_notes`,
  `set_item_notes`): trimmed, bounded, audited, refused once the order is
  finished, shown to staff and on the kitchen board.
- ✅ POS-005 open-order editing (`add_order_item`, `remove_order_item`,
  `change_item_quantity`): PENDING/CONFIRMED/PREPARING only, refused once
  `amount_settled > 0` or a discount exists, re-priced server-side from the
  order's **own** snapshotted tax rate, never today's; the last line cannot
  be removed; adding a dish already on the order grows that line.
- ✅ POS-010 receipt (`staff/receipt.html` + `static/js/receipt.js`): every
  figure from the order's snapshots and the ledger, so a reprint shows what
  was charged. Read-only — reprinting writes nothing. CSP-safe (no inline
  handler).
- ✅ POS-011 live updates: 30 s refresh on the active queue and the table
  board; the history view deliberately does not poll.
- ✅ POS-014 bounded paged queue (`list_orders_for_staff_page`,
  `list_orders_for_user_page`) with active/unpaid/all, status, table and
  order-number filters. **Removes the unbounded `list_orders_for_staff` from
  every page — an NFR-001 obstacle.**
- ✅ Tests: `tests/test_pos_workflow.py` (57). Stock still deducts once at
  completion from the lines the order has then, asserted directly.
- ⏳ POS-007 undecided (§5). D-POS-02 (receipt contents/numbering) and
  D-POS-03 (open-order editing rules) were never specified: implemented
  under the assumptions stated in the MRDR, both flagged for the product
  owner.
- Route counts 75 → 81 rules, 57 → 63 workforce pairs.

### DC4 — Kitchen ✅
- ✅ KITCHEN-004 new-order alert: a server-rendered banner (count + oldest
  wait) plus the count in the page title, so it is visible when the board is
  not the foreground window. **No sound and no hardware assumption** —
  D-KIT-02 (the form of an audible alert) is undecided, and a silent failed
  `audio.play()` would be a worse promise than none.
  `static/js/kitchen.js` adds a flash when the count *rises* between
  refreshes, as an enhancement only; the alert is complete without it, and
  it honours `prefers-reduced-motion`.
- ✅ KITCHEN-003 (30 s refresh) and KITCHEN-007 (wall-screen layout) were
  implemented but had no test at all; both now covered.
- ✅ KITCHEN-005 delivered with POS-006, including the "Items changed" flag
  for a ticket edited after the cook started it.
- ✅ Tests: `tests/test_kitchen_display.py` (19).

### DC5 — Administration ✅
- ✅ ADMIN-017 paged lists. `app/utils/paging.py` extracted from POS-014
  (`Page`, `coerce_page`, `paged`) and reused: `/admin/payments` (+ method
  filter) and `/admin/audit` (+ event filter) are paged, with a shared
  `partials/_pager.html` that carries every current filter into both links.
  **Closes STATUS known issues #12 and #39.** The payment totals are
  computed over all matching rows in SQL, so a figure never changes as an
  admin pages.
- ✅ ADMIN-005 customer management: `search_accounts` (username/email, with
  `%` and `_` escaped so an admin's characters stay literal) and
  `account_history` → `/admin/accounts/<id>`, showing orders, ledger
  payments and reservations with lifetime spend and outstanding balance.
  Read-only by design: every action keeps its own POST route and its own
  target rules (AUTH-009). Lists bounded to 20; the figures cover every row.
- ✅ ADMIN-013 operational reports: `/admin/reports/operations` —
  preparation times (from the KITCHEN-002 timestamps, with a late count over
  30 min), table turnover over completed orders only, and reservation
  outcomes. Same range controls as the sales statement, cross-linked both
  ways. **Every figure traces to rows an admin could count by hand**; a
  quiet period reports zero, never a modelled guess. An order with no table
  is excluded from turnover rather than overstating how hard the room worked.
- ✅ Tests: `tests/test_admin_operations.py` (45).
- Route counts 81 → 83 rules, 63 → 65 workforce pairs.

### DC7 — Inventory ✅
- ✅ INV-003 paged, filterable movement history (`history_page`,
  `coerce_movement_type`) on the shared `app/utils/paging.py`. The old
  `history()` capped at 200 rows with **no offset**, so a busy ingredient's
  older movements could not be read at all.
- ✅ **A real authorization defect fixed.** `/staff/inventory/<id>` decided
  who may record an ADJUSTMENT with `get_current_user().role == Role.ADMIN`
  — a legacy global-role test from before membership authorization (DC1).
  Owner, Admin **and Manager** all hold `INVENTORY_ADJUST`, and
  `record_movement` has always enforced it, so a **Manager was offered no
  adjustment option although the service would have accepted one from
  them**. The page now asks `holds(actor, INVENTORY_ADJUST)`. The service
  was right; only the page was wrong. Both halves are now pinned by tests,
  so they cannot drift apart again.
- ✅ INV-006 inventory and usage report (`build_inventory_report`,
  `GET /admin/reports/inventory`): consumption, wastage, purchases,
  corrections, movement counts and the waste share per ingredient, plus a
  low-stock banner from `Ingredient.is_low`. Busiest first; quiet
  ingredients still listed with zeros.
- ✅ **Quantities only, no money** — D-INV-01 (costing method) is undecided
  and per-purchase prices are not recorded (known issue #36). A test asserts
  no currency appears in the table, and the page says so in plain words.
- ✅ Tests: `tests/test_inventory_reporting.py` (36).
- Route count 83 → 84 rules, 65 → 66 workforce pairs.

### DC8 — Cloud AI (Gemini) ✅ *(live call unverified)*
- ✅ AI-002 provider module (`app/services/ai_provider.py`): the only module
  that talks to an external AI service. Bounded timeout, pinned API
  version, every failure mode mapped to a short human reason, nothing on a
  core-operations path. **The key is sent in a header, never the URL**, is
  excluded from every exception message, and `redacted()` strips it from
  provider text before anything could log it.
- ✅ AI-003 off by default, with **two distinct** unavailable states:
  "switched off" (a choice) and "on with no key" (an unfinished
  installation). Under test cloud AI is off and unkeyed, so no test can
  reach the provider or spend by accident.
- ✅ AI-004 via a new **organization-scoped** `AI_USE` permission, so
  Manager and Staff are excluded by the existing scope rule rather than a
  second list. All pinned counts updated with before/after: Owner 26/0 →
  27/0, Admin 25/1 → 26/1, Manager 14/12 → 14/13, Staff 10/16 → 10/17;
  catalog 26 → 27; scope split 8/18 → 9/18 (**branch side unchanged**).
  Enforced in the service too (AUTH-009), and a denial is not metered.
- ✅ AI-005 restaurant-scoped instructions, sent in the provider's own
  `systemInstruction` field so a long question cannot displace them.
- ✅ AI-006 insights, with a new `sales.top_items()` for menu performance
  (from line **snapshots**, so a renamed or re-priced dish still reports
  what it earned). **D-AI-01 is undecided**, so the most conservative
  reading was taken and stated everywhere: aggregates only, **no personal
  data of any kind**, nothing sent in the background. Asserted against the
  real outbound body, not just the helper.
- ✅ AI-007 metering (`ai_usage_events`, migration `9b7c3e5d8f21`): one row
  per attempt including failures, REFUSED kept distinct from FAILED, token
  counts **nullable and never estimated**, and neither the question nor the
  answer stored.
- ✅ AI-009 offline behaviour, including an explicit check that the staff
  queue, kitchen board and sales report still serve 200 during an outage.
- ⛔ AI-008 (cost in USD/NPR) **deliberately not built** — NOT DECIDED
  (D-AI-03, price table and exchange-rate source). A test asserts no
  currency appears in the usage panel, so it cannot be half-implemented by
  accident later.
- ❗ **NOT VERIFIED: no live Gemini call has ever been made.** No API key
  exists in this environment; the HTTP layer is tested against a stubbed
  transport only. This is an outstanding verification, not a working
  integration, and is recorded as such in the MRDR.
- ✅ Tests: `tests/test_ai_assistant.py` (56).
- Route count 84 → 85 rules, 66 → 68 workforce pairs (one rule, two methods).

### DC9 — Organization and branches ◐ *(one of four; three blocked)*
- ✅ ORG-004 organization/branch/installation overview
  (`/admin/organization`): the same identity the CLI prints, read from the
  same services so the two cannot disagree. **Read-only** — no form, no
  POST, one GET route, asserted. Consistency issues are **reported, never
  repaired**, because an automatic repair of an identity relationship is a
  change no audit could later explain. A broken identity renders as an
  explanation rather than a 500.
- ✅ **First use of `organization.view`.** AUTH-007 granted it and nothing
  mapped it, which was flagged at the time rather than invented around;
  this is the resolution, and a test now pins that it gates *exactly* this
  one read-only route.
- ✅ Tests: `tests/test_organization_overview.py` (22), including that
  rendering the page makes no outbound request.
- ⛔ **ORG-005 not built** — D-ORG-01 undecided (whether operational rows
  carry a branch id). Cheap to add, expensive to undo: it would reach
  orders, payments, inventory, reservations and every query over them.
- ⛔ **ORG-006 not built** — blocked on D-ORG-02, whose four questions are
  all open (attribute boundary, identifier scheme, synchronization
  assumptions, branch visibility). A customer identity schema is the
  hardest thing here to migrate afterwards; a guessed boundary would create
  work to undo rather than a foundation to build on.
- ⛔ **ORG-007 not built** — blocked on D-ORG-03. The crux is
  override-survival: the approved direction requires that sharing never
  overwrite a branch's local menu decisions, which cannot be implemented
  without knowing which side wins when a template and a local override
  disagree. Either guess fails invisibly until a branch sells the wrong
  dish at the wrong price.
- Route count 85 → 86 rules, 68 → 69 workforce pairs.

### DC10 — Configuration and UX ◐ *(five of seven; two blocked)*
- ✅ UX-006 configurable reservation slots (`reservation_settings`,
  migration `a4c8e2f6b905`). **Stored as first sitting / last sitting / slot
  length, not an arbitrary list** — the double-booking guarantee rests on
  non-overlapping slot starts, so deriving them this way makes non-overlap
  true *by construction* and an administrator cannot configure a schedule
  that lets two parties hold one table. A property test walks the whole
  configuration space. Existing bookings are untouched (settings are read
  only when validating a *new* booking), and the page lists any booking
  stranded by a narrowed schedule rather than letting it be discovered when
  a guest arrives. **Found and fixed a real gap:** `/reservations/new` was
  still offering the hard-coded constant, so a customer could pick a sitting
  the validator would then refuse. 43 tests.
- ✅ UX-002 branding and logo. Three independent checks (allow-listed
  extension, **magic bytes**, 512 KB cap), a **server-generated filename**
  so the uploaded name never touches the filesystem — traversal and
  overwriting are impossible, not filtered — storage outside the package,
  and a serving route that takes no path from the caller. **SVG is refused
  on purpose:** it can carry script and this file is served from the
  application's own origin under `script-src 'self'`. No image decode
  (Pillow is not a dependency), so the bytes are treated as untrusted and
  never parsed. A refused upload leaves the previous logo working; a missing
  file reads as "no logo" so a restored backup without the upload directory
  does not break the pages. 48 tests.
- ✅ UX-008 receipt formatting — delivered with POS-010 in DC3; the logo now
  prints above the name, bounded so a large upload cannot push the bill off
  the paper.
- ✅ UX-012 / UX-013 / CUST-019 audits, written as a **sweep over every
  template** so a page added later is audited without anybody remembering.
  **One real defect found and fixed:** `inventory/recipe.html` had an
  unwrapped table that could push its card wider than a phone screen. Three
  apparent empty-state gaps were inspected and left alone — they are form
  error loops, a select's options and a list already inside an `{% if %}` —
  and the sweep now distinguishes those from row loops. 46 tests.
- ⛔ **UX-009 not built** — D-CUST-02 undecided. What remains is a
  per-account language preference, and that decision also asks whether the
  chrome itself should be translated; a stored preference that changed menu
  text but left the interface in English is a different product from one
  that changed everything, so building the column would pre-empt it.
- ⛔ **UX-011 not built** — D-CFG-04 undecided, and that decision *is* the
  question of whether a guided first-run wizard should exist in the web UI
  at all. A wizard is not a small thing to withdraw once installations have
  been through it.
- Route count 86 → 90 rules, 69 → 73 workforce pairs.

### DC11 — Integration and closure ✅
- ✅ INT-003 live dashboard updates. D-UX-02 is one of the few decisions the
  register marks as *not* needing the product owner, so the default is the
  mechanism already used by the kitchen board, the staff queue and the table
  board. **The customer dashboard deliberately does not refresh** — CUST-013
  already refreshes the active order page, and reloading a page somebody is
  reading to re-render a recommendation is a cost with no benefit.
- ✅ INT-004 cross-role consistency (`tests/test_cross_role_consistency.py`,
  20 cases). The question it answers is *does one order look the same from
  every chair in the restaurant?* — one order's total read from six
  interfaces plus the report figure; a part-paid balance from five;
  `amount_settled` **re-derived independently from the ledger rows** to
  prove the ledger is its only writer; stock agreeing across the ingredient
  row, the movement rows, the ingredient page and the usage report; the
  deduction happening exactly once however the order was edited; a
  cancelled order absent from every figure rather than merely marked; the
  AI context agreeing with the reports it summarises; and privacy checked
  as part of consistency, since agreement must never mean over-sharing.
- ✅ INT-005 documentation reconciliation — **all thirteen §H conflicts**
  addressed, with a Resolution column added to the register. Two principles:
  a current-state document must be *correct* (STATUS, README, HANDOFF,
  DATABASE_SETUP_GUIDE, PRODUCTION_READINESS corrected directly, and stale
  figures replaced with pointers), and a historical document must *say so*
  (ARCHITECTURE, DATABASE, PROJECT_PROGRESS, CHANGELOG and the three
  handoffs given dated headers naming what is no longer true, **not**
  rewritten). `CHANGELOG.md` was deliberately **not** reconstructed from git
  history: a changelog written after the fact looks contemporaneous and
  invites trust it has not earned.
  - The most misleading was **DOC-04** — "an order is paid in full or not at
    all", untrue since M7.5.2 and the opposite of what FIN-005/008 exist for.
  - The costliest to a developer was **DOC-09** — two code comments naming
    `app/services/payments.py` as the payment writer, a file deleted in
    M7.5.4.7.
  - **DOC-13 needed nothing:** FIN-008 fixed it in DC6.
- ✅ INT-006 deferred-work hand-off. §I reviewed, items the campaign closed
  struck through, the owning phase named, and the **NFR-001 validation plan
  delivered as a runnable harness** rather than a plan on paper.
- Route count unchanged (INT-003 is a template change).

### NFR-001 — Capacity, measured ◐ *(acceptance blocked on D-NFR-01)*
- ✅ `scripts/capacity_probe.py` — seeds a **disposable** database (it
  refuses anything else) and times every query behind a page whose cost
  grows with the restaurant's history. **Run at the approved scale: 1,000
  customers, 10,000 orders over a year, 8,207 paid.**
- ✅ **The paged queries are genuinely bounded**: page 50 of the staff queue
  costs the same as page 1 (29 ms vs 21 ms). This is the property POS-014
  and ADMIN-017 were built for, and it **could not have been measured before
  them** — the queue previously loaded every row. §I.3's unbounded-query
  item is closed with evidence rather than assertion.
- ❗ **One real finding: the twelve-month sales report takes 778 ms** and
  grows with the range, an order of magnitude worse than anything else
  behind an admin page. The cause is **not** the Python aggregation a
  comment blamed, and that comment's "100k+ orders" threshold was optimistic
  by an order of magnitude: `_rows()` carries **three correlated scalar
  subqueries that run once per order**, about 30,000 executions at 10,000
  orders. Fix: one grouped join with the aggregation in SQL. **Deliberately
  not attempted** — it is the most financially sensitive query in the
  application and deserves its own milestone with the sales tests as the
  safety net. The comment now carries the measured figures and the cause so
  nobody re-derives them; the monthly statement, which is the common case,
  is 49 ms.
- ❗ **No capacity claim is made.** These are local SQLite figures, one
  machine, single-threaded, no HTTP, no rendering, no concurrency. They say
  nothing about MySQL, a real server, or what a member of staff
  experiences. **D-NFR-01 is undecided**, so there are no targets to compare
  against and the requirement stays open.

### Security hardening ◐ *(the one executable item done; the rest need credentials)*
- ✅ **Audit-log retention** (`flask audit retention`,
  `app/services/audit_retention.py`) — STATUS #8 and PRODUCTION_READINESS S9,
  both now closed. Built to be conservative, because deleting an audit row
  destroys evidence: a **dry run by default**, a **90-day floor** however it
  is asked for, **security events kept longer than operational ones** (and
  the classification is *derived from the event names*, so a security event
  added later is covered without anybody remembering), batched deletion so a
  first run on an old installation does not hold one long lock, a ceiling
  that refuses an oversized run rather than grinding, and **the deletion
  itself audited in the same transaction** — there can be no deletion
  without its explanation. Deliberately **not reachable from any route** and
  **not scheduled**; a test asserts both by grep. **No archive step**,
  because "where" is an undecided operational question and a half-archive
  would leave somebody believing they had one — the CLI tells the operator
  to take a backup first. 43 tests.
- ⛔ Penetration testing — needs outside help.
- ⛔ Gemini security review — **needs an API key**; the integration has never
  contacted the real service, so what needs checking against reality does
  not exist yet.
- ⛔ Live privilege-separation drill — needs `QJ_MYSQL_ADMIN_PASSWORD` and a
  real server.
- ⛔ AI-stack advisories (13, report-only, optional dependency) and CI
  maintenance — upstream and CI-side.

### Deployment preparation ✅ *(prepared; nothing executed)*
- ✅ **Readiness probe** `/readyz` (PRODUCTION_READINESS D7, now DONE):
  checks the database, the **migration head against the head the code
  expects** — the failure where a process starts happily against an old
  schema and then breaks on whichever feature needs the missing column —
  and Redis only when one is configured. **Not public**, as D7 requires:
  token-gated, constant-time compared, in a header rather than a query
  string, and **absent rather than open when unconfigured** (404, as for a
  wrong token, so a caller learns nothing). 503 when not ready. 24 tests,
  most of them about disclosure rather than the checks.
- ✅ **Version in code and admin view** (R1): `app/__init__.py` and the
  organization page. Deliberately **not** on `/health` or any public page —
  a version number tells an attacker which advisories apply — and asserted
  absent from both.
- ✅ **`docs/DEPLOYMENT_AND_PILOT.md`**: service, proxy, TLS and probe
  requirements; the MySQL verification that must come **first**; what is
  still outstanding and owned by whom.
- ❗ **Nothing in it has been executed.** No server provisioned, no TLS
  obtained, no Redis deployed. Every command is written for an operator and
  has not been run here.

### Pilot package ✅ *(prepared; needs a restaurant)*
- ✅ `docs/DEPLOYMENT_AND_PILOT.md` §5: a pre-visit checklist, an
  installation-day sequence, a **smoke test done as the restaurant** with
  the real menu, the training points worth saying out loud, and what to
  watch in the first week.
- ✅ The smoke test names the things **never verified**: printing a receipt
  on real hardware, the kitchen board on a real wall display, the staff
  queue on a real phone, and a restore onto a different machine.
- ❗ Needs a real restaurant, real hardware and a real menu. Not something a
  development campaign can supply.

## Work log

### 2026-11-19 — session start
- Verified: branch `main`, HEAD `af7105d`, 5 commits ahead of `origin/main`,
  AUTH-007 Phase 2 uncommitted (10 modified files + `tests/test_permission_resolution.py`).
- Environment: Python 3.10.11 (`.venv_new`), local MySQL 8.0 service running
  (developer DB only — not used), no Docker, no Redis.
- Last full local SQLite run (working tree): 4021 passed / 70 skipped / 1 xfailed.

### 2026-11-19 — DC3, DC4, DC5

**One real regression found and fixed, in the test fixtures rather than in
the product.** Adding DC3's three columns broke 18 migration tests: they
seed an old revision through *today's* services, and the ORM always maps
today's model, so every read of `Order` selected columns that revision does
not have. `tests/conftest.py::seeding_a_historical_schema` now seeds at
**head** — where model and schema agree — and migrates the database back
down to the revision the caller was at, restoring it from `alembic_version`
on exit. No call site changed, and each downgrade in that chain is one these
same modules already exercise directly.

Two further repairs, both of tests that had gone stale rather than of
behaviour:
- `test_staff_orders.py::test_17` patched `list_orders_for_staff`, which
  POS-014 replaced; re-pointed at `list_orders_for_staff_page` so it still
  asserts that an unexpected failure reaches the client as a generic 500.
- `test_m5_migration.py` pinned the head revision; updated to
  `8e4f2a6b1d37`.

### 2026-11-19 — DC7, and a fixture-cost correction

DC7's authorization finding is recorded above. One further note, about the
DC3 fixture change: `seeding_a_historical_schema` is used far more widely
than the 18 tests that needed it, and taking the migration round trip on
**every** call made the suite dramatically slower (a first full run was
still at ~49% when it would normally have finished). The round trip is now
taken only when the live schema is genuinely missing a column today's ORM
maps, which one inspector pass decides. Callers already at a fitting
revision pay that pass and nothing more.

### 2026-11-20 — DC8, DC9

**A process correction worth recording.** While the DC7 verification run
was in flight I judged that editing `.py` files was safe, because pytest
has already imported them. That was wrong for two classes of test: ones
that spawn a *fresh interpreter* (the policy-inertness check) and ones that
compare the *models* against the migrated schema. Three failures in that
run were artefacts of my own concurrent edits rather than real defects, and
the run had to be discarded. Since then every verification run has been
left strictly alone, and the DC8 run that followed was clean apart from
three genuinely-pinned lists needing the new table and permission.

**Three stale pins updated** after the clean DC8 run, each a real
consequence of new work rather than a test weakened to pass:
`tests/test_foundation.py` (the table list now includes `ai_usage_events`),
and `tests/test_auth_context.py` plus
`tests/test_permission_resolution.py` (the Admin delta over the
compatibility grant is now `organization.view` **and** `ai.use`).

**One test helper generalised rather than loosened.**
`tests/test_permissions.py` compares every workforce route against the
pre-membership compatibility grants. Two permissions are held by no legacy
global role — `organization.view` (added by AUTH-007, unmapped until now)
and `ai.use` (new in DC8) — so routes gated on them have no O3.1 behaviour
to reproduce. They are listed in `NO_COMPATIBILITY_BASELINE` with the
premise itself asserted, instead of relaxing the comparison that protects
the other sixty-odd routes.

## Next exact action

**Full local SQLite suite at campaign close (clean run, no concurrent
edits): 5,062 passed, 94 skipped, 1 xfailed, 0 failed** (19m35s). The
figure at the close of DC11, before the security-hardening and
deployment-preparation work, was 4,987 passed.

**DC1–DC8 are implementation-complete; DC9 is one requirement of four, with
three blocked on named decisions.** Route map 86 rules / 69 workforce
pairs; migration head `9b7c3e5d8f21`.

1. **DC10** next — UX-002/006/008/009/011/012/013 and CUST-019. Check each
   against §5 before building: several UX items depend on D-CFG-01…04 and
   D-UX-01, and anything whose acceptance criteria are still "to be written
   from" an unresolved decision must be reported as blocked rather than
   guessed at, as ORG-005/006/007 were.
2. Then DC11 (INT-003…006), NFR-001 capacity, security hardening,
   deployment preparation, pilot pack.
3. PROJECT_PROGRESS.md still needs its DC1–DC9 milestone sections. STATUS.md
   has had #3, #12, #37, #39 and the open-order-editing gap closed; its AI
   section needs the DC8 entry, including that **no live Gemini call has
   been made**.
4. **Decisions now blocking approved scope** — worth putting to the product
   owner together, since several are cheap to answer and each is holding up
   finished machinery:
   - **D-ORG-01** — do operational rows carry a branch id in this campaign?
   - **D-ORG-02** — the customer identity boundary (ORG-006, four open
     questions).
   - **D-ORG-03** — menu template override and update-collision rules
     (ORG-007).
   - **D-AI-03** — AI price table and USD→NPR rate source (AI-008).
   - **D-POS-02 / D-POS-03** — receipt contents and numbering, and
     open-order editing rules. **Already implemented under assumptions
     stated in the MRDR**; these need confirming, not deciding from
     scratch.
   - **D-KIT-02** — the form of the kitchen new-order alert. The visual
     alert is delivered; any sound or hardware needs this.
   - **D-INV-01** — stock valuation method (blocks any money figure in the
     inventory report, and ingredient costs, known issue #36).


---

# DC12 — RMS development completion sweep (2026-11-20)

A code-level sweep rather than another checklist pass, on the instruction
not to treat the 125-row register as a ceiling. HEAD is still `af7105d`;
nothing staged, committed or pushed.

## What the sweep found

A grep of the whole application for `TODO`, `FIXME`, `XXX`, `HACK`,
"not implemented", "coming soon" and "stub" returns **nothing** outside
vendored assets (the single hit is a comment in `config.py` about tests
stubbing the AI transport). The same for dead UI: no `href="#"`, no empty
`href`, no `onclick`. So there is no half-written code hiding in the tree,
and the real findings had to come from comparing *intent* against
*behaviour*.

### 1. Sales-report performance — addressed (mandated)

`app/services/sales.py::_rows` replaced its **three correlated scalar
subqueries** (about 30,000 executions on a twelve-month, 10,000-order
report) with **one grouped aggregate** over `payment_ledger_entries`,
outer-joined to the order and restricted to the report's own range.

Equivalence was proven *before* the production code was touched: both
queries were run over a disposable 10,000-order database and compared
row-by-row across four ranges (one day, one month, twelve months, beyond
all data) — **identical on every row of every range**, including the
NULL/0 distinction on all 1,793 orders with no payment entry, which is
load-bearing (a 0 there would reclassify an unpaid order as paid).

Measured, same database, medians of five warm runs:

| | before | after |
| --- | --- | --- |
| `_rows`, twelve months | 254 ms | 153 ms |
| `totals_for`, twelve months | 247 ms | **91 ms** |
| `build_report`, twelve months | 250 ms | 232 ms |

**Two honest corrections to the earlier finding.** The 778 ms first
recorded included cold query-compilation; warm, the same report is ~250 ms.
And the earlier note blamed the correlated subqueries for the whole cost —
they were *a* cause, not *the* cause. `Totals.add` runs ~35,000 times
because every completed order is added to four buckets (overall, day,
source, hour) and sometimes a fifth (table). That remainder is deliberately
not pushed into SQL: it would mean several more grouped queries over the
most financially sensitive data in the application for a bounded gain. The
figures and the reasoning are recorded at the call site.

The 459 sales, ledger, refund and payment tests pass unchanged.

### 2. Customer order history was unbounded — fixed

`orders.history` called `list_orders_for_user`, whose own docstring
reserves it for internally-capped reads and points at
`list_orders_for_user_page` for "a page that grows with history". The paged
function was built for this page in POS-014/NFR-001 and the route was never
switched to it, so a long-standing customer's history rendered **every
order they had ever placed** in one response. Nothing failed; the page just
grew. Now paged, with the pager macro and four tests.

### 3. `?page=` overflow — a 500 on every paged list (real defect)

Surfaced by the new tests. `coerce_page` promises in its own docstring that
it "never raises … a bad `?page=` is a typo or a crawler", but it returned
whatever integer the query string held; `paged` multiplied it into an
OFFSET, and `?page=99999999999999999999` overflowed the driver:
`OverflowError` → **HTTP 500 on the audit trail, payments, inventory, the
staff queue and the customer's history**, from a URL anyone can type. Now
clamped to `MAX_PAGE = 1_000_000` (a page that far out is empty anyway),
with the unit case added to the existing "never raises" parametrisation —
which had not covered it — and a route-level test on two admin lists.

### 4. CUST-014 completed; CUST-015 was already done

The register listed two remainders for these. Inspection of
`orders/detail.html` shows **both the ledger refund entries and the
"Still to pay" balance are already rendered** — closed by DC6/FIN-005 after
D-FIN-01 was approved, and the register entries are simply stale.

The one genuine remainder, "no cross-order payment history view", is now
built: `payment_history_for_user` plus `GET /orders/payments`, reachable
from the nav and the orders page. Three deliberate limits, each tested:
ownership inside the query (joined through the order, as
`get_order_for_user` does it); **payments and refunds only**, since
adjustments and corrections (FIN-004) are staff-side bookkeeping; and
**no customer-level total**, because that is FIN-007 and depends on
**D-FIN-05, which is undecided**.

The route-inventory guard caught the new endpoint, as designed; the
baseline row and the pinned count (91 → 92) were updated on purpose.

## Evidence

`tests/test_customer_payment_history.py` (8, new),
`tests/test_orders.py` (+4), `tests/test_admin_operations.py` (+2).
`test_authz_baseline_routes.py` + `test_final_audit.py`: 1,031 passed.
Sales/financial selection: 459 passed. Customer/order selection: 934 passed.

**Full suite at DC12 close: 5,088 passed, 94 skipped, 1 xfailed, 0 failed**
(20m54s, local SQLite). The three touched test files collect 90 tests
between them. A follow-up run of the three files most affected by the final
cleanup (removing the import `list_orders_for_user`, now dead in
`app/routes/orders.py`) passed 1,063.

**Process note.** The full suite was left strictly alone while it ran; the
one `.py` cleanup identified during it was queued and applied afterwards,
then re-verified. Editing source mid-run is the error that invalidated a run
earlier in this project.


---

# DC13 — D-POS-02: receipt numbering and printer paper width

**2026-11-20.** The owner answered D-POS-02 in part. This milestone
implements only the approved work, and deliberately leaves the unresolved
part unresolved.

## What the owner decided

1. **Invoice numbering — the order id is the bill number.** No separate
   invoice sequence; no gapless numbering at this stage.
2. **Printer compatibility — support both 58 mm and 80 mm** thermal rolls.
3. **Tax identification and other legally required fields — explicitly left
   unresolved.** Nothing may be assumed, invented, or claimed compliant.

## 1. Numbering — nothing to build, something to pin

The receipt already printed the order id, so the approved decision needed no
behaviour change. What it needed was **guards against drift**: the bill is
now labelled `Bill / order #<id>`, and tests assert that no second number is
printed, that a reprint prints the same number, and that **no table, column
or sequence anywhere in the mapped schema allocates an invoice number** —
the option that was declined, asserted as absent rather than assumed absent.

## 2. Paper width — the real work

`app/services/receipt.py` (new) holds the two roll layouts;
`restaurant_profile.receipt_paper_width` (migration `c3a9e5d17f64`) holds
the one this till uses. 58 mm or 80 mm, set at `/admin/settings/restaurant`
by whoever can already edit the profile, because the roll is a property of
the hardware at this till rather than a preference.

**The page box is sized to the printable width, not the paper width**
(58 → 48 mm, 80 → 72 mm). A thermal head cannot reach the edge of the roll,
and the right-hand column of a receipt is every money value on it — sizing
to the paper is exactly how a total looks perfect on screen and comes out
cropped. `@page { size: <roll>mm auto }` with an auto height, because
receipt paper is a continuous roll and not a sheet.

The narrow roll is a **smaller layout, never a shorter bill**: the type
steps down (the totals least, and nothing below a 9.5 px floor a 203-dpi
head still resolves), the item name is the one column allowed to wrap, and
`overflow-wrap: anywhere` stops a space-less dish name pushing the amount
off the ink. A parametrised test renders both widths and asserts the *same*
set of facts — every line, unit price, quantity, line total, note, discount
reason, ledger entry, settled total and balance — is present in each.

`?paper=58mm` / `?paper=80mm` previews the other roll. It is a preview, not
a setting: the request writes nothing, which is asserted, and an
unrecognised value falls back to the configured width rather than failing
the page — the same tolerance `coerce_page` applies, for the same reason.

**Migration risk, and why it is tested at length.** The new column carries a
CHECK constraint, so SQLite rebuilds the table — and SQLAlchemy cannot
reflect CHECK constraints, so a plain batch rebuild would have silently
dropped `ck_restaurant_profile_singleton`, the only thing preventing a
second restaurant row. The migration passes an explicit `copy_from`
definition, and the tests assert all three constraints exist *and are still
enforced* afterwards, because a lost guard raises nothing anywhere.

## 3. The statutory fields — left open, on purpose

No PAN, VAT or other identifier field was added, and **no compliance claim
is made anywhere**; the receipt template says so in its own comment. The
register, the checklist and `docs/DECISIONS_PENDING.md` now record D-POS-02
as **partly answered**, with its third part needing verification by an
appropriate Nepal tax authority or a qualified accountant **before the first
real pilot**. D-POS-02 stays the pilot blocker and is not closed.

## What is still not proven

**No physical printer has been tested.** Both layouts are page geometry the
browser is given; the printable widths are the standard figures for the two
rolls, taken as given rather than measured on a device. POS-010 stays class
E, and its "what it needs" is now specific: a real 58 mm and 80 mm thermal
printer.

## Evidence

`tests/test_receipt_paper_width.py` (47, new),
`tests/test_receipt_paper_width_migration.py` (12, new). Migration chain:
**26 revisions, linear, single base `abf997064564`, single head
`c3a9e5d17f64`**, no branch points — verified through Alembic, and the
revision was exercised upgrade → downgrade → re-upgrade on a disposable
SQLite file. Route count unchanged at 92: the width is a query parameter on
the existing receipt route, not a new endpoint.

Regression batch (13 files, including the authorization baseline, the final
audit, POS, M5 and the migration guard): **exit 0**.

**Full suite at DC13 close: 5,146 passed, 95 skipped, 1 xfailed, 0 failed**
(12m04s, local SQLite, exit 0). The extra skip against DC12's 94 is the
MySQL-only case in `tests/test_receipt_paper_width_migration.py`, which
skips without `TEST_DATABASE_URL` and is counted, not hidden.

**One guard failed on the first full run, as designed.**
`tests/test_m5_migration.py` pins the current migration head after a full
downgrade and re-upgrade — its own comment says "update this each time a
later migration lands" — so it reported `c3a9e5d17f64` against the pinned
`b7d1f4a9c382`. The pin was updated and `scripts/verify_mysql.py`'s header
figures with it. That is the guard doing its job, not an expectation
loosened to make a run pass.

**Process note.** As at DC12, the suite was left strictly alone while it
ran. The two fixes above and one additional test (that the settings form
pre-selects the width already configured, rather than always offering
80 mm) were queued during the run and applied afterwards, then re-verified
by a second full run — which is the figure quoted above.

---

# DC14 — MySQL 8.0 verification of the whole campaign

**2026-11-21.** The largest standing risk in the project, closed. Everything
from DC1 onwards had only ever been run on SQLite.

## It was runnable all along

The previous session recorded this as "prepared, blocked on credentials",
having checked for a MySQL *service* and for `mysql`/`mysqldump` on `PATH`.
Both checks were too narrow, and the conclusion was wrong:

* a disposable database **`quick_junction_test` already existed**, with
  `ALL PRIVILEGES` granted to the application account — so no administrative
  credentials were needed to create one;
* `mysqldump.exe` and `mysql.exe` are present in the MySQL install folder,
  and `scripts/_backup_common.py::find_mysql_binary` **already looks there**
  when they are not on `PATH`.

Target: **MySQL 8.0.46**, `quick_junction_test`, head `c3a9e5d17f64`. The
developer database `quick_junction` was never written to: `verify_mysql.py`
refuses any target whose name does not end in `_test` or whose name matches
`DATABASE_URL`'s, and that gate fired correctly once during setup when the
two URLs were briefly made identical.

## What it found: nine defects, two of them deployment-blocking

The risk register rated this High on the argument that SQLite is forgiving
where MySQL is not, and cited the one historical MySQL CI failure (O3.3),
whose causes were collations and dialect-specific CHECK text. **Both causes
recurred.**

**Product defects — the campaign could not be deployed on MySQL at all:**

1. **The S1 owner-slot migration refused every MySQL database** (#44). MySQL
   returns `information_schema` CHECK text with its string literals escaped
   (`_utf8mb4\'admin\'`), so the migration's `'([^']*)'` regex captured
   `admin\` and no allow-list ever matched. It aborted, reporting a schema it
   "does not recognise", on databases that were perfectly correct. This
   revision is the first after the last MySQL-verified head, so it had never
   run there once.
2. **`ai_usage_events` could not be downgraded** (#45). The downgrade dropped
   `ix_ai_usage_events_actor_id` before the table, but that index backs the
   `actor_id` foreign key and MySQL refuses with error 1553. `DROP TABLE`
   takes its own indexes and FK with it, so the explicit drops were removed.
   The same flaw survives deliberately in three pre-M10 revisions as known
   issue #32.

**A defect in DC13's own new work:** the `receipt_paper_width` CHECK was
case-insensitive on MySQL (#46), so `'58MM'` would store and then fail to map
back to a `ReceiptPaperWidth`, breaking every page that reads the restaurant
profile. Hardened to `CAST(... AS BINARY)` in both the migration and the
model; because the column is new and uncommitted this cost no extra
migration. The pattern is now generalised as `exact_value_checks` in
`app/models/enums.py`, alongside the role-column precedent it came from.

**Harness and test defects — several tests were not testing what they
claimed:**

* **The shared test schema leaked between modules** (#47). `create_all()`
  only creates *missing* tables; it will not bring an existing `audit_logs`
  up to date. A migration-named module legitimately leaves the schema at an
  older revision, and the fixture wiped only *before* such modules — so the
  next module inherited it and failed on a pre-O2 CHECK, as errors with no
  obvious owner. It also explained a concurrency guard that passed alone and
  failed only after the full suite. The fixture now wipes after as well, and
  `verify_mysql.py` wipes between steps.
* **Four `@mysql_only` tests could never have passed** (#48):
  `pytest.raises(Exception)` cannot catch the `SystemExit` Flask-Migrate
  raises. Since `SystemExit` carries only a status, the failure injector now
  reports whether it actually fired — a stronger assertion than the string
  match it replaces. Three further CHECK expectations used `IntegrityError`,
  which PyMySQL reports as `OperationalError` (3819).
* **An Owner-slot test demonstrated a CHECK, not the slot** (#49). It
  disabled `ck_users_role` on `users` while writing to
  `organization_memberships`: wrong constraint, wrong table. Its four
  collision cases therefore passed because the *membership* CHECK rejected
  them — a false positive in a test whose entire purpose is to show the slot
  works alone. It now disables the right constraint and asserts the refusal
  names `uq_organization_memberships_one_owner`, so it cannot pass that way
  again.
* **A case-only ingredient collision** (#50) and **a flaky two-admin race**
  (#52), the latter intermittent only on MySQL under load: the loser of the
  race can be refused either because the account rule rejects it or because
  it has itself just been deactivated and lacks the permission. Both are
  correct; the test accepted only the first. It now accepts either and still
  asserts exactly one success, one refusal and one remaining active admin.

**One finding is left open, because it is a product question, not a defect:**
`ingredients.name` uniqueness means different things on the two engines, so a
SQLite installation holding both `'Rice'` and `'rice'` cannot be migrated to
MySQL (#51). Recorded as **D-INV-02** with options and a recommendation; not
decided here.

## Evidence

| Step | Result |
| --- | --- |
| Full suite on **MySQL 8.0.46** | **5,176 passed, 70 skipped, 1 xfailed, 0 failed** (1 h 06 m) |
| Full suite on **SQLite** | **5,151 passed, 95 skipped, 1 xfailed, 0 failed** (10 m 56 s) |
| Schema matches the models after migrating | 3 passed |
| Campaign migration tests | 76 passed, 22 skipped, 1 xfailed |
| Payment-ledger concurrency (real row locks) | 53 passed |
| Backup and restore drills | 48 passed — real `mysqldump` → restore round trips among them |
| CI guards | concurrency 15 · collation 3 · O1 6 · O2 45 · O3.3 84 · **campaign migrations 76/22/1 (new)** |

Every skip has a stated reason and is listed with `-rs`: SQLite-only cases
and known issue #32. The campaign migrations previously had **no CI guard at
all**, which is exactly why #44 and #45 went undetected; there is one now.

## What this does not establish

* **Not CI.** This was a local run. Nothing is committed, so CI's
  `test-mysql` job has still never seen the campaign.
* **Not privilege separation.** The run used one account holding every
  privilege on the test database, not the `qj_app`/`qj_migrator` split
  (risk §4 stays open).
* **Not performance on MySQL.** `scripts/capacity_probe.py` only accepts a
  disposable SQLite target, so the sales-report timings remain SQLite
  figures.
* **Nothing about** a browser, a device, a printer, a live Gemini call, a
  deployment or a pilot.

---

# DC15 — the browser pass (2026-11-21)

## Why this was run now

DC14 closed with "nothing about a browser" and recorded the attempt
honestly: the Chrome extension was not connected in that environment. It
was connected in this one. Of everything still outstanding, this was the
only item needing neither hardware, nor credentials, nor an owner
decision — so it was the next task by priority, not by preference.

## Setup

A throwaway SQLite database in the session scratchpad, migrated to head
`c3a9e5d17f64` and seeded by `scripts/seed_demo.py`; the Flask development
server on `127.0.0.1:5056`; Chrome driven through the extension. The
developer database was never touched and `DATABASE_URL` was overridden per
command, never edited.

`scripts/http_smoke.py` was run first against the same server as a
precondition: **52 checks, all passed.** Three fewer than DC14's 55 because
the three receipt checks need an order to exist and this database had just
been seeded — the receipt was instead rendered in the browser at both
widths later in the pass, which is the stronger check of the two.

## Viewport

**1265 x 575 CSS px**, the browser's own, and the only one obtainable.
`resize_window` reports success and changes nothing: `innerWidth` stayed at
1280 through every attempt, including after leaving full screen. The screen
is 1280 x 800 CSS px at `devicePixelRatio` 1.5, so 1920 px was unreachable
in principle, not just in practice.

Two further routes to a 390 px viewport were tried:

* **A same-origin iframe at 390 px.** `contentDocument` came back `null`:
  blocked by the application's own anti-framing header. Worth keeping as a
  result rather than an obstacle — it is browser-level evidence that the
  header is honoured, which no header-string assertion can give.
* **`window.open(..., 'width=390,height=844')`.** Blocked; no user gesture.

Recorded as outstanding, with the procedure, in `docs/TECHNICAL_RISKS.md`
section 6.

## What was exercised

| Role | Pages |
| --- | --- |
| Anonymous | home, menu, login |
| Customer | sign-in, menu, add to cart, cart, checkout, **order #1 placed**, order detail |
| Staff | order queue, kitchen board, floor plan, order detail, **receipt at 58 mm and 80 mm** |
| Admin | sales, operations, inventory report, payments, audit, menu, accounts, organization, assistant, restaurant profile — in **both** themes |

**Zero console messages of any kind** throughout: no error, no warning, on
any page, in either theme.

Incidental confirmations, in a real browser rather than against a string:
`GET /logout` does not end a session (it redirected to the account page
with the session intact — logout is POST-only, as it should be), the theme
switch persists across navigation, and the submit-button "Working…" state
fires on the real sign-in POST.

## The defect

`/admin/reports/operations`: nine KPI tiles rendering at **40 px wide**,
labels clipped to `OR PRI`, `AV`, `SLO`, `OV 30 MIL`, the four
"Kitchen preparation" tiles overlapping at the left edge of a 957 px
container.

Measured rather than eyeballed: `getBoundingClientRect().width` was 40 for
every tile in a `d-flex gap-2 flex-wrap` whose own width was 957.

**Cause.** `.qj-kpi` carries `container-type: inline-size` so that
`.qj-kpi__value` can use `clamp(1.05rem, 12.5cqi, 1.9rem)` — a money value
sized against its own tile rather than the viewport, which is a good
decision and should stay. Inline-size containment also removes the element
from intrinsic-width calculation, so as a flex item the tile stops asking
for the width of its contents and shrinks to `padding: 1.1rem 1.2rem` plus
its border. The stylesheet already knew this and already fixed it — for
`.qj-page-header .qj-kpi` and `.qj-kitchen-head .qj-kpi`, the two regions
that happened to be noticed. Four other flex rows of tiles existed:
`reports/operations.html` (two), `admin/payments.html`,
`admin/account_detail.html` and `ai/assistant.html`.

**Why no test caught it.** The markup was never wrong. The DC10 structural
sweep asks whether a `<table>` can overflow and whether anything is pinned
wider than 320 px; a tile that collapses is neither. `http_smoke.py`
received HTTP 200 and the expected title. The defect existed only in
layout, and layout only exists in a renderer.

## The fix

`.qj-kpi-row > .qj-kpi { min-width: 11rem; height: auto; }`, with the class
added to all four rows. `admin/payments.html` also gained `flex-wrap`,
which it did not have: two 11 rem tiles side by side would otherwise force
a 320 px screen to scroll sideways.

**The one-line version was rejected deliberately.** A global `min-width` on
`.qj-kpi` would also hit the tiles placed by `partials/_dashboard.html`,
which get their width from a Bootstrap grid column — and 11 rem (176 px)
inside a `col-6` on a 320 px screen overflows the page. That trades a
collapsed tile for a sideways-scrolling page, which is worse. The
stylesheet comment now says so explicitly.

Verified in the browser after a server restart (the stylesheet is
cache-busted at start-up, so the first reload showed the old CSS and the
old `rows: 0` — worth knowing): all nine tiles **176 px**, labels complete,
`documentElement.scrollWidth === clientWidth`, and correct in the dark
theme too. `/admin/payments` likewise 176/176.

## The guard

`tests/test_responsive_and_empty_states.py`:

* `test_every_kpi_tile_sits_in_a_container_that_gives_it_a_width` — every
  `.qj-kpi` must sit in a grid column or in one of the three flex-row
  classes. It walks each template's `div`/`a` nesting to find the real
  ancestors. **A fixed lookback window was written first and failed**: the
  fourth tile of a row is further from its container's opening tag than any
  window worth picking, so the first version reported three false
  positives. Worth recording, because the obvious implementation is the
  wrong one.
* `test_a_kpi_row_does_not_pin_a_tile_wider_than_a_phone` — the flex-row
  minimum must stay inside a 320 px screen less its gutters, so the fix
  cannot later be widened into the defect it replaced.

Mutation-checked: removing `qj-kpi-row` from one row fails the first test;
restoring it passes. Module: **48 passed**.

## Documentation reconciled

`docs/TECHNICAL_RISKS.md` rated risk 1 (MySQL unverified) **High and
pilot-blocking** in its summary table while the section beneath it, rewritten
by DC14, said "closed 2026-11-21". The table was stale; both now agree.
Risk 6 was rewritten and dropped from Medium to Low. `docs/RELEASE_READINESS.md`
still listed MySQL verification among the missing evidence; corrected.
`docs/PRODUCTION_READINESS.md` S11 and O7 gained the browser evidence
(**neither became READY**). `CHANGELOG.md`'s gap notice now says DC1–DC15.

## What this does not establish

* **Not narrow widths.** 390 px, 768 px and 1920 px remain untested.
* **Not devices.** No phone, no tablet, no wall display, no printer.
* **Not CI.** Nothing is committed; CI has still never seen any of this.
* **Nothing about** a live Gemini call, a deployment or a pilot.

## Next exact action

Unchanged from DC14, and every item is the owner's: commit approval, then
D-POS-02's statutory receipt fields (the pilot blocker), D-INV-02, the other
19 decisions, D-NFR-01, and a Gemini key plus devices when a pilot is
scheduled. **No further RMS v1 engineering work is available that is not
blocked on one of those.**

---

# DC16 — capacity measured on the production engine (2026-11-21)

## Why

Three documents carried the same sentence in different words: the capacity
figures are SQLite figures, and `scripts/capacity_probe.py` only accepts a
SQLite target. The product runs on MySQL. So the one engine that mattered
was the one engine never measured — and D-NFR-01, when the owner answers
it, will be answered against numbers from the wrong database.

This needed no decision and no hardware. Only the probe's allow-list stood
in the way.

## What changed

`scripts/capacity_probe.py` now accepts **either** a throwaway SQLite file
(as before) **or** a MySQL database whose name ends in `_test` — the same
rule `tests/conftest.py` and `scripts/verify_mysql.py` enforce, plus the
same second check: it refuses a target that is the database `DATABASE_URL`
points at, however it is named.

Two supporting changes, both of which the first MySQL run demanded:

* **It drops the schema before creating it.** On MySQL the target is a
  shared `*_test` database that may still hold tables from an earlier run,
  and `create_all()` does not alter an existing table — the trap behind
  known issue #47. Without the drop, a run measures its predecessor's
  schema.
* **It no longer prints the password.** The script's first line of output
  was the full connection URL, and on MySQL that URL carries the
  application account's password. The output of this script exists to be
  pasted into a report. Found on the first MySQL run; see "The second
  defect" below.

## The results

1,000 customers, 10,000 orders over 365 days, medians of 5 runs, same
machine, same seed, both engines. Full table in `docs/TECHNICAL_RISKS.md`
section 2. The two headline rows:

| Query | SQLite | MySQL 8.0.46 |
| --- | ---: | ---: |
| staff queue, all orders (page 50) | 4.42 ms | 4.12 ms |
| sales report, twelve months | 193.80 ms | 195.66 ms |

**The engines agree to within about 1 % on every query**, and that is the
finding worth having.

It **confirms the correction DC12 made to its own performance analysis**.
DC12 found the twelve-month report's remaining cost was not the SQL but
the ~35,000 `Totals.add` calls in Python, and said so against the
expectation that the database was to blame. If the cost were in the
database, two different databases would not land within 2 ms of each other.

It also retires an assumption that has been load-bearing in this project's
documents for weeks: that SQLite figures were a reasonable stand-in for
MySQL ones. They were — but that is now measured rather than hoped.

One previously recorded expectation **was not borne out**, and
`docs/TECHNICAL_RISKS.md` section 8 now says so rather than dropping it:
the old correlated-subquery shape was predicted to be much worse on MySQL
than on SQLite. It cannot be tested, because that shape no longer exists in
the code, and reverting the fix to measure it is not worth doing. The
prediction is marked untestable, not quietly removed.

## The second defect

**The probe printed the application account's password**, in its first line
of output, every run. On SQLite nobody noticed, because a SQLite URL has no
credentials in it. The first MySQL run put
`mysql+pymysql://qj_user:<password>@127.0.0.1:3306/quick_junction_test` on
screen — in a script whose entire output is written to be pasted into a
capacity report.

Fixed by redaction, and the first fix was wrong in an instructive way: the
obvious regex, `://([^:/@]+):[^@]*@`, stops at the *first* `@`, so a
password containing `@` leaked its tail. The credentials are everything
before the **last** `@` of the authority, which is what the code now
computes by splitting rather than matching. Both cases are in the tests.

## The guard

`tests/test_capacity_probe_safety.py` — new, 20 tests. The probe is the
most destructive script in the repository: it drops every table in its
target and writes tens of thousands of rows. That was survivable by
construction while it accepted almost nothing; widening the gate without
testing it would not have been. It asserts the five accepted shapes, the
six refused ones (the developer database, `_testing` which is not `_test`,
a production-looking name, a non-probe SQLite file, an engine this project
does not run on, and a URL naming no database), the `DATABASE_URL`
collision check, that the drop precedes the create, that the output names
the engine it measured rather than a hard-coded one, and that no printed
URL carries a password.

None of them opens a connection.

## Files changed

`scripts/capacity_probe.py`, `tests/test_capacity_probe_safety.py` (new),
`docs/TECHNICAL_RISKS.md` (sections 2 and 8, and the ordering list),
`docs/STATUS.md`, `docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md`
(NFR-001), `docs/RMS_FINAL_COMPLETION_REPORT.md`,
`docs/PROJECT_COMPLETION_EXECUTION.md`, `docs/PROPOSED_COMMITS.md` and this
file.

## What this does not establish

**It is not a capacity claim, and D-NFR-01 is still undecided.** There is
no response-time, concurrency or throughput target to compare any of these
numbers against; that is the whole of risk §2 and it is unchanged. Both
runs are single-threaded, with no HTTP, no template rendering and no
concurrency, on a development machine. Nothing here says what a member of
staff experiences on a real server under real load.

---

# DC17 — known issue #13, the deprecated migration engine (2026-11-21)

## Why

Going through `docs/STATUS.md`'s open known issues looking for anything
that needed neither a decision, nor credentials, nor hardware, **#13 was
the only one left**: "`migrations/env.py` uses deprecated `get_engine()`
(breaks on Flask-SQLAlchemy 3.2)". It had been carried, unexamined, since
the 2026-10-03 audit.

## What was actually true

Two things, and the issue as written got one of them wrong.

**It does not break on 3.2.** `migrations/env.py` came from the
Flask-Migrate template, which tries the legacy `db.get_engine()` first and
falls back to `db.engine`. Flask-SQLAlchemy 3.2 removes the method, which
raises `AttributeError`, which the fallback already catches. The upgrade
would have been survived.

**But the deprecated path is taken on every single migration today**, on
the pinned Flask-SQLAlchemy 3.1.1, and says so:

```
DeprecationWarning: 'get_engine' is deprecated and will be removed in
Flask-SQLAlchemy 3.2. Use 'engine' or 'engines[key]' instead. If you're
using Flask-Migrate or Alembic, you'll need to update your 'env.py' file.
```

Confirmed by running `flask db current` under `-W error::DeprecationWarning`
and reading the traceback, rather than by reasoning about it.

That is worth fixing on its own terms. A deprecation that fires on every
run is noise, and noise is where the next deprecation hides.

## The fix

Four lines: try `db.engine` first, keep `db.get_engine()` as the fallback
for Flask-SQLAlchemy<3 and Alchemical, which have no `.engine`. The
comment at the call site records why the template's order is wrong here,
so nobody restores it from an upstream template later.

## Verified

Under `-W error::DeprecationWarning`, so a warning fails the command rather
than scrolling past:

| Path | Engine | Result |
| --- | --- | --- |
| `db upgrade` from empty, 26 revisions | SQLite | clean, head `c3a9e5d17f64` |
| `db downgrade` one revision | SQLite | clean |
| `db upgrade` again | SQLite | clean |
| `db upgrade` from empty, 26 revisions | **MySQL 8.0.46** | clean, head `c3a9e5d17f64` |

The MySQL run used the disposable `quick_junction_test` database, wiped
first with the suite's own `wipe_mysql_schema`.

## The guard

Two tests in `tests/test_migrations.py`:

* `test_the_migration_chain_raises_no_deprecation_warning` runs the real
  chain with warnings captured and fails on any `get_engine` deprecation.
  It asserts the **behaviour**, so it will also catch a future dependency
  that reintroduces one.
* `test_env_py_prefers_the_modern_engine_attribute` asserts the ordering in
  the source, so a revert shows up in the diff and not only in a warning
  count.

Mutation-checked: restoring the template's order fails both; restoring the
fix passes both.

## Files changed

`migrations/env.py`, `tests/test_migrations.py`, `docs/STATUS.md` (#13
closed), and this entry in `docs/PROJECT_PROGRESS.md` and
`docs/PROJECT_COMPLETION_EXECUTION.md`.

## What this does not establish

Nothing about Flask-SQLAlchemy 3.2 itself, which is **not installed and was
not tested** — the pin is 3.1.1 and DC17 did not change it. What is now
true is narrower: the application no longer *uses* the method 3.2 removes,
and the fallback that would have caught its absence is still there.

---

# DC15–DC17 — regression at campaign close (2026-11-21)

**Full suite on SQLite: 5,175 passed, 95 skipped, 1 xfailed, 0 failed**,
exit code 0, run on the final tree after every DC15, DC16 and DC17 change
was in place.

**5,271 collected**, which reconciles exactly: DC14's 5,151 passed, plus
the **24 tests these three milestones added** — 2 responsive guards
(DC15), 20 capacity-probe safety tests (DC16), 2 migration deprecation
guards (DC17) — plus the unchanged 95 skips and 1 xfail. Nothing else moved.

*A note on how the counts were read.* pytest's one-line summary did not
survive into the captured output. The figures above come from the
per-test progress characters, which are one per test, cross-checked
against `--collect-only` (5,271) and against an exit code of 0, which
rules out any failure or error. Recorded this way rather than quoted as
a summary line that was not actually seen.

**Also re-run on the final tree:** `scripts/http_smoke.py`, **55 checks,
all passed**, server log clean — the full 55 this time, because the
browser pass had left a real order for the receipt checks to print.

**What was not re-run: the full suite on MySQL.** DC14's 5,176 stands as
the MySQL figure. The DC15–DC17 changes are a stylesheet rule, five
templates, `migrations/env.py` and three test modules; of these, the only
engine-sensitive one is `migrations/env.py`, and **the full 26-revision
chain was re-run from empty on MySQL 8.0.46** (DC17), plus the capacity
probe (DC16). A full MySQL suite run takes about an hour and is the right
thing to do in CI once the campaign is committed, not a third time by hand.

---

# UI-1 — product-wide interface redesign (2026-11-21)

The owner asked for the whole interface to be transformed into a premium
SaaS product: premium minimalism as the foundation, with glassmorphism,
claymorphism and neumorphism used where each earns its place, dark and
light themes everywhere, and every template accounted for.

## The decision that shaped the work

`app.css` (1,666 lines) and `site.css` (635) already held a token system, a
component layer and -- the part that mattered -- **contracts nine test
modules assert against by path and by content**. Replacing them would have
produced a cleaner diff and a worse outcome.

So the redesign is a **third stylesheet**, `app/static/css/qj-ui.css`,
loaded **last** in all three shells. It is the authority for tokens and
components; the older sheets keep their layout underneath. A test asserts
the load order, because that order is the entire mechanism.

The same reasoning freed 29 templates: they share `.qj-page-header`, so
the class was given the new page-head design in CSS instead of 29 files
being rewritten to reach the same pixels.

## What was built

Four complete palettes (operations light and dark, customer dark and
**light**), a spacing/radius/type/motion/elevation token set, 16 button
variants with Bootstrap's own class names mapped onto them, and the four
treatments each confined to a role: **glass** for things that float
(topbar, customer nav, modals, dropdowns, toasts), **clay** for
high-intent controls and empty states, **neumorphic** for segmented
controls, minimalism everywhere else. A surface carries at most one.

**The POS was rebuilt** -- `staff/order_new.html`, from a three-column
table with a number box per row to a card grid with a sticky order panel.
The server contract is byte-for-byte identical, which is what makes it a
presentation change, and a test asserts each posted field against the
template.

**The customer site gained a light theme.** M6.1 built it dark-only, on
purpose. It now opens dark -- keeping the approved Obsidian + Champagne
identity -- and carries a full light token set and the switcher.

## What the browser found

Six defects, **every one of which rendered as valid HTML and passed every
test**:

1. Select chevrons tiling across the whole control.
2. **Every customer hero losing its scrim**, stranding white text on a
   photograph: `site.css` consumes `--qj-scrim` as a bare `r, g, b`
   triplet, and the new token set had redefined it as a complete `rgba()`.
3. The customer light theme resolving to nothing -- selectors anchored on
   `body`, when `data-bs-theme` is on `<html>`.
4. Hero type following `--qj-ink` into the light theme.
5. A toast stretched to a full-height panel.
6. **The whole floor-plan section being dead code**, written
   `.qj-table-card` when the markup says `.qj-tablecard`.

The sixth produced a reusable sweep -- every class the design system
styles that appears in no template and neither other stylesheet -- which
is in `docs/UI_REDESIGN_FINAL_REPORT.md` §5.

## Evidence

20+ pages in Chrome across four roles, **both themes in both shells**,
**zero console messages**, no horizontal overflow. **Two orders placed end
to end**: #1 through the rebuilt POS (Rs. 1,047.51, dine-in, T03, after
validation correctly refused a dine-in with no table) and #2 through
customer checkout (Rs. 394.37). `scripts/http_smoke.py` 55/55. The receipt
re-rendered at both paper widths. 57 new guard tests.

## One test was changed, deliberately

`test_m6_design.py::test_guest_pages_get_the_customer_design_system`
asserted the customer shell was dark-only with no switcher -- the M6.1
decision, which the owner's direction supersedes. The replacement is a
**stronger** contract: opens dark, **and** carries the pre-paint script,
**and** declares its default, **and** offers the switcher; plus two new
tests that the light theme resolves to tokens and that the hero does not
follow `--qj-ink` into it. No assertion was weakened.

## Not done

**No layout verified at 390, 768, 1024, 1440 or 1920 px.** The responsive
CSS is written and asserted; the rendering is not seen. The window will
not resize in this environment (the screen is 1280 px), a 390 px
same-origin iframe is refused by the application's own anti-framing header
-- which the brief forbids bypassing, and which was not bypassed -- and
sized popups are blocked with and without a real click. The manual
procedure is in `docs/UI_REDESIGN_PROGRESS.md` §5. No screen-reader pass
and no axe-style audit; neither tool is available here.

Nothing about business logic, pricing, the payment ledger, permissions,
CSP, CSRF or the printed bill changed. No dependency was added.

## Regression at the close of UI-1

**Full suite on SQLite: 5,237 passed, 95 skipped, 1 xfailed, 0 failed**,
exit code 0.

**5,344 collected**, against 5,271 before the redesign. The difference is
exactly **+73**: 71 guards in `tests/test_design_system.py` and 2 new
customer-theme tests in `tests/test_m6_design.py`. Nothing else moved --
no test was removed and none was weakened.

*How the counts were read.* pytest's one-line summary did not survive into
the captured output, so the figures come from the per-test progress
characters, cross-checked against `--collect-only` and an exit code of 0.
The run covered 5,333 of the 5,344; the other **11** are the
treatment-reachability cases, added after the run started, and the module
they live in runs **71/71**. Recorded this way rather than quoted as a
summary line that was not actually seen.

**`scripts/http_smoke.py`: 55 checks, all passed** against the redesigned
application, including the receipt at both paper widths.
