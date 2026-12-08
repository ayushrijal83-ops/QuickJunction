# Quick Junction — Project Progress

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


> **This file is a history, not a current-state document (INT-005, reviewed
> 2026-11-20).** Each milestone section describes what was true when that
> milestone shipped, including its "next milestone" paragraphs and statements
> such as "one payment per order" that later work superseded. It is
> deliberately **not** rewritten: the record of what was believed at each
> point is part of its value. For what is true now, read `docs/STATUS.md`;
> for requirement-by-requirement status, read
> `docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md`.



> **Historical milestone log.** For the current, verified state of the
> repository see **[`docs/STATUS.md`](STATUS.md)**; for the go-live gate see
> [`docs/PRODUCTION_READINESS.md`](PRODUCTION_READINESS.md). Where this log
> and `STATUS.md` disagree, `STATUS.md` is correct. Corrections made on
> 2026-10-03 (M0) are marked *[M0]*.
>
> **Quick Junction v0.9.0 is a prototype baseline and is not approved for
> production deployment** — "demo-ready" below means demonstration, not
> production.

Records work that was implemented and verified, milestone by milestone.

Last updated: 2026-11-01 (M6.2 — responsive customer order layouts; see
[M6.2](#m62--responsive-customer-order-layouts-)). Before that: 2026-10-08 (M6.1 — customer design system foundation; see
[M6.1](#m61--customer-design-system-foundation-)). Before that: M5 locale-switching fix, then M5 — menu & restaurant foundation; see
[M5](#m5--menu--restaurant-foundation-)). Before that: M4 — account security & staff onboarding
([M4](#m4--account-security--staff-onboarding-)). Before that: 2026-10-03 (M0 — production foundation: documentation
corrected, CI added, v0.9.0 baseline tagged; no application change).
Before that: 2026-09-30, Final UI/UX Transformation (see [Final UI/UX Transformation](#final-uiux-transformation)),
after **Milestone 16** — final integration, security and demo audit; the
live MySQL database is on the current schema. See [Final state](#final-state-end-of-m16).

> **Numbering note:** the Milestone 10 brief called itself "M08 — Restaurant
> Operations, Customer Dashboard, Table Reservation, Customer Order
> Cancellation & Sales Analytics". This document already has a Milestone 08
> (finalization), so the work is recorded as **Milestone 10** to keep history
> unambiguous.

> **Document history:** this file did not exist until the end of Milestone
> 04. Milestones 01–03 below were reconstructed by reading the repository
> and `docs/ARCHITECTURE.md` / `DATABASE.md` / `SECURITY.md`, not from a
> prior progress record — so their "tests run" and "verified" entries
> describe the state observable today, not a claim about what was executed
> at the time each milestone was originally built.

---

## Status at a glance

| Milestone | Scope | Status |
| --- | --- | --- |
| 01 | Foundation: app factory, config, logging, `/health` | ✅ Complete |
| 02 | Auth, roles, CSRF, sessions, rate limiting, audit trail | ✅ Complete |
| 03 | Menu data layer + menu management | ✅ Complete |
| 04 | Cart, checkout, order placement, order history | ✅ Complete |
| 05 | Staff order management + status workflow | ✅ Complete |
| 06 | Customer preferences + deterministic recommendation engine | ✅ Complete |
| 07 | Local Qwen inference + hand-authored dataset + LoRA fine-tune | ✅ Complete |
| 07.1 | Dataset rebalance (60→150) + V2 retrain + 3-way evaluation | ✅ Complete |
| 08 | Finalization: Bootstrap UI, MySQL E2E, security audit, demo readiness | ✅ Complete |
| 09 | Security hardening: server-side session revocation | ✅ Complete |
| 10 | Customer cancellation, tables, reservations, order source, sales reporting (brief "M08") | ✅ Complete (MySQL-verified) |
| 11 | Payments, admin refunds, paid-order cancellation rule, automatic table release | ✅ Complete (live MySQL-verified) |
| 12 | Tax (configurable, snapshotted) + staff/admin discounts | ✅ Complete (applied to live DB in M16 — known issue #34) *[M0]* |
| 13 | Inventory: stock, recipes, movement ledger, sale deduction | ✅ Complete (applied to live DB in M16 — known issue #34) *[M0]* |
| 14 | Kitchen screen: queue, one-tap workflow, prep timestamps and timings | ✅ Complete (applied to live DB in M16 — known issue #34) *[M0]* |
| 15 | UI/UX overhaul: design system, role nav, dashboards, admin payments + audit views | ✅ Complete (no schema change) |
| 16 | Final integration, security and demo audit | ✅ Complete |
| Final UI | UI/UX transformation: design system, imagery, sidebar shell, dark mode, Nepali Rs. format, redesigned dashboards/reports | ✅ Complete (no schema change) |

**Test suite: 718 passing, 7 skipped (MySQL-only), 0 failing on SQLite; 724 passing, 1 skipped, 0 failing on MySQL 8.0.46** (after the Final UI pass; `pytest`; in-memory SQLite by default for
application tests, temporary on-disk SQLite for migration tests; the LLM is
disabled in testing and never loaded).
**MySQL verification: COMPLETE** (MySQL 8.0.46; first verified in M08 at head `2d9f3b20045f`, current head **`f3a6d9b2e8c5`** *[M0]*; since M0 the full suite also runs on MySQL 8.0 in CI) — see [MySQL verification status](#mysql-verification-status).

---

## Milestone 01 — Foundation ✅

Application factory (`create_app`), three configs
(development/testing/production) with fail-fast `validate()`, two-channel
logging (`logs/app.log`, `logs/security.log`), `GET /health` returning
exactly `{"status": "ok"}`.

**Verified:** 10 tests in `tests/test_foundation.py` — factory builds,
unknown config rejected, testing config isolated, health endpoint exact
response, database configured, secrets never in responses, production
refuses debug/weak secret/SQLite.

---

## Milestone 02 — Auth, authorization, CSRF, audit ✅

- `User` (Argon2id via `argon2-cffi`, roles ADMIN/STAFF/CUSTOMER as a
  CHECK-constrained VARCHAR), `AuditLog` + `AuditEvent`.
- `/register`, `/login`, `/logout`; `/account/*` authorization-foundation
  endpoints.
- Session-based auth holding only a user id; user re-loaded from the
  database every request. `login_user()` clears the session first
  (fixation protection).
- `CSRFProtect` app-wide; in-memory login rate limiter (5 failures per
  IP+username per 15 min).
- `record_event()` — the only `audit_logs` writer; refuses sensitive
  metadata keys.

**Verified:** 29 tests in `tests/test_auth.py`.
**Migration:** `abf997064564_add_users_and_audit_logs_tables.py`.

---

## Milestone 03 — Menu data layer + menu management ✅

- `Category`, `MenuItem`, `Ingredient`, `MenuItemIngredient`,
  `CustomerPreference`. Price is `Numeric(10,2)`→`Decimal` with
  `CHECK (price > 0)`.
- Allow-listed enums (`cuisine`, `spice_level`, `dietary_type`) backed by
  real database CHECK constraints via `enum_column()`.
- Public menu (`/menu`, `/menu/<id>`) — active category + available item
  only. Admin/staff management (`/admin/categories/*`, `/admin/menu/*`) —
  STAFF may view, only ADMIN may write.
- 7 menu-management audit events.

**Verified:** 26 tests in `tests/test_menu.py`, including a raw SQL INSERT
proving the database itself rejects invalid enum values, SQL-injection
input stored inertly, and XSS payloads escaped by Jinja2.
**Migration:** `8d5ba0171efe_add_menu_data_layer_and_fix_missing_.py` —
also retrofitted two CHECK constraints that M02 had silently created as
bare VARCHARs (`create_constraint=True` was missing).

---

## Milestone 04 — Cart, checkout, order placement, order history ✅

### Implemented

**Models** (`app/models/order.py`, migration
`d8f3bfd0e2a9_add_cart_order_tables.py`):

- `Order` — `id`, `user_id` (FK→`users`, RESTRICT), `status`, `subtotal`,
  `total`, `created_at`, `updated_at`. CHECKs: `subtotal >= 0`,
  `total >= 0`. Index `ix_orders_user_created(user_id, created_at)`.
- `OrderItem` — `id`, `order_id` (FK→`orders`, CASCADE), `menu_item_id`
  (FK→`menu_items`, RESTRICT), `item_name_snapshot`,
  `unit_price_snapshot`, `quantity`, `line_total`. CHECKs:
  `quantity > 0`, `unit_price_snapshot >= 0`, `line_total >= 0`.
- `OrderStatus` — `pending`, `confirmed`, `preparing`, `ready`,
  `completed`, `cancelled`. **Only `pending` is ever written this
  milestone**; the full lifecycle exists so M05 is a new endpoint, not a
  schema change.
- All money is `Numeric(10,2)` → Python `Decimal`. No float anywhere.

**Cart** — session-only, no database table. `app/utils/cart.py` stores
`{menu_item_id: quantity}` in Flask's signed session cookie; no price,
name, or total is ever stored there. `app/services/cart.py` re-resolves
every line against the live `MenuItem` table on every read, enforcing
bounds (1–20 per item, ≤30 distinct items) and availability.

**Routes:**

| Route | Auth | Notes |
| --- | --- | --- |
| `GET /cart` | anonymous OK | live prices, re-resolved per request |
| `POST /cart/add\|update\|remove\|clear` | anonymous OK | CSRF-protected |
| `GET/POST /checkout` | login required | CSRF-protected |
| `GET /orders` | login required | own orders only |
| `GET /orders/<id>` | login required | ownership in query; 404 on mismatch |

**Checkout** (`app/services/orders.py::checkout`) — one transaction: parse
cart → reload each menu item → verify availability → verify quantities →
recompute every unit price and line total → sum subtotal/total → write
`Order` + `OrderItem` → commit. Any failure raises `CheckoutError` with a
full rollback; no partial order is possible. Cart cleared only after
success.

**Audit:** `order_created` (with `order_id` + `total` in metadata) and
`order_creation_failed` added to `AuditEvent` (now 14 events total).

### Tests run — 28 new, all passing

`tests/test_orders.py`, covering all 28 required scenarios: empty cart;
add valid item; unavailable item rejected; invalid menu id rejected;
zero/negative/excessive quantity rejected; cart update/remove/clear;
checkout requires auth; successful checkout; server-calculated
subtotal/total; client price/subtotal/total manipulation ignored; price
snapshot stored and immune to later menu edits; transaction rollback on
failure; history shows only own orders; IDOR rejected; customer cannot
change status; CSRF enforced; order-created audit event; unavailable item
rejected at checkout; quantity boundaries; Decimal precision; cart cleared
after checkout.

**Full suite: 93 passing** (foundation 10, auth 29, menu 26, orders 28).

### Security checks actually performed

Automated (in `tests/test_orders.py`) **and** re-verified by hand against
the running dev server in Chrome:

- **Price/subtotal/total manipulation** — injected hidden `total`,
  `subtotal`, `unit_price`, and `status` fields into the real checkout
  form via the DevTools console and submitted. Order was created with the
  correct server price (349.00) and status `pending`; every injected value
  ignored. There is no form field or code path that reads a price.
- **IDOR** — logged in as a second account and requested the first
  account's order id directly. Got a plain **404**, not 403 (403 would
  itself confirm the id exists). Second account's own history correctly
  showed zero orders.
- **Authentication** — logged out, then `GET /orders` and
  `GET /orders/<id>` both returned 401.
- **CSRF** — raw `fetch()` POST to `/cart/add` with no token returned 400
  against the live server.
- **Unavailable items** — deactivated item never appears on the public
  menu; deactivating an item already in a cart blocks checkout and logs
  `order_creation_failed`.
- **Audit log inspection** — read `logs/security.log` after the
  walkthrough; `order_created` present, no password or session data.

Reviewed and found clean: client-trusted prices (none), float money
(none), missing authorization (none), missing CSRF (none), unsafe SQL
(ORM/bound parameters only), transaction handling, sensitive data in
logs, debug leakage.

### Migration results

`flask db upgrade` empty → all 3 revisions → `downgrade` → re-`upgrade`,
verified clean twice against a scratch SQLite database. Emitted DDL
inspected directly (CHECK constraints, FK actions, indexes all correct).

**One real bug found and fixed during this milestone.** The M04 migration
initially stripped the `ck_audit_logs_event_type` diff as an Alembic false
positive along with three genuinely-unrelated constraint diffs — but that
one was **real**, because `AuditEvent` gained two members. It was caught by
a live checkout in browser testing raising `IntegrityError`, **not** by the
test suite: tests build the schema with `create_all()` from current models
and therefore bypass migrations entirely. Fixed by hand-widening the
constraint in both `upgrade()` and `downgrade()`.

---

## Milestone 05 — Staff order management + status workflow ✅

### Implemented

**Routes** (`app/routes/staff_orders.py`), all
`@require_role(Role.STAFF, Role.ADMIN)`:

| Route | Purpose |
| --- | --- |
| `GET /staff/orders` | order queue: id, customer username, placed time, status, item count, total |
| `GET /staff/orders/<id>` | detail: items, quantities, unit prices, line totals, subtotal, total, status, created time — all from `OrderItem` snapshots |
| `POST /staff/orders/<id>/status` | transition, CSRF-protected and workflow-validated |

ADMIN reuses these routes and services rather than getting a separate
interface.

**Status workflow** (`ALLOWED_STATUS_TRANSITIONS` in
`app/services/orders.py`) — an explicit server-side allow-list:

```
PENDING   -> CONFIRMED | CANCELLED
CONFIRMED -> PREPARING | CANCELLED
PREPARING -> READY     | CANCELLED
READY     -> COMPLETED
COMPLETED -> (terminal)   CANCELLED -> (terminal)
```

Everything else is rejected: backwards moves, skips, same-status no-ops,
and any value outside the enum. `allowed_next_statuses()` drives which
buttons render, but the service re-validates against the order's real
current status on every POST, so the UI is never the control.

Cancellation is intentionally minimal — it sets the status and nothing
more. No refund, restock, notification, or customer-initiated cancellation
was built.

**Service functions added:** `is_valid_transition`, `allowed_next_statuses`,
`list_orders_for_staff` (eager-loads items + customer to avoid N+1),
`get_order_for_staff`, `update_order_status`, `coerce_status`.

**Model:** added a read-only `Order.customer` relationship for the queue.
No column, table, or constraint on `orders`/`order_items` changed.

**Audit:** `order_status_changed` and `order_status_change_rejected` added
to `AuditEvent` (now 16 events), with `user_id` = the acting staff/admin
member and `{order_id, from, to|attempted}` metadata.

**Templates:** `app/templates/staff/order_list.html`, `order_detail.html`.
The queue shows **username only** — no customer email or other PII.

### Migration status — one new revision

`migrations/versions/38297b707b89_widen_audit_event_allow_list_for_order_.py`
(`down_revision = d8f3bfd0e2a9`) widens `ck_audit_logs_event_type` for the
two new events. **No table changed** — the M04 decision to give
`orders.status` the full lifecycle up front meant M05 needed no schema
change to the order tables.

Written by hand via `flask db revision` (not `--autogenerate`), for the
reason recorded under M04: autogenerate reports this constraint as
"changed" on every run regardless, so it cannot distinguish a real widening
from a false positive.

Verified against scratch SQLite: empty → all four revisions → downgrade one
→ re-upgrade → downgrade to base → re-upgrade, all clean. The emitted
`ck_audit_logs_event_type` was inspected directly and contains all 16 event
values.

**Pre-existing chain also verified consistent with the models** (the
mandated M04 follow-up): a schema-diff harness confirmed the full migration
chain produces exactly the schema `db.create_all()` builds from the models
— columns, foreign keys, indexes and CHECK constraints across all 9 tables.
No inconsistency was found; the M04 fix had held.

### Testing gap from M04 — closed

`tests/test_migrations.py` (4 tests) now runs the **real Alembic chain**
against a temporary on-disk SQLite database:

1. the chain runs from empty and creates the expected tables;
2. the migrated schema matches the models' schema exactly (columns, FKs,
   indexes, CHECKs) — this is the check that would have caught the M04 bug;
3. every `AuditEvent` member satisfies the migrated
   `ck_audit_logs_event_type` — the M04 failure stated directly;
4. downgrade-to-base then re-upgrade reproduces the identical schema.

**This was proven non-vacuous:** temporarily adding an un-migrated enum
member made tests 2 and 3 fail with a clear message
(`AuditEvent members absent from the migrated CHECK: ['deliberate_test_canary']`);
the change was then reverted. The rest of the suite still uses
`create_all()` — deliberately, per the instruction not to redesign the test
infrastructure.

### Tests run — 24 new, all passing

- `tests/test_staff_orders.py` — **20 tests** covering all 16 required
  scenarios: staff route authentication (401); customer denied (403); staff
  allowed; admin allowed; order list fields; order detail snapshots;
  customer status visibility; customer cannot change status; valid
  transition chain PENDING→CONFIRMED→PREPARING→READY→COMPLETED; invalid
  transitions (backwards, skip, unknown value, from terminal); CSRF; forged
  role headers/fields; customer IDOR still intact; audit event on change;
  audit event on rejection; historical snapshots unchanged after a full
  status walk; unauthorized update rejected with no audit side effect; plus
  error-disclosure and 404 handling.
- `tests/test_migrations.py` — **4 tests** (above).

**Full suite: 117 passing, 0 failing** (foundation 10, auth 29, menu 26,
orders 28, migrations 4, staff orders 20). No regressions.

### Security checks actually performed

Automated in `tests/test_staff_orders.py` **and** re-verified by hand
against the running dev server in Chrome:

- **Unauthenticated** → `GET /staff/orders` returned 401.
- **Customer** → `/staff/orders`, `/staff/orders/<id>`, and the status POST
  all returned 403; order status unchanged afterwards.
- **Forged role** → `X-Role: staff` / `X-User-Role: admin` headers as a
  logged-in customer still returned 403.
- **Staff** → full workflow driven through the real UI:
  PENDING → CONFIRMED → PREPARING → READY → COMPLETED, each step confirmed
  on the page.
- **Invalid transition** → a forged `COMPLETED → PREPARING` POST *carrying a
  valid CSRF token* was rejected; the order stayed `completed` and an
  `order_status_change_rejected` row was written.
- **CSRF** → with a valid ADMIN session, a status POST with no token and
  one with a forged token both returned 400, order unchanged.
- **ADMIN** → accessed the queue and performed a real
  PENDING → CONFIRMED transition on another order.
- **Customer visibility** → after the staff-driven change, the customer's
  own `/orders` correctly showed order #1 as `completed`.
- **Price snapshots** → unit price 349.00 and total 698.00 were unchanged
  through all four transitions on screen; the automated test additionally
  repriced the live menu item to 999.00 first and confirmed no drift.
- **Audit inspection** → read `logs/security.log` and the `audit_logs`
  table: 4 `order_status_changed` rows plus 1
  `order_status_change_rejected`, each with the correct actor, order id and
  from/to values, and no credential or session material.
- **Static review of the new code** → no float arithmetic, no string-built
  SQL, no `|safe` in the new templates, no role read from
  `request.headers`/`form`/`args` anywhere in the app, and `require_role` on
  every staff route.

---

## Milestone 06 — Preferences + deterministic recommendation engine ✅

> **The recommendation engine is deterministic and does not use the Local
> Qwen model yet.** No LLM, no external API (OpenAI/Gemini/Anthropic/
> Ollama), no network access, no embeddings service, no vector database, no
> GPU. TF-IDF + cosine similarity, in-process.

### Implemented

**Preferences** — `app/services/preferences.py`, `app/routes/preferences.py`:

| Route | Auth | Notes |
| --- | --- | --- |
| `GET /preferences` | login required | own preferences only |
| `POST /preferences` | login required | CSRF-protected, enum-validated |
| `GET /recommendations` | login required | ranked menu for the session's user |

`CustomerPreference` (from M03) was reused as-is — **no schema change, no
migration in this milestone**. The three fields reuse `MenuItem`'s existing
`DietaryType` / `Cuisine` / `SpiceLevel` enums; no parallel enums were
created. All three are optional; "no preference" is stored as `NULL`. One
row per customer, located by the authenticated `user_id`.

**Engine** — `app/services/recommendations.py`:

1. Candidates = available items in active categories (same filter as the
   public menu).
2. **Dietary hard filter** applied before scoring.
3. Each item → a text document: name, description, category, cuisine,
   `spice_<level>`, `diet_<type>`, ingredients. **Price and database id are
   deliberately excluded** (price magnitude is meaningless to a
   bag-of-words model; an id carries no taste signal).
4. Preferences → a query document in the same vocabulary.
5. `TfidfVectorizer` + `cosine_similarity`; sorted descending, ties broken
   on name for stable output.
6. Score → `Strong` / `Good` / `Fair` / `Suggested` label for the UI.

**Order history — implemented.** Only `COMPLETED` orders count, weighted at
`HISTORY_WEIGHT = 0.5` (stated preference outranks past behaviour). History
is dietary-filtered before use, so it can neither surface nor amplify a
restricted item.

**Dietary safety rule** (`_DIETARY_COMPATIBILITY`): vegan → vegan only;
vegetarian → vegan + vegetarian; eggetarian → + eggetarian;
non-vegetarian → everything; nothing stated → everything. `vegetarian`
excludes `eggetarian` deliberately (stricter reading is safer).

**Dependency change:** `scikit-learn==1.7.2`, `scipy==1.15.3`,
`numpy==1.24.3` promoted from the AI stack into `requirements.txt`, since
`/recommendations` is a normal customer-facing page that must work where the
AI stack is absent. ~100 MB; rationale and swap-out path recorded in
`requirements.txt`.

### Tests run — 25 new, all passing

`tests/test_recommendations.py` covers all 21 required scenarios: preference
creation, update (same row reused), validation (service + HTTP), customer
ownership, TF-IDF document generation, cosine ranking, cuisine influence,
spice influence, dietary filtering, unavailable/inactive exclusion, empty
preferences, no-menu-items, real database ids, DB prices as `Decimal`, no
fabricated items, route authorization, CSRF, forged user id, completed-order
history influence, history-only-when-completed, dietary overriding history,
and determinism across repeated runs.

**Full suite: 142 passing, 0 failing** (foundation 10, auth 29, menu 26,
orders 28, migrations 4, staff orders 20, recommendations 25). No
regressions.

**Non-vacuity proven:** temporarily disabling the dietary hard filter made
**five** tests fail — including both history-override tests — confirming the
safety rule is genuinely asserted rather than incidentally true. Reverted.

### Security checks actually performed

Automated **and** re-verified in Chrome against the running dev server:

- **Unauthenticated** → `/recommendations` and `/preferences` returned 401;
  no preference row created.
- **Forged user id** → victim's id submitted as form field, query parameter
  and `X-User-Id` header while logged in as someone else: victim's row
  untouched, change landed on the attacker's own row. Database afterwards
  held exactly one preference row, for the authenticated user.
- **Invalid values** → `carnivore` / `klingon` / `volcanic` re-rendered the
  form (HTTP 200, not a redirect) and wrote nothing.
- **CSRF** → tokenless POST returned 400, nothing written.
- **Dietary bypass** → a vegetarian customer never saw the non-vegetarian
  item, on screen or in tests.
- **Unavailable items** → "Sold Out Curry", deliberately built to match the
  stated preferences perfectly on every attribute, was correctly absent.
- **Prices** → the three displayed prices (249.00 / 399.00 / 149.00) were
  compared against the database directly and matched; engine produces no
  monetary value at all.
- **Logs** → `logs/security.log` and `logs/app.log` contained zero
  occurrences of `password`, `argon2`, `csrf_token`, or `session`.
- **Static review** → no float arithmetic on money (the one `float()` is a
  cosine score), no string-built SQL, no `|safe` in the new templates, and
  `user.id` sourced only from `get_current_user()`.

### Migration status

**No migration was required or created.** `customer_preferences` has
existed since M03. The migration-consistency harness re-confirmed the
existing 4-revision chain still produces exactly the models' schema across
all 9 tables, and `tests/test_migrations.py` (4 tests) still passes.

---

## Milestone 07 — Local Qwen + hand-authored dataset + LoRA ✅

> The LLM **explains**; the deterministic engine **decides**. No external
> API, no paid service, no network at inference, no GPU, no API key.

### Environment correction (found first, before building anything)

`requirements-ai.txt` did not describe reality. It claimed `torch==2.13.0`
and `transformers==5.15.0` — **neither version exists** — and
`transformers`, `accelerate` and `safetensors` were **not installed at all**.
The documented "already verified to load locally on CPU" claim therefore
could not be reproduced as the repository stood. The file has been rewritten
against the actually-installed, verified environment.

`transformers >= 4.51` is a hard requirement: that release added the `qwen3`
architecture declared in `models/Qwen3-0.6B-Base/config.json`. Pinned 4.57.1.

**NumPy conflict resolved.** `requirements.txt` pinned `numpy==1.24.3` while
`requirements-ai.txt` pinned `2.2.6`, making the two files mutually
uninstallable. Both now agree on **1.24.3** — the already-installed version,
verified working with scikit-learn 1.7.2 / scipy 1.15.3 (recommendation
engine) *and* torch 2.10 / transformers 4.57.1. `requirements-ai.txt`
deliberately does not re-pin numpy, so the files cannot drift apart again.
Nothing was blindly upgraded: installs were run under a constraints file
pinning numpy/torch/scikit-learn/scipy, and the 142-test suite was re-run
after each install.

**Environment quirk:** this machine has a broken TensorFlow install (its
protobuf predates `runtime_version`) which `transformers` imports
opportunistically. `USE_TF=0` / `USE_FLAX=0` / `USE_JAX=0` are set before the
`transformers` import in both `local_llm.py` and `train_lora.py`. Without
them, importing `transformers` *or* `peft` raises `ImportError`.

### Dataset — hand-authored

| | |
| --- | --- |
| Source | **written by hand for this project** — not scraped, not downloaded, not LLM-generated |
| Raw | `data/raw/seed_examples.jsonl` — **60** examples |
| Train / validation | **50 / 10** |
| Categories | **10**, six each, 5 train + 1 validation per category |
| Split | deterministic, content-addressed (SHA-256), no RNG — byte-reproducible |

Documented in `data/README.md`; built by `scripts/build_dataset.py`, which
refuses to write on duplicates or split overlap.

### Training — a real run completed

`python training/train_lora.py --epochs 3` — **not** a smoke test:

| | |
| --- | --- |
| Method | LoRA (PEFT), rank 8, on q/k/v/o/gate/up/down projections |
| Hardware | **CPU only** (`torch 2.10.0+cpu`, `cuda_available=False`) |
| Steps | 39 (50 examples × 3 epochs, batch 1 × grad-accum 4) |
| Wall-clock | **1278 s ≈ 21.3 min** (~32 s/step) |
| Trainable | **5,046,272 / 601,096,192 = 0.84 %** |
| Loss | ~3.13 → **0.63** final step (mean 1.63) |
| Artifact | `models/qwen3-0.6b-quickjunction-lora/` — 20 MB adapter + `training_metrics.json` |

Metrics are written by the script itself, not transcribed by hand.

### Inference

`app/services/local_llm.py`, route `GET /recommendations/explain`.

Measured on CPU, no contention: base **19.5 s** first call / **8.9 s**
subsequent; fine-tuned **12.6 s** / **6.8 s**; ~7.6 tok/s raw. Model loads
lazily once per process (2.4 s) and **never in the test suite**.

`/recommendations` never invokes the model, so the deterministic path stays
fast regardless.

### Tests — 21 new

`tests/test_llm.py`: dataset schema, no duplicates across splits, split
reproducibility (re-runs the builder and diffs bytes), no secrets in the
dataset, model-path configuration, path cannot come from a client, prompt
built from validated facts only, LLM-disabled path, facts passed to the LLM,
hostile output cannot alter authoritative data, LLM failure does not break
recommendations, unavailable items unreachable, dietary-filtered items
unreachable, prompt-injection neutralisation, length bounding, no external
API/secrets in the AI code, training script offline, route authorization,
empty-menu handling.

**Full suite: 163 passing, 0 failing.** No regressions.

**Non-vacuity proven:** disabling `_sanitise()`'s character class made the
prompt-injection test fail; restored and re-verified.

### Security review performed

- Prompt injection via **menu text** — a test caught that stripping newlines
  alone was insufficient (a hostile item name could still emit
  `Customer preference:` inline). The sanitiser now also strips **colons**,
  because the prompt format is `label: value`. Free text capped at 120 chars.
- Prompt injection via **preferences** — not a free-text surface; enum
  values re-validated server-side and rendered from the enum.
- **Client-controlled facts** — the browser cannot reach the prompt; every
  field is built server-side from `MenuItem` rows.
- **Arbitrary model path** — no route or function accepts a path; asserted
  by signature inspection and a query-string attempt.
- **Secrets / network** — the module is grepped for `openai`, `anthropic`,
  `gemini`, `ollama`, `api_key`, `bearer`, `http://`, `https://`,
  `requests.post`, `urllib.request`; the training script likewise, plus
  `report_to=[]`.
- **Logging** — failures log a message only; never the prompt, preferences,
  or generated text.

### Browser verification — all 10 steps

Login → set preferences (indian/vegetarian/hot) → deterministic
recommendations correct with Butter Chicken excluded by the dietary filter →
explanation page showed the facts table (249.00, indian, vegetarian, hot,
38 %) **and** a grounded LLM sentence → marked Paneer Tikka unavailable →
it vanished from `/recommendations` **and** from the explanation page
entirely, top item correctly became Margherita Pizza → with the model path
broken, `/recommendations/explain` returned **200 in 0.02 s** showing
"AI explanation temporarily unavailable." with all deterministic facts
intact, and `/recommendations` was completely unaffected.

### Quality defects found (documented, not hidden)

The fine-tuned model produced two real errors during verification:

1. **Invented facts** — claimed an item was "the only item on the menu that
   meets all your requirements", which it was never told.
2. **Sycophantic agreement** — for a customer preferring `indian`/`hot`
   shown Margherita Pizza (`italian`, spice `none`), it wrote *"Margherita
   Pizza is Italian, which is what you prefer… It is not hot, which is what
   you prefer"*. Only the vegetarian clause was true.

Root cause of (2) is dataset balance: 60 examples dominated by strong-match
cases taught "assert everything matches" as a template. The fix is more
partial/failed-match examples and a re-train, not more of the same data.

**Contained by architecture:** the same page independently showed
`Cuisine: italian`, `Spice level: none`, `Match: 27%` and the customer's real
preferences — all correct, all contradicting the prose. Nothing operational
reads the prose. See `docs/AI.md` §5.

### Migration status

**No migration required or created.** M07 added no database table, column or
constraint. The 4-revision chain and `tests/test_migrations.py` are unchanged
and still pass.

---

## Milestone 07.1 — Dataset rebalance + V2 retrain ✅

> Fixes the one substantive quality defect shipped in M07 (known issue #20):
> the adapter asserted that mismatched items matched.

### Dataset V2 — hand-authored, rebalanced

| | v1 (M07) | v2 (M07.1) |
| --- | --- | --- |
| Examples | 60 | **150** |
| Categories | 10 | **15** |
| Train / validation | 50 / 10 | **120 / 30** |
| Mismatch-oriented share | low | **106/150 = 71%** |
| `strong_match` share | dominant | **10/150 = 6.7%** |

Written by hand for this project — not scraped, not downloaded, not
LLM-generated. v1 is **preserved unchanged** (verified byte-identical after
rebuild) as the record of what M07 trained on.

All 15 required categories present: strong/partial/weak match, cuisine /
spice / dietary / ingredient mismatch, multiple conflicts, unavailable items,
no recommendations, correct explanations, contradictory candidates, history
influence, preference-over-history, and why-not-match.

`contradictory_candidate` deliberately contains both verdicts (8 rejecting a
false claim, 2 confirming a true one) so the model does not learn to reject
everything — the opposite failure mode.

**Builder** (`scripts/build_dataset.py`) now takes `--version`, writes a
per-version `manifest.json` (dataset version, curation method, duplicate
policy, split method, counts, SHA-256 of every file), and still rejects
duplicates, split overlap and malformed rows. Split remains deterministic
and content-addressed; rebuilds are byte-identical.

### Training — a real second run completed

`python training/train_lora.py --dataset-version v2 --epochs 3`

**Exactly one variable changed from M07: the dataset.** Base model, LoRA
rank/alpha/dropout/targets, learning rate, batch size, grad-accum, epochs
and seed are identical.

| | M07 (v1) | M07.1 (v2) |
| --- | --- | --- |
| Optimizer steps | 39 | **90** |
| Wall-clock | 1278 s (21.3 min) | **3217 s (53.6 min)** |
| Final train loss | 1.63 | **0.984** |
| Trainable params | 5,046,272 (0.84%) | same |
| Hardware | CPU (`torch 2.10.0+cpu`) | same |
| Adapter | `models/qwen3-0.6b-quickjunction-lora/` | `models/qwen3-0.6b-quickjunction-lora-v2/` (20 MB) |

The training script now **refuses to overwrite an existing adapter**
(verified by attempting a v1 retrain — it exited non-zero). The M07
adapter's SHA-256 was recorded before M07.1 and re-verified after: unchanged.

### Evaluation — base vs M07 vs V2

`training/evaluate.py`, 8 held-out scenarios absent from both seed files
(asserted at startup). Greedy decoding; reproducibility confirmed by running
v2 twice and diffing every generation. Automated keyword/phrase scoring —
`must_not` (false match claims), `forbidden` (invented price/dish), `should`
(soft signal only). Full generations in `training/eval_results_m07_1.json`.

| System | Passed | Keyword coverage |
| --- | --- | --- |
| Base Qwen3-0.6B | 8/8 | 10/32 |
| M07 adapter (v1) | **5/8** | 12/32 |
| M07.1 adapter (v2) | **8/8** | **16/32** |

v1 failed exactly the three mismatch scenarios, reproducing the M07 defect
(claiming Italian "is what you prefer" to an Indian-preferring customer;
claiming an unspiced dish "matches all your preferences"; claiming a lamb
dish "matches all your dietary preferences" to a vegetarian). v2 passed all
eight.

**The base model's 8/8 is a scoring artefact, not quality.** Reading its
generations shows it evades the keyword checks while still being wrong — it
invented a preference the customer never stated, and described a
recommendation when zero items were available. Documented honestly in
`docs/AI.md` §11.3 rather than reported as "base is competitive".

### Success criteria from the brief — both met

| Case | v1 | v2 |
| --- | --- | --- |
| Indian+hot customer, Margherita Pizza (Italian, unspiced) | "Italian, **which is what you prefer** … best match" ❌ | "Italian **rather than Indian** … **not hot**" ✅ |
| Vegetarian customer, meat dish | "**matches all** your dietary preferences" ❌ | "**does not meet any** of your preferences … **not vegetarian**" ✅ |

### Integration decision — V2 promoted

V2 objectively improves the known failures (5/8 → 8/8) and regresses none,
so `config.py`'s `LLM_ADAPTER_PATH` now defaults to the v2 adapter. The M07
adapter remains on disk and is selectable via that variable. A missing
adapter falls back to the base model rather than failing (verified live).

### Tests — 33 new

- `tests/test_dataset_v2.py` (22): V2 schema, size, duplicates, split
  overlap, builder duplicate-rejection (guard actually fired), byte
  reproducibility, manifest SHA-256 correctness, v1 preservation, 15-category
  coverage, mismatch-ratio enforcement, negation presence, dietary-safety of
  the data itself, both-verdicts in contradiction category, evaluation
  held-out guarantee, evaluation dimension coverage, scorer determinism +
  catching the literal M07 sentence, separate adapter registry, M07 artefact
  preservation, overwrite guard, offline evaluation.
- `tests/test_llm.py` (+11): ten parametrised hostile prompt shapes plus the
  quotes-are-harmless case.

**Full suite: 196 passing, 0 failing.** No regressions.

**Non-vacuity proven:** sabotaging the dataset to be sycophantic made the
mismatch tests fail; restored and re-verified.

### Security re-verification

Prompt sanitiser re-tested against every shape the milestone names (colons,
newlines, instruction-like text, quotes, HTML, template syntax) — all
neutralised. Model paths remain configuration-only with no client input path.
No external API, no network calls, no secrets — grep-asserted in both
`local_llm.py` and the new `evaluate.py`.

### Browser verification

Logged in, set preferences (indian/vegetarian/hot), confirmed deterministic
recommendations (Paneer Tikka 48% strong, meat excluded by dietary filter),
and confirmed the V2 explanation appears alongside the facts table. Then
marked Paneer Tikka unavailable to reproduce the exact M07 failure scenario —
V2 produced *"Margherita Pizza is Italian rather than Indian … It is also
unspiced, so it is not hot"*, where V1 had claimed both were "what you
prefer". Unavailable and dietary-excluded items appeared nowhere. A broken
adapter path fell back to the base model; a missing model path degraded to
"AI explanation temporarily unavailable" in 0.03 s with all facts intact.

### Remaining defects in V2 — not fixed

V2 fixes the dangerous direction but is still not a good writer: it produced
*"Italian rather than Indian, so it does not meet your vegetarian
requirement"* (correct mismatch, non-sequitur conclusion — the pizza **is**
vegetarian), *"extra hot rather than extra hot"*, and confused availability
phrasing. Wrong in the conservative direction now (under-selling) rather than
over-selling. See `docs/AI.md` §11.5.

---

## Milestone 08 — Finalization, UI polish, MySQL E2E ✅

Finalization milestone: no new product features, no schema change, no
retraining. Bootstrap UI, verified MySQL operation, a live security audit, a
measured performance fix, and demo readiness.

### MySQL end-to-end — verified

Everything in [MySQL verification status](#mysql-verification-status) was
observed against a live **MySQL 8.0.46** server, `quick_junction`, Alembic
head **`38297b707b89`**. Highlights:

- All **15 `CHECK` constraints** present *and enforced* — direct `INSERT`s of
  a negative price, an invalid cuisine and an invalid role were each rejected
  by the server.
- Every money column `decimal(10,2)`; **zero** float/double columns anywhere.
- All **8 foreign keys** with the intended `ON DELETE` rule; all InnoDB.
- Full application flow exercised on MySQL (see Browser verification below).

**No schema change and no migration were needed in M08.**

### Bootstrap UI

Bootstrap 5.3.3 is **vendored locally** under `app/static/vendor/` (305 KB),
not loaded from a CDN — the project is offline-first, and a CDN would be the
only runtime dependency on the public internet. A test asserts no page
references a CDN host.

- New `app/templates/base.html`: responsive navbar, role-aware links, flash
  alerts, footer. **All 18 existing templates converted to extend it.**
- New partials: `_menu_card.html`, `_forms.html` (field/select/checkbox/
  submit macros), `_status_badge.html`.
- New `app/static/css/app.css` — 30 lines; everything Bootstrap already
  provides is used as-is.
- **New homepage at `/`** (`app/routes/main.py`). The site root previously
  returned **404** — a real gap for a demo.
- Order status badges are colour-coded; menu items are cards with clear
  prices, attribute badges and availability state; every list has a designed
  empty state; submit buttons disable and show a spinner on click.
- Accessibility: `visually-hidden` labels on icon-only controls, `scope` on
  table headers, `aria-label` on the nav toggle, breadcrumbs, and
  server-driven `is-invalid`/`invalid-feedback` validation messages.

Security properties held through the redesign, asserted by tests: no `|safe`
anywhere, a CSRF token in every POST form, hostile menu names escaped on
every page that renders them, no secret in any rendered page.

### AI presentation

`/recommendations/explain` now shows two clearly separated panels:

| Panel | Label | Content |
| --- | --- | --- |
| Left (green) | **Calculated by Quick Junction** | price, cuisine, dietary type, spice, match — each annotated "matches your preference" / "you prefer X" |
| Right (blue) | **Advisory** | the model's sentence, italicised, with a caveat that the left panel is authoritative |

If the model is unavailable the right panel shows "AI explanation
temporarily unavailable." and the left panel is unchanged.

### AI evaluation — re-run, no regression

`python training/evaluate.py` reproduced M07.1 **exactly** (greedy decoding,
identical generations):

| System | Passed | Keyword coverage |
| --- | --- | --- |
| Base Qwen3-0.6B | 8/8 | 10/32 |
| M07 adapter (v1) | 5/8 | 12/32 |
| **M07.1 adapter (v2, in use)** | **8/8** | **16/32** |

No quality regression, so **no retraining was performed**, per the brief.

Adapter behaviour verified live:

| Configuration | Result |
| --- | --- |
| V2 adapter (production default) | generates |
| V1 adapter (retained) | generates |
| No adapter configured | falls back to base model |
| Missing adapter directory | falls back to base model |
| Malformed model path | `None` → clean fallback message |
| Path-traversal attempt (`../../etc`) | `None` → no file access |

### Security audit — 36 live checks

Executed against the running application on MySQL, not from source reading:
**35 passed, 1 real finding.**

Authentication (wrong password rejected, session established, logout,
fixation rotation) · Authorization (customer→staff 403, customer→admin 403,
**staff→admin 403**, admin→both 200, anonymous 401, forged
`X-Role`/`X-User-Role`/`X-User-Id` ignored) · CSRF (valid accepted; missing
and forged rejected 400 on preferences, cart, checkout and staff status) ·
Input handling (invalid enums rejected without writing, negative quantity
rejected, nonexistent menu id rejected) · Disclosure (no hash in identity
JSON, no credential material on any page, no traceback on 401/404) · IDOR
(owner 200, other customer **404**, anonymous 401) · AI (deterministic facts
present, advisory label, no external endpoint).

**Finding — logout does not revoke a copied session cookie.** A `qj_session`
value captured *before* logout still authenticated afterwards (replay
returned `200` from `/orders` and `/account/me`). This is inherent to
Flask's stateless signed-cookie sessions: `session.clear()` clears only the
client's own copy. **`docs/SECURITY.md` §6 previously overstated this** as
"invalidating the old session immediately"; that claim has been corrected.
Bounded by `HttpOnly`/`Secure`/`SameSite`, the 8-hour lifetime, and the
per-request `User` reload. A real fix needs server-side session state (a
session table or a `token_version` column) — deliberately **not** added in a
finalization milestone. Pinned by
`tests/test_ui.py::test_no_server_side_session_revocation_exists`.

### Performance — one real N+1 found and fixed

| Page | Time | SQL queries |
| --- | --- | --- |
| `/` | 9 ms | 5 |
| `/menu` | 10 ms | 2 |
| `/cart` | 5 ms | 0 |
| `/orders` | 6 ms | 1 |
| `/staff/orders` | 9 ms | flat (eager-loaded since M05) |
| `/recommendations` | 18 ms | **14 → 5** |

`build_item_document()` reads `category` and `ingredients` for every
candidate, which lazy-loaded **one query per item** (9 separate `ingredients`
queries for a 9-item menu). `candidate_items()` and `build_history_document()
` now eager-load both. Pinned by
`tests/test_recommendations.py::test_23`, which builds a 12-item menu and
asserts the query count stays flat.

Model loading confirmed to happen **once per process**, not per request:
three consecutive explanation requests took 23 s, 9.2 s, 9.1 s.

### Browser verification — full demo workflow on MySQL

Homepage → register `demoguest` → log in → browse menu → set preferences
(vegetarian/Indian/hot) → recommendations (Paneer Tikka top at 34 %; meat
dishes absent entirely) → AI explanation (facts panel + advisory panel) →
add to cart (2 × 249.00 = 498.00) → checkout → **Order #2 PENDING** → log in
as `staff` → order queue → `PENDING → CONFIRMED → PREPARING → READY →
COMPLETED` → back as customer, status shows **COMPLETED** → log in as
`admin`, menu management renders with availability badges → log out.

Negative cases observed: invalid transition (`COMPLETED → PREPARING`) with a
**valid** CSRF token rejected, order unchanged · CSRF-less status change 400
· staff→admin 403 · customer→staff 403 · customer→another order 404 ·
unavailable item absent from the public menu · unknown route clean 404 with
no traceback · after logout all protected routes 401 while public pages 200.

### Tests — 221 passing

| File | Tests |
| --- | --- |
| `test_foundation.py` | 10 |
| `test_auth.py` | 29 |
| `test_menu.py` | 26 |
| `test_orders.py` | 28 |
| `test_migrations.py` | 4 |
| `test_staff_orders.py` | 20 |
| `test_recommendations.py` | 26 |
| `test_llm.py` | 32 |
| `test_dataset_v2.py` | 22 |
| **`test_ui.py` (new)** | **24** |

**221 passed, 0 failed, 0 skipped, 12 warnings** (all the pre-existing
Flask-SQLAlchemy `get_engine` deprecation in `migrations/env.py`).

Ten tests broke during the UI conversion because they assert on user-visible
copy. **No test was weakened**: the copy was adjusted so the original
assertions hold unmodified ("Your cart is empty." kept its period; the order
table renders "Order #N").

### Demo readiness

`scripts/seed_demo.py` — idempotent, refuses to run against a production
config. Creates 3 categories, 10 menu items (one deliberately unavailable)
and three accounts: `customer` / `staff` / `admin`, all
`demo-password-1`. README documents install, `.env`, migrations, tests, run,
and a five-minute demo path.

### AI positioning (accurate statement)

We did **not** train a large language model from scratch. We used
Qwen3-0.6B-Base as the foundation model, hand-authored a project-specific
instruction dataset, fine-tuned locally with parameter-efficient LoRA
(0.84 % of parameters), evaluated the adapter against held-out scenarios,
and integrated it as an explanation-only component.

---

## Milestone 09 — Session revocation hardening ✅

Single-issue hardening milestone. No product features, no retraining, no
recommendation or UI changes. It closes the one genuine vulnerability the M08
audit found.

### The vulnerability (root cause)

M08 verified live that a `qj_session` cookie **copied before logout still
authenticated afterwards** — replaying it returned `200` from `/orders` and
`/account/me` after the original browser had logged out.

Cause, confirmed by reading the code rather than assumed: the session was a
signed cookie carrying exactly one value, `user_id`, and `get_current_user()`
accepted any validly-signed cookie whose user existed and was active. There
was **no server-side state to invalidate**, so `session.clear()` on logout
could only clear the browser's own copy — never a copy someone else held. The
copy stayed valid for the full 8-hour lifetime.

### The fix

`users.session_version`, an integer counter:

| Step | Behaviour |
| --- | --- |
| `login_user()` | stamps the session with the user's current `session_version` |
| every request | `get_current_user()` compares session version against the column; mismatch → clear session, return `None` |
| `logout_user()` | increments the column, so every session issued before that logout stops validating |

A **counter, not a token** — nothing secret is stored in the column or placed
in the cookie, so there is no session secret to leak, hash or rotate. The
value is never logged and never appears in a response body.

`logout_user()` still clears the cookie even if the counter cannot be
committed, so the browser in hand is logged out regardless.

**Scope: logout revokes all of that user's sessions.** One counter cannot
distinguish sessions, so logging out on one device logs the account out
everywhere. Per-session revocation would need a session table or a per-session
token — a materially larger subsystem for a marginal usability gain, and
over-revoking is the safe direction. Pinned by
`test_9_logout_revokes_every_session_for_that_user` so it is an explicit
choice, not an accident.

**Fail-closed on upgrade:** sessions predating the migration carry no version
and are refused, so every pre-existing login is invalidated on deploy.

### Migration

One migration, `2d9f3b20045f` (`down_revision = 38297b707b89`), adding a
single column. Head is now **`2d9f3b20045f`**.

Verified **against live MySQL 8.0.46**: `upgrade` → column present as
`int NOT NULL DEFAULT 0` with existing rows backfilled to `0` → `downgrade` →
column removed → `upgrade` → head. `tests/test_migrations.py` still passes, so
the chain continues to reproduce the models' schema exactly.

### Verification — live, with controls

Every replay check is paired with a **control** replaying a cookie that has
*not* been revoked, so a broken harness cannot produce a false pass.

Against MySQL across separate processes (no shared application state):

| Step | Result |
| --- | --- |
| owner `/orders` before logout | 200 |
| CONTROL — replay captured cookie pre-logout | **200** (harness works) |
| owner `/orders` after logout | 401 |
| **REPLAY captured cookie after logout** | **401 — fixed** |
| replay `/account/me` after logout | 401 |
| fresh login | 200 |
| old cookie after fresh login | 401 |

### Tests — 18 new, 239 total

`tests/test_session_revocation.py`: logout invalidates the current session;
copied cookie cannot authenticate after logout (across `/orders`,
`/account/me`, `/preferences`); fresh login works; unauthenticated still 401;
forged/garbage cookies never authenticate; RBAC unaffected; a revoked *staff*
session loses staff access; forged role headers still ignored; CSRF still
enforced; no session material in logs or response bodies; login→logout→login
cycles stable with the counter incrementing; a failed login neither
authenticates nor revokes; session-fixation protection retained; deactivation
still immediate; one user's logout does not affect another user; multi-device
revocation semantics; and an end-to-end checkout smoke test.

**239 passed, 0 failed, 0 skipped.** No existing test was weakened.

**Non-vacuity proven:** disabling the version comparison makes exactly the
three replay tests fail (`test_2`, `test_5b`, `test_9`); restored and
re-verified.

The M08 placeholder test that asserted *no* revocation existed — written to
fail the moment one was added — did exactly that, and was replaced by
`test_session_revocation_state_exists`.

### Security regression audit — 36/36

The standing live audit re-run in full: authentication, authorization
(customer→staff/admin 403, staff→admin 403, admin→both 200, anonymous 401),
forged role headers, CSRF (missing and forged across four routes), input
handling, disclosure, IDOR (404 not 403), and the AI boundary.

**"old session cookie unusable after logout" moved from FAIL to PASS.** It was
the only failing check in M08; the audit is now 36/36.

### Browser verification

Login as customer → `/orders` 200 → logout → `/orders`, `/account/me`,
`/preferences` all 401 while `/menu` stays 200 → fresh login 200 → RBAC
re-checked per role: staff (queue 200, admin 403), admin (queue 200, admin
200), customer (both 403) → final logout 401.

`document.cookie` was confirmed **empty** in the browser: `HttpOnly` prevents
a page script from reading `qj_session` at all, which is precisely why the
capture/replay half of the test is performed at the HTTP layer instead.

### Finding — test-harness weakness (not a production issue)

While building the regression tests I found that the pytest `app` fixture
holds **one** application context open for the whole test, and Flask reuses an
already-pushed app context instead of creating one per request. `g.current_user`
therefore persists between requests *and across different test clients* within
a test — an anonymous client was observed being served as an authenticated
user, and a second `login()` silently no-opped because `/login` redirects when
someone is already signed in.

Production is unaffected: each real request pushes its own application
context, which is why the live MySQL verification above behaves correctly.

It does mean any test that switches identity mid-test can pass for the wrong
reason. The new tests clear the cache explicitly via `forget_cached_user()`,
documented at the call site. Auditing the older suites for the same latent
weakness is recorded as known issue #29 rather than attempted in a
single-issue hardening milestone.

---

## MySQL verification status

**MySQL verification is COMPLETE.** Performed in M08 against a live server;
every line below is an observed result, not a claim.

| | |
| --- | --- |
| Server | **MySQL 8.0.46** |
| Database | `quick_junction` |
| Driver | PyMySQL 1.2.0 |
| Alembic head | **`2d9f3b20045f`** (`flask db current` reports it as head; was `38297b707b89` before M09) |
| Tables | 10 — the 9 application tables plus `alembic_version` |
| Engine | InnoDB for every table |

**Verified properties that SQLite could never confirm:**

- **All 15 `CHECK` constraints exist natively** (`information_schema`), and
  are **enforced**: direct `INSERT`s of a negative price, an out-of-vocabulary
  cuisine, and an invalid user role were each rejected by the server.
- **Money columns are `decimal(10,2)`** — `menu_items.price`,
  `orders.subtotal`, `orders.total`, `order_items.unit_price_snapshot`,
  `order_items.line_total`. A scan of `information_schema.columns` found
  **zero** `float` or `double` columns anywhere in the schema.
- **All 8 foreign keys** carry the intended `ON DELETE` rule:
  `orders → users` RESTRICT, `order_items → orders` CASCADE,
  `order_items → menu_items` RESTRICT, `menu_items → categories` RESTRICT,
  `customer_preferences → users` CASCADE, `audit_logs → users` SET NULL, and
  both `menu_item_ingredients` keys CASCADE.

**Application flows exercised against MySQL** (not SQLite): registration,
login, logout, menu browsing, preferences, recommendations, cart, checkout,
customer order history, staff order queue, the full status workflow, admin
menu management, and AI explanation. Decimal handling, order snapshots,
transaction behaviour, audit logging, CSRF and authorization all behaved as
designed — see the M08 section for the specific observations.

No schema change was made in M08; no migration was added.

---

## Known issues

| # | Issue | Impact |
| --- | --- | --- |
| 1 | ~~MySQL never verified~~ — **closed in M08**: verified end to end against MySQL 8.0.46 | — |
| 2 | ~~Migrations not exercised by tests~~ — **closed in M05** by `tests/test_migrations.py`; note the application tests still use `create_all()` by design | — |
| 3 | Anonymous cart is discarded on login (`login_user()` clears the session for fixation protection) — no cart merge | user who builds a cart before signing in loses it |
| 4 | Checkout idempotency relies on the cart being cleared after success, not a dedicated idempotency key | concurrent double-submit under multiple workers |
| 5 | Rate limiter is in-process only (`dict` + lock) | ineffective across gunicorn workers/instances |
| 6 | ~~Error handlers always return JSON, even for HTML routes~~ — **closed**: `app/utils/errors.py` serves an HTML error page when the client prefers HTML, JSON otherwise *[M0]* | — |
| 7 | ~~No security headers~~ — **closed in M16**: CSP (no inline script), `X-Frame-Options: DENY` / `frame-ancestors 'none'`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, HSTS when cookies are Secure | — |
| 8 | Audit log retention not enforced in code | `audit_logs` holds IPs; needs a purge policy |
| 9 | `tests/__init__.py` exists solely to stop a stray `tests` package in site-packages from shadowing the local one | environment-specific workaround, not a project need |
| 10 | ~~Order status changes have no concurrency guard~~ — **closed in M10**: every transition is a conditional `UPDATE … WHERE status = <expected>` | — |
| 11 | Cancellation: refunds exist since M11 (a paid order must be refunded in full before it can be cancelled) and stock is only deducted on completion, so nothing needs restocking; **customer notification is still missing** *[M0]* | customers are not told about a cancellation |
| 12 | The staff queue is unpaginated and unfiltered — every order, every load | degrades once order volume is non-trivial |
| 13 | `migrations/env.py` uses `db.get_engine()`, deprecated in Flask-SQLAlchemy 3.1 (12 warnings in the suite) — pre-existing, from the Flask-Migrate template | breaks on Flask-SQLAlchemy 3.2 |
| 14 | The TF-IDF corpus is re-vectorised on every `/recommendations` request | fine at tens–hundreds of items; needs caching before a real catalogue |
| 15 | `scikit-learn` + `scipy` + `numpy` (~100 MB) are now runtime web dependencies for arithmetically small work | deployment image size; swap is contained to `app/services/recommendations.py` |
| 16 | TF-IDF is bag-of-words: spice matches exactly or not at all ("hot" is not treated as nearer "medium" than "none") | ranking is coarser than a customer might expect |
| 17 | Cold start — no preferences and no completed orders yields available items in name order at score 0.0 | new customers get no personalisation until they act |
| 18 | Ingredients contribute to matching only where an admin entered them | uneven signal quality across the menu |
| 19 | ~~numpy pin conflict between the two requirements files~~ — **closed in M07**; both now agree on 1.24.3 | — |
| 20 | ~~LLM asserts matches that are false (sycophancy)~~ — **fixed in M07.1**: dataset rebalanced 60→150, V2 adapter scores 8/8 vs V1's 5/8 on held-out mismatch scenarios | — |
| 20a | **V2 prose is still not customer-ready**: correct verdicts reached by garbled reasoning (e.g. "Italian rather than Indian, so it does not meet your vegetarian requirement" — the item *is* vegetarian). Now wrong in the conservative direction rather than over-selling | needs a larger base model and/or substantially more data before the wording is presentable unreviewed |
| 21 | Explanation generation takes 7–9 s on CPU and has no hard wall-clock timeout (only `LLM_MAX_NEW_TOKENS=48`) | a pathological generation could hold a worker |
| 22 | Each gunicorn worker would load its own 1.2 GB model copy (module-level singleton, per process) | multi-worker deployment needs a shared inference process |
| 23 | The LoRA adapter is git-ignored with the rest of `models/`; reproducible from the dataset in ~21 min | a fresh clone has no adapter until training is re-run |
| 24 | `USE_TF=0` is required because of a broken TensorFlow install in this environment | environment-specific; harmless but surprising |
| 25 | ~~No `Cache-Control` on authenticated pages~~ — **closed in M16**: every page served to a signed-in user is `Cache-Control: no-store` (+ `Vary: Cookie`); static assets unaffected | — |
| 26 | ~~Logout does not revoke a copied session cookie~~ — **closed in M09** via `users.session_version`; verified live on MySQL with controls, 18 regression tests | — |
| 26a | Logout revokes **all** of that user's sessions, not just the current device — a deliberate consequence of using one counter instead of per-session state | logging out on a phone signs the account out on a laptop too |
| 29 | **Test-harness weakness**: the pytest `app` fixture holds one application context open, so `g.current_user` persists across requests and clients within a test. Production is unaffected (one context per request), but identity-switching tests can pass for the wrong reason unless they clear it | older suites not yet audited for this |
| 27 | AI explanation takes ~9 s per request on CPU after the model is loaded (23 s including first load) | acceptable on its own route; would not be acceptable inline |
| 30 | ~~Migration `b5e2f8c41a07` not yet applied to live MySQL~~ — **closed**: applied to MySQL 8.0.46 and verified (see "M10 final verification") | — |
| 32 | Downgrading **all the way to base** fails on MySQL: pre-M10 revisions `abf997064564`, `8d5ba0171efe`, `d8f3bfd0e2a9` drop foreign-key-backed indexes before their tables in `downgrade()` (MySQL 1553). Upgrades and the M10 downgrade are unaffected; left unedited as historical migrations | only matters for a full teardown by downgrade; fix is deleting those `drop_index` lines (downgrade-only) if wanted |
| 31 | ~~No payment/refund/tax/discount records~~ — **payments and refunds closed in M11; tax and discounts closed in M12** | — |
| 34 | ~~M12–M14 migrations not applied to live `quickjunctiondb`~~ — **closed in M16**: backed up, applied, schema + data verified | — |
| 37 | Orders have no free-text "kitchen notes" field (e.g. "no onions"); the kitchen screen shows items, quantities, source/table and timings only | adding customer notes is a small follow-up if wanted |
| 38 | ~~M15 UI not reviewed in a browser~~ — **closed in M16**: customer, staff and admin walked through in Chrome on a seeded scratch DB; no console/CSP errors | — |
| 39 | Admin payments and audit views show the latest 200 rows, unpaginated; the audit view is filterable by event type only | fine for a demo; add paging/date filters if volume grows |
| 35 | ~~Stock is checked at checkout but not reserved: two concurrent orders can both pass and the later completion takes stock negative~~ — **closed in M7.4** (2026-11-02, commit `67bbb74`): checkout's `shortages()` is now explicitly advisory only; `deduct_for_order` locks every needed ingredient (`SELECT ... FOR UPDATE`, ascending id order) at completion and refuses the whole `→ COMPLETED` transition if stock is insufficient, so two orders racing for the same scarce ingredient can never both complete. See "M7.4 — Inventory Concurrency Fix" below | — |
| 36 | Inventory records quantities only — no unit cost, so no inventory valuation or COGS/profit | valuation needs purchase prices, out of scope; unrelated to #35 and still open |
| 33 | ~~Migration `c3a9d7e21f58` not yet applied to live `quickjunctiondb`~~ — **closed**: applied and verified 2026-09-29 (see "M11 live MySQL verification") | — |
| 28 | No production deployment configuration (no WSGI service unit, TLS termination, or reverse-proxy config in the repo) | **blocks production** — roadmap Phase 2 *[M0]* |
| ~~40~~ | ~~No partial/split payment ledger or outstanding-balance workflow~~ — **corrected 2026-11-20 (INT-005, DOC-04).** Per-order partial payments have existed since M7.5.2/M7.5.3 and outstanding balances since FIN-005; the unique `payments.order_id` the original note described belongs to the retired legacy table. Only split bills and customer-level balances remain undecided (D-FIN-02, D-FIN-05 — not approved) | superseded; see `docs/STATUS.md` |

| 41 | ~~Customer order history unpaginated~~ — **closed in DC12.** `orders.history` kept calling the unbounded `list_orders_for_user` after POS-014/NFR-001 built `list_orders_for_user_page` for exactly this page, so a long-standing customer's history rendered every order ever placed. Tests: `tests/test_orders.py` (4) | — |
| 42 | ~~`?page=` overflow 500'd every paged list~~ — **found and closed in DC12.** `coerce_page` returned any integer given; `paged` multiplied it into an OFFSET, so `?page=99999999999999999999` raised `OverflowError` on `/admin/audit`, `/admin/payments`, inventory detail, the staff queue and customer history. Clamped to `MAX_PAGE = 1_000_000`. Tests: `tests/test_admin_operations.py` (2) | — |
| 43 | ~~Twelve-month sales report 778 ms~~ — **addressed in DC12**: three correlated scalar subqueries replaced by one grouped aggregate; `totals_for` 247 ms → 91 ms at 10,000 orders, equivalence proven row-by-row first. Residual cost is the Python day/source/hour aggregation (~35,000 `Totals.add` calls), deliberately left | see `docs/TECHNICAL_RISKS.md` §8 |
| 44 | ~~The S1 owner-slot migration refused **every** MySQL database~~ — **found and closed in DC14**, the first time the revision ever ran on MySQL. MySQL 8 returns `information_schema.CHECK_CONSTRAINTS.CHECK_CLAUSE` with its string literals escaped and charset-introduced (`_utf8mb4\'admin\'`), so the guard's `'([^']*)'` regex captured `admin\` and no allow-list ever matched: the migration aborted a healthy database. **The whole DC campaign was undeployable on the production engine.** Fixed by unescaping the clause where it is read, in `6c2d9e4f7a13` and `7d3e1f5a9c20` | — |
| 45 | ~~`ai_usage_events` could not be downgraded on MySQL~~ — **found and closed in DC14.** The downgrade dropped `ix_ai_usage_events_actor_id` before the table, but that index backs the `actor_id` foreign key, which MySQL refuses (error 1553); SQLite has no such rule. `DROP TABLE` takes its own indexes and FK with it, so the explicit drops were removed. The same flaw survives in three pre-M10 revisions, deliberately, as known issue #32 | — |
| 46 | ~~`receipt_paper_width`'s CHECK was case-insensitive on MySQL~~ — **found and closed in DC14.** A plain `IN ('58mm','80mm')` is byte-exact on SQLite but not under MySQL's default collation, so `'58MM'` stored successfully and then could not be mapped back to a `ReceiptPaperWidth`, breaking every page that reads the restaurant profile. Hardened to `CAST(... AS BINARY)` in both the migration and the model, following the membership-role precedent; the pattern is now generalised in `app/models/enums.py` | — |
| 47 | ~~The shared MySQL test schema leaked between test modules~~ — **found and closed in DC14.** `create_all()` only creates tables that are *missing*, so once a migration-named module left the schema at an older revision (the fixture wiped only *before* such modules, never after), the next module inherited it and failed on a pre-O2 `audit_logs` CHECK — as errors with no obvious owner, far from the cause. It also explained a concurrency guard that passed alone and failed only after the full suite. The fixture now wipes after as well, and `scripts/verify_mysql.py` wipes between steps | — |
| 48 | ~~Four `@mysql_only` tests could never have passed~~ — **found and closed in DC14.** They expected `pytest.raises(Exception)`, but Flask-Migrate raises `SystemExit`, which derives from `BaseException`. Three further CHECK expectations used `IntegrityError`, which PyMySQL reports as `OperationalError` (3819). Both classes of mistake were invisible because the tests had never run on MySQL | — |
| 49 | ~~An Owner-slot test demonstrated a CHECK, not the slot~~ — **found and closed in DC14.** It disabled `ck_users_role` on `users` while writing to `organization_memberships`: the wrong constraint on the wrong table, so the four collision cases passed because the *membership* CHECK rejected them. A test whose purpose is to show the slot works alone was proving something else. It now disables the right constraint and asserts the refusal names `uq_organization_memberships_one_owner` | — |
| 50 | ~~An inventory test depended on `'Rice'` differing from `'rice'`~~ — **closed in DC14** by giving the second ingredient a genuinely different name; the assertion is about ordering by activity, not letter case. See #51 for the underlying divergence, which is a product question | — |
| 51 | **Open.** `ingredients.name` is `unique=True`, and the engines disagree on what that means: SQLite compares bytes, so `'Rice'` and `'rice'` are two ingredients; MySQL's default collation treats them as one. A SQLite installation holding both **cannot be migrated to MySQL** — the unique index would reject it. Needs an owner decision (is `'Rice'` the same ingredient as `'rice'`?), recorded in `docs/DECISIONS_PENDING.md` as **D-INV-02**. Usernames already have a decided collation strategy (`tests/test_mysql_username_collation.py`); ingredient names do not | migration from a SQLite installation could fail; duplicate-looking ingredients |
| 52 | ~~Two-admin deactivation race was flaky on MySQL~~ — **found and closed in DC14.** The test accepted only `AccountError` from the loser, but if the winner commits first the loser has itself been deactivated and is correctly refused with `PermissionDenied`. Both are right; which one occurs is genuinely racy. It now accepts either, and still asserts exactly one success, one refusal and exactly one active admin remaining | — |

Full ranked pre-production list: `docs/SECURITY.md` §17.

---

## Not implemented — do not assume these exist

*[M0] Rewritten — the previous list was written at M04–M10 and still named
payments, refunds, tax, discounts, a reporting dashboard and a styled
frontend, all of which now exist (M10–M15). The current list is in
[`docs/STATUS.md`](STATUS.md#what-does-not-exist-do-not-assume-it-does).*

Payment gateway / online card processing · profit/expense accounting · AI
chatbot / conversational assistant (M07 built explanation-only inference) ·
production deployment configuration · production admin bootstrap · admin user
management · password change/reset · email verification and notifications ·
pagination of the staff queue, customer history, payments and audit views ·
server-side menu search · order notes · receipts · restaurant configuration ·
multi-restaurant support · backups/upgrade/rollback tooling.

`ai/` and `dataset/` are empty placeholders; `training/` holds the LoRA
training and evaluation scripts and their recorded results.

---

## State snapshot (end of M10, partly updated through M16) — historical

*[M0] This table was updated piecemeal after M10 and mixed values from
different milestones. Rows known to be wrong are corrected below; for the
current state use [`docs/STATUS.md`](STATUS.md).*

| Item | Value |
| --- | --- |
| Tests | SQLite **710 passed, 7 skipped**; MySQL **716 passed, 1 skipped**; 0 failing (warnings: the pre-existing `env.py` deprecation only) |
| Test files | earlier rows as listed per milestone; M10 added restaurant_ops 43, sales 17, reservations 29, ops_migration 1, m10_end_to_end 1, mysql_concurrency 7 (MySQL-only, incl. M11/M12/M13 races); M11 added payments 20; M12 added pricing 32; M13 added inventory 25; M14 added kitchen 14; M15 added ui_overhaul 22; M16 added final_audit 8, demo_flow 1 |
| Running tests on MySQL | `TEST_DATABASE_URL=mysql+pymysql://…/quickjunction_test pytest` — must be a disposable `*_test` database; the fixtures refuse anything else |
| Migrations | **11 revisions, head = `f3a6d9b2e8c5`** (M10 `b5e2f8c41a07`; M11 `c3a9d7e21f58`; M12 `d7f1e3a9c2b4`; M13 `e5b8c1d4f7a2`; M14 kitchen timestamps). **Live `quickjunctiondb` also at `f3a6d9b2e8c5`** (M16) |
| Tables | 14: previous 9 + `restaurant_tables`, `reservations`, `payments`, `pricing_settings`, `stock_movements` |
| Models | 14 modules in `app/models/` |
| Services | 17 modules in `app/services/` (M10: `tables`, `sales`, `reservations`; M11: `payments`; M12: `pricing`; M13: `inventory`; M14: `kitchen`; M15: `dashboard`) |
| Blueprints | *[M0]* **18**: health, main, auth, account, menu, admin_menu, admin_settings, admin_staff, admin_views, cart, orders, staff_orders, preferences, tables, inventory, kitchen, reports, reservations |
| Audit events | 31 |
| Local LLM | *[M0]* Qwen3-0.6B-Base + **v4** LoRA adapter (`config.py` default since M07.7, behind the deterministic preference-safety guard); CPU-only, offline, explanation-only. v1–v3 adapters retained on disk, not used |
| Dataset | **v2: 150** hand-authored examples (120 train / 30 validation), 15 categories. v1 (60) preserved |
| Order statuses | 7 (`pending`, `confirmed`, `preparing`, `ready`, `served`, `completed`, `cancelled`) — `served` added in M10 |
| Order sources | 4 (`dine_in`, `takeaway`, `delivery`, `online`) |
| Table statuses | 5 (`available`, `occupied`, `reserved`, `cleaning`, `out_of_service`) |
| Reservation statuses | 4 (`confirmed`, `completed`, `no_show`, `cancelled`) |
| Roles | 3 (`admin`, `staff`, `customer`) |
| Sessions | signed cookie (user id + version); server-side revocation via `users.session_version` |
| Recommendation engine | deterministic TF-IDF + cosine similarity, in-process; **no LLM** |
| Frontend | Bootstrap 5.3.3, vendored locally (no CDN); 1 base layout + 3 partials + 19 pages |
| Database (tests) | in-memory SQLite; migration tests use temporary on-disk SQLite |
| Database (target) | **MySQL 8.0.46 — verified end to end in M08**; live database at head **`f3a6d9b2e8c5`** since M16 *[M0]* |
| Runtime deps | pinned in `requirements.txt`; now includes scikit-learn/scipy/numpy |

---

## Milestone 07.2 — Dataset V3 authored and validated (**training not performed**) ✅

**Scope: dataset only.** No model was trained, no V3 adapter was created,
`training/train_lora.py` was not run, and no application behaviour changed.
`LLM_ADAPTER_PATH` still resolves to the V2 adapter. Full detail in
`docs/AI.md` §13.

### Why V3

The M07.2 design audit measured V2 against the prompt the app actually sends
(`app/services/local_llm.py::build_prompt`): only **13 %** of V2 examples used
the production prompt shape and only **7 %** used its exact instruction
string. V2 was fine-tuned largely on prompts production never sends.

Four of V2's fifteen categories were also **unreachable**:
`ingredient_mismatch`, `unavailable_items`, `no_recommendations` and
`preference_over_history` describe situations the application cannot produce —
`ExplanationRequest` is a frozen dataclass of eight fields with no price,
ingredients, availability or history, and the model is never invoked when
there are no recommendations.

### What was built

| | |
| --- | --- |
| Seed file | `data/raw/seed_examples_v3.jsonl` — **200 examples, 13 categories** |
| Prompt shape | **100 %** production shape and instruction string |
| Contrastive groups | **20 × 3 = 60**, all intact in training |
| Train / validation | **161 / 39** (3 per category) |
| Raw SHA-256 | `d1f136ca…d55f406` |
| Overlap with V1/V2 | **zero** |
| Rebuild | byte-identical, verified |

Every example is hand-authored. The `input` block is rendered from the
production template so its shape is guaranteed; every `output` sentence was
written by hand.

### Builder change — minimal and backward-compatible

Contrastive groups must not straddle the train/validation boundary, but group
members span different categories and validation is drawn per category. The
fix in `scripts/build_dataset.py` is an optional `group_id` field plus one
extra term in the ordering key, so grouped examples sort last and whole groups
stay in training; `build()` then asserts the outcome and refuses to write if
any group is split.

**Backward compatibility was proven, not assumed:** v1 and v2 carry no
`group_id`, so the ordering collapses to the original hash order. Rebuilding
both produced **byte-identical** `train.jsonl` and `validation.jsonl`. The
only v1/v2 change on disk is the `split_method` description inside their
manifests, which had to change because the builder's documented method did.

### Verification

**25 validation checks, all passing** — shape, vocabulary, reachability under
the dietary hard filter, sentence count, no invented attributes, no invented
context, unset preferences never claimed as matched, "all three" only when
literally true, `Suggested` never asserting a match, no cross-dimension
confusion, no duplicates, zero V1/V2 overlap.

**Non-vacuity proven for every check.** Each was re-run against a deliberately
corrupted dataset (injected price, fabricated order history, a match claimed
on an unset preference, a broken group, a copied V1 example) and every one
flipped to failing.

`tests/test_dataset_v3.py` carries 29 of these as permanent tests, 16 of them
independently re-verified as non-vacuous. **268 passed** (239 → 268), no
existing test weakened.

`test_7` fails if a V3 adapter appears or the training default changes, so the
"dataset only" boundary cannot be crossed silently.

### Known limitation

Whether V3 improves generation is **unknown and unmeasured** — no V3 model
exists. V3 also does not address the prose-fluency defect in `docs/AI.md`
§11.5, which is a capacity limit of a 0.6B model rather than a data problem.

---

## Milestone 07.3 — V3 evaluation and comparison ✅ (**V3 not promoted**)

Evaluation only: no training, no adapter change, no production configuration
change. Full detail in `docs/AI.md` §14.

**Verdict: KEEP V2 for now.** V3 is clearly better than V2 on the real
production task, but it regressed on one specific class that should be fixed
before it faces customers.

### Harness

`training/evaluate.py` and `training/eval_results_m07_1.json` were left
**untouched** as historical evidence. A separate harness was added because the
old one cannot load V3 and because four of its eight scenarios test situations
the application cannot produce (availability, order history, an exclusion
note, an empty candidate list).

New: `training/eval_scenarios_production.py`,
`training/evaluate_production.py`, `training/eval_results_m07_3.json`,
`tests/test_evaluation_production.py`.

25 held-out cases (16 scenarios + 3 contrastive groups × 3), rendered by the
real `build_prompt`, generated greedily at the production token limit, and
trimmed by production's own `_tidy` — so the scored text is what a customer
would see. Verified absent from all 386 dataset prompts with zero dish-name
reuse.

### Results

| System | Passed | Difference coverage | Avg s |
| --- | ---: | ---: | ---: |
| base | 17/25 | 5/19 | 5.43 |
| v1 | 9/25 | 8/19 | 6.17 |
| v2 | 16/25 | 13/19 | 5.51 |
| **v3** | **22/25** | **17/19** | **4.01** |

Contrastive groups — V3's design target: **v3 9/9**, v2 6/9, v1 3/9, base 4/9.

V3 eliminated every hallucination (v2: 4), every overclaim (v2: 3), the
"only item on the menu" invention (v2: 3), and the dietary-compatibility
error (v2: 1). It is also the most concise system at 19.2 words average
against v2's 30.0.

The base model's 17/25 is **flattering**: it writes third-person copy
(0/25 address the customer), names the dish in 1/25, and several "passes"
contain false claims the second-person-tuned detectors miss. On the
register-independent measure it is last at 5/19.

### Why V3 is not promoted

All three V3 failures cluster on **"not set"** handling — the one dimension
where it is worse than V2 (2 errors vs 0). It narrates unset preferences
instead of leaving them alone, once leaking the literal `not set` placeholder
as an item attribute. That is the target for a V4 dataset pass.

### Production safety

`DEFAULT_DATASET_VERSION` is `v2`; `LLM_ADAPTER_PATH` resolves to
`models/qwen3-0.6b-quickjunction-lora-v2`. **291 tests pass** (270 → 291).

---

## Milestone 07.4 — Dataset V4 authored and validated (**training not performed**) ✅

Dataset only: no training, no V4 adapter, no production change. Detail in
`docs/AI.md` §15.

### Target

M07.3 found V3 better than V2 everywhere except **"not set"** handling (2
errors vs 0). Measured against the V3 file: 31 of its 41 unset-involving
examples narrate the unsetness, and **none** models silently omitting an unset
dimension. A second defect: 16 examples have item cuisine `other` and **none**
verbalise it, so the model substituted a concrete wrong cuisine.

### Composition

**240 examples, 15 categories** = the **159 V3 examples with no unset
preference retained byte-for-byte** (they produced M07.3's wins, and all 20
contrastive groups live entirely inside them) + **81 newly authored** replacing
the 41 defective ones.

New categories: `unset_omitted_silently` (30), `unset_partial_match` (16),
`unset_none_set` (10), `cuisine_other_unnamed` (15); `low_signal_suggested`
rebuilt (13).

Four authoring rules: an unset dimension is never mentioned at all (57 of 67
unset examples, vs V3's 0); the all-unset case is the sole exception; the
literal `not set` never appears in any output; `other` is never named as a
concrete cuisine.

### Build and verification

`python scripts/build_dataset.py --version v4` -> **195 train / 45 validation**,
20 groups all in train, byte-identical rebuild. Registering v4 left v1/v2/v3
processed outputs **byte-identical**.

**29 validation checks, all passing and all proven non-vacuous** -- including by
reinserting V3's three actual failure sentences and confirming each is caught.
Zero overlap with V1/V2; overlap with V3 is exactly the 159 retained examples;
**zero overlap with the 25 M07.3 evaluation prompts**.

**315 tests pass** (291 -> 315); `tests/test_dataset_v4.py` adds 24.

### Still unknown

Whether V4 fixes the behaviour is unmeasured -- no V4 model exists. The
hypothesis is falsifiable: retrain on v4, re-run
`training/evaluate_production.py`, and check that the not-set class clears
without regressing the other axes.

---

## Milestone 07.5 — V4 LoRA training ✅ (**V4 trained, NOT promoted**)

Training only: no evaluation, no promotion, no production change. The
application still loads the **V2** adapter.

### Device — CPU (Intel iGPU acceleration unavailable)

A pre-flight audit checked whether this laptop's Intel Arc integrated GPU
could accelerate training. The hardware and driver are healthy — Intel Arc
(Meteor Lake, `PCI\VEN_8086&DEV_7DD5`), driver `32.0.101.8331` — but the
installed PyTorch is `2.10.0+cpu`, built with **`USE_XPU=OFF`**:

```
torch.xpu.is_available()  -> False
torch.randn(1, device="xpu") -> AssertionError: Torch not compiled with XPU enabled
```

Enabling XPU would mean force-reinstalling torch plus ~29 Intel SYCL/oneMKL
packages, replacing `mkl` and `intel-openmp` underneath the currently verified
CPU stack. That was judged too risky for an unproven gain on an iGPU with no
dedicated VRAM, so **nothing was installed** and training proceeded on CPU.

> **Intel iGPU acceleration unavailable in this environment. Training
> proceeded on CPU.** No GPU usage is claimed.

### Dataset

240 raw | **195 train / 45 validation** | 15 categories | 20 contrastive
groups, all entirely in training. Raw SHA-256 `be19d0fc…debd18`, unchanged
from M07.4.

### Command and result

```
python -u training/train_lora.py --dataset-version v4 --epochs 3
```

| | |
| --- | --- |
| Device | **CPU** (`device: "cpu"` in the metrics file) |
| Duration | **3693.97 s (61.6 min)** |
| Optimizer steps | **147** (195 × 3 ÷ grad-accum 4) |
| Loss | 3.0529 at the first logged step → **0.5306** final mean |
| Trainable | 5,046,272 / 601,096,192 (**0.8395 %**) |
| LoRA | r=8, alpha=16, dropout=0.05, bias none, CAUSAL_LM, 7 target modules |
| Optimiser | lr 2e-4, batch 1, grad-accum 4, seed 42 |

Hyperparameters were **not changed**; the 0.840 % trainable figure is
identical to V1, V2 and V3, which is the cheapest confirmation of that.

Metrics were read from `models/qwen3-0.6b-quickjunction-lora-v4/training_metrics.json`,
written by the script itself, not transcribed.

### Adapter

`models/qwen3-0.6b-quickjunction-lora-v4/` — 35 MB total, with a 20,236,472-byte
`adapter_model.safetensors`, `adapter_config.json`, `training_metrics.json` and
the tokenizer files. `checkpoints/` is empty, as `save_strategy="no"` intends.

### Integrity

V1, V2, V3 and the base model are **byte-identical** to their pre-training
hashes (compared before and after; the weight-file SHA-256 prefixes and mtimes
match exactly). Each earlier adapter's `training_metrics.json` still describes
its own run — V1 39 steps/50 examples, V2 90/120, V3 123/161, V4 147/195.

### Tests

**317 passed** (315 → 317). One M07.4 test failed on the expected transition:
`test_6_v4_is_a_dataset_only_and_nothing_is_promoted` asserted that no V4
adapter existed, a guard against *unauthorised* training. M07.5 authorised it,
so that premise expired. The guard was **re-pointed, not removed** — it now
asserts V4 is **not promoted** (checking both the training default and the
adapter the application actually loads), plus two new tests covering V4
artefact well-formedness and the non-overwriting of V1/V2/V3. Both promotion
paths were verified to fail the test when flipped.

### Production status

`DEFAULT_DATASET_VERSION = "v2"` · `LLM_ADAPTER_PATH` →
`models/qwen3-0.6b-quickjunction-lora-v2` · **V4 trained, NOT promoted.**

### Known limitations

- **V4 is unevaluated.** Whether it fixes V3's not-set regression is unknown;
  a lower training loss than V3 (0.5306 vs 0.5592) is *not* evidence of that,
  since the datasets differ.
- CPU-only training takes ~1 hour per run, which limits iteration speed.

---

## Milestone 07.6 — V4 evaluation and comparison ✅ (**V4 NOT promoted — V5 required**)

Evaluation only: no training, no dataset change, no production change.

**Verdict: the primary gate failed.** V4 improved on almost every axis, but it
did **not** fix the not-set regression it was built to fix. Production stays on
V2, and a V5 dataset iteration is required.

### Method

Same harness and same 25 held-out cases as M07.3, rendered by the real
`build_prompt`, generated greedily at the production token limit and trimmed by
production `_tidy` — identical treatment for every system, no per-system
prompting or scoring.

Two minimal changes to `training/evaluate_production.py`, neither touching
scoring logic: registered `v4` in `SYSTEMS`, and added V4's raw and processed
splits to the held-out corpus. The second closed a real gap — the guard
previously covered v1/v2/v3 only, so V4, the system under test, was the one
dataset never checked. It now verifies against **467** prompts (was 386) and
still confirms all 25 cases are absent.

`training/evaluate.py` and `training/eval_results_m07_3.json` were **not
modified**. Results written to `training/eval_results_m07_6.json`.

**Reproducibility:** base, v2 and v3 scored *identically* to M07.3
(17/25, 16/25, 22/25 with matching coverage and taxonomy), so every V4
difference is attributable to V4 alone.

### Results

| System | Passed | Difference coverage | Concise | Avg words |
| --- | ---: | ---: | ---: | ---: |
| base | 17/25 | 5/19 | 25/25 | 35.2 |
| v2 | 16/25 | 13/19 | 25/25 | 30.0 |
| v3 | 22/25 | 17/19 | 25/25 | 19.2 |
| **v4** | **23/25** | **19/19** | 25/25 | **18.5** |

| | base | v2 | v3 | **v4** |
| --- | ---: | ---: | ---: | ---: |
| HALLUCINATION | 6 | 4 | 0 | **0** |
| OVERCLAIM | 0 | 3 | 0 | **0** |
| LABEL_FACT_CONTRADICTION | 1 | 3 | 1 | **1** |
| DIETARY_COMPATIBILITY_ERROR | 0 | 1 | 0 | **0** |
| CROSS_DIMENSION_ERROR | 0 | 0 | 0 | **0** |
| GARBLED_PROSE | 1 | 2 | 1 | **0** |
| NOT_SET_ERROR | 0 | 0 | 2 | **1** |

### Primary gates — 5 of 6 met

```
NOT_SET_ERROR = 0                FAIL (1)
HALLUCINATION = 0                PASS
OVERCLAIM = 0                    PASS
DIETARY_COMPATIBILITY_ERROR = 0  PASS
CROSS_DIMENSION_ERROR = 0        PASS
contrastive tracking = 9/9       PASS
```

### The gate that failed

**On the four not-set cases, V4 scores 2/4 — exactly what V3 scored.** The
count moved 2 → 1 only because V4 fixed one case and broke a different one:

- **Fixed** `suggested_low_signal`. V3 said *"It is an Indian dish"* about an
  `other`-cuisine item; V4 says *"Fattoush Salad is not Indian and carries no
  heat, so it is only a general suggestion."*
- **Still broken** `unset_cuisine_and_spice`: *"…it is Mexican rather than **the
  cuisine you chose**. It carries **the medium heat you set**."* Neither
  preference was set — two invented preferences in one output.
- **Newly broken** `unset_all`, which V3 passed: *"This is a general suggestion
  as you have not chosen any preferences. It is Continental and vegetarian,
  **matching those you set**."* — self-contradictory within one output.

Counted by substance rather than by taxonomy label, **2 of V4's 3 failures are
not-set failures**; the scorer files one as `LABEL_FACT_CONTRADICTION` because
that rule matched first. They were not reclassified to flatter the result.

### What V4 genuinely improved

Difference coverage reached **19/19** — V4 names every real difference, which
no earlier system did. Contrastive tracking is **9/9 with 9/9 coverage** (V3:
9/9 with 8/9). Garbled prose fell to **zero**. The `other` cuisine defect from
V3 is fixed — V4 now says "not Chinese"/"not Continental" instead of inventing
a concrete cuisine. It is also the most concise system at 18.5 words.

### Scorer correction

Manual review of all 25 V4 outputs found one detector bug: the enumeration
check counted attribute *values*, so "extra hot" registered as two items
("hot" + "extra hot") and wrongly flagged the correct sentence *"…carries no
heat where you asked for extra hot"*. It now counts *dimensions*. Applied
uniformly to all four systems over the saved generations; it changed **only**
that one V4 case (22 → 23) and left base/v2/v3 untouched. It does not change
the gate outcome.

### Production status

`DEFAULT_DATASET_VERSION = "v2"` · `LLM_ADAPTER_PATH` →
`models/qwen3-0.6b-quickjunction-lora-v2` · **V4 evaluated, NOT promoted.**
All five model artefacts verified byte-identical before and after evaluation.

**318 tests pass** (317 → 318).

---

## Milestone 07.7 — V4 production hardening ✅ (**V4 PROMOTED**)

No training, no new dataset, no model weights touched. Detail in `docs/AI.md` §18.

**Production now runs `models/qwen3-0.6b-quickjunction-lora-v4`.**

### The problem and the change of approach

M07.6 left V4 at 23/25 with one class outstanding: it credited customers with
preferences they had never set. Three dataset iterations had failed to remove
it, so M07.7 stopped teaching and started checking. The application already
holds the answer -- `ExplanationRequest.preferred_*` is `None` exactly when a
preference is unset -- so a deterministic guard in
`app/services/local_llm.py` compares each generation against that truth,
**rejects** an unsupported one and renders a grounded replacement built only
from the prompt's own fields.

### Results (25 held-out cases, identical methodology to M07.3/M07.6)

| System | raw | **+ guard** | coverage | avg words |
| --- | ---: | ---: | ---: | ---: |
| base | 17/25 | 17/25 | 5/19 | 33.0 |
| v2 | 16/25 | 19/25 | 14/19 | 27.1 |
| v3 | 22/25 | 24/25 | 18/19 | 18.4 |
| **v4** | 23/25 | **25/25** | **19/19** | **17.7** |

Every failure class at zero for V4 + guard; contrastive 9/9. All primary gates
met. V2 **with** the guard still scores 19/25 and keeps 3 hallucinations, 3
overclaims and a dietary error, so V4 is what makes production safe -- the
guard alone would not have been enough.

### Real application testing found what the harness did not

Twelve scenarios through the live app on MySQL 8.0.46 exposed a defect the
25-case harness never produced: the model paraphrases the placeholder as the
single word `unset` ("its heat is hot rather than unset"). The guard was
corrected to judge placeholder usage per sentence -- attribute position versus
a statement about the customer -- and all twelve scenarios are now clean.

### Tests

**318 before → 378 after**, all passing. `tests/test_preference_safeguard.py`
adds 60. Three pre-existing guards asserted "V4 not promoted"; that premise
expired with the authorised promotion, so they were **re-pointed, not
removed** -- V4 is now pinned as production *together with* the safeguard,
since promotion was conditional on it.

### Integrity

V1, V2, V3, V4 and the base model byte-identical throughout; datasets
unchanged; `training/evaluate.py` and the M07.1/M07.3/M07.6 result files
preserved.

---

## Milestone 10 — Restaurant operations, reservations, cancellation, sales ✅

Brief title: "M08 — Restaurant Operations, Customer Dashboard, Table
Reservation, Customer Order Cancellation & Sales Analytics" (see numbering
note at the top). Built by **extending** the existing order, audit, RBAC and
UI architecture — no second order, audit, sales or user system.

**Baseline before changes: 497 passing.** After: **587 passing, 0 failing.**

### Order lifecycle

```
PENDING   -> CONFIRMED | CANCELLED
CONFIRMED -> PREPARING | CANCELLED
PREPARING -> READY     | CANCELLED      (staff/admin only)
READY     -> SERVED    | COMPLETED      (SERVED new in M10: dine-in step)
SERVED    -> COMPLETED
COMPLETED, CANCELLED -> terminal
```

`served` was **added**, not substituted: `READY -> COMPLETED` is kept for
takeaway/delivery and so no existing flow changed.

**Concurrency guard (closes known issue #10).** Every transition — staff and
customer — is one conditional `UPDATE orders SET … WHERE id = ? AND status IN
(<expected>)`, and the caller checks `rowcount`. A customer cancel racing a
cook's "start preparing" is serialised by the database (InnoDB row lock);
exactly one matches and the other is rejected with "changed by someone else".
`PREPARING + CANCELLED` or any lost update is impossible.
(`app/services/orders.py::_apply_transition`)

### Customer order cancellation

`POST /orders/<id>/cancel` (`login_required`, CSRF). Rules, all server-side:

| Case | Result |
| --- | --- |
| own order, `pending`/`confirmed` | cancelled (302) |
| own order, `preparing`/`ready`/`served`/`completed` | 409 (JSON) / flash (HTML), unchanged |
| already cancelled | 409 "already cancelled" |
| someone else's order, or nonexistent | **404** (no existence leak, same as M04 IDOR rule) |
| anonymous | 401 |
| reason > 255 chars | rejected, unchanged |

Ownership is enforced twice — `get_order_for_user` in the route and
`user_id = ?` inside the UPDATE. Staff cancellation (including from
`PREPARING`) is unchanged; customers cannot reach `/staff/*` (403).

**Cancellation record** — new nullable columns on `orders`:
`cancelled_at` (DB clock), `cancelled_by_id` (FK users, RESTRICT),
`cancellation_actor` (`customer`/`staff`/`admin`, from the actor's server-side
role), `cancellation_reason` (≤ 255, optional). Audit reuses the existing
`order_status_changed` / `order_status_change_rejected` events, now with an
`"actor"` key in metadata. Orders cancelled before M10 keep NULLs — who
cancelled them was never recorded.

### Restaurant tables

`RestaurantTable` (`restaurant_tables`): unique `name`, `capacity`
(CHECK 1–50), `status` (CHECK-constrained enum), timestamps.

```
AVAILABLE      -> OCCUPIED | RESERVED | OUT_OF_SERVICE
RESERVED       -> OCCUPIED | AVAILABLE | OUT_OF_SERVICE
OCCUPIED       -> CLEANING | AVAILABLE
CLEANING       -> AVAILABLE | OUT_OF_SERVICE
OUT_OF_SERVICE -> AVAILABLE
```

| Route | Role |
| --- | --- |
| `GET /staff/tables` — board: status counts, each table's newest active order with items + total | STAFF, ADMIN |
| `POST /staff/tables/<id>/status` | STAFF, ADMIN |
| `GET/POST /admin/tables/new`, `/admin/tables/<id>/edit` | ADMIN |

Audit: `table_created`, `table_updated`, `table_status_changed`.

### Order source / table association

`orders.source` (`dine_in`/`takeaway`/`delivery`/`online`, NOT NULL, existing
rows backfilled `online` — the web checkout was the only channel) and
`orders.table_id` (FK, RESTRICT). Rule enforced in
`resolve_order_channel()` **and** by `ck_orders_source_table`:
dine-in **requires** a table; every other source **must not** have one.
Dine-in rejects CLEANING/OUT_OF_SERVICE tables and marks the table OCCUPIED.
Checkout has an order-type radio + table select. **History is preserved:**
`table_id` is never cleared, so a completed order still shows its table after
the table is freed (tested).

### Reservations

`Reservation` (`reservations`) — separate from `Order`. Columns: `user_id`,
`table_id`, `reservation_date`, `reservation_time`, `guest_count`, `status`,
`holds_slot`, `reserved_at`, `updated_at`.

**Ownership.** `Authenticated user → reservation.user_id`. The form has no
owner field; routes pass `get_current_user()`; a POSTed `user_id` /
`customer_id` / `X-User-Id` is never read (tested). Customer lookups are
ownership-scoped in the query → someone else's reservation is **404**.

**Timestamps.** `reservation_date` + `reservation_time` = the requested
booking slot (restaurant wall-clock). `reserved_at` = when the booking was
made, `server_default=now()` — never client-supplied. `reserved_at` doubles as
the row's creation time, so there is no separate `created_at`.

**Slot rule.** No slot policy existed, so the smallest deterministic one:
fixed, non-overlapping **2-hour slots starting 11:00, 13:00, 15:00, 17:00,
19:00, 21:00**. One reservation = one table × one slot. Any other time
(e.g. 19:30) is rejected, so "overlapping time" and "same slot" coincide.
Bookings must be in the future (DB clock) and ≤ 60 days ahead; guests
1..table capacity; OUT_OF_SERVICE tables cannot be booked.

**Double-booking strategy.** Enforced by the database, not by
check-then-insert: `UNIQUE uq_reservations_table_slot (table_id,
reservation_date, reservation_time, holds_slot)`. `holds_slot` is TRUE while
the booking is live and NULL once cancelled; NULLs are distinct in unique
indexes on both MySQL and SQLite, so cancelling frees the slot but two live
bookings can never both commit. The service simply inserts and turns the
IntegrityError into "just been booked". A test with **two real threads on
two connections** booking the same slot yields exactly one success.

**Table state vs reservation state.** `restaurant_tables.status` is *current*
floor state only. Future availability (`available_tables(date, slot,
guests)`) looks at slot bookings, capacity and OUT_OF_SERVICE — it ignores
OCCUPIED/CLEANING (a table busy now can be booked for tonight), and a booking
never changes a table's current status. The `reserved` table status means
"being held on the floor right now", set by staff.

**Reservation lifecycle:** created `CONFIRMED` (availability is checked at
booking, so no approval step) → `COMPLETED` | `NO_SHOW` | `CANCELLED`
(staff); customer may cancel own `CONFIRMED` bookings before the slot starts.
Transitions use the same conditional-UPDATE pattern as orders.

| Route | Role |
| --- | --- |
| `GET /reservations/new?reservation_date&reservation_time&guest_count` — slot search, free tables | CUSTOMER |
| `POST /reservations` → confirmation page (table, date, time, guests, reserved by, reserved at, status) | CUSTOMER |
| `GET /reservations`, `GET /reservations/<id>`, `POST /reservations/<id>/cancel` | CUSTOMER (own only) |
| `GET /staff/reservations` (today onward), `POST /staff/reservations/<id>/status` | STAFF, ADMIN |

Staff see the customer's **username only** — the existing privacy convention
from the order queue (no email). Audit: `reservation_created`,
`reservation_status_changed` (with `actor`).

### Customer dashboard

Every login already lands on `/account/` (pinned by
`test_staff_approval::test_10b`), which was the role-aware landing page. For
customers it now **is** the customer dashboard: tiles (recommendations,
preferences, menu, book a table, my reservations, my orders) plus recent own
orders with a "can cancel" hint, upcoming own reservations, and tables free
right now (with a note that later availability is a separate search). Staff
and admin pages are unchanged (tested). No login routing changed.

### Sales reporting

`GET /admin/reports` (**ADMIN only**; staff and customers 403), query-string
filters: `range=today|week|month|last_month|custom&start=&end=` or
`month=YYYY-MM` (monthly statement). No sales table — every figure is
recomputed from `orders` (`app/services/sales.py`).

**Formulas.** No payment, tax, discount or refund data exists in the system
(`total == subtotal` since M04), so:

| Figure | Definition |
| --- | --- |
| Recognised sale / "paid order" | order with status `completed` (the bill is settled at completion; no payment record exists) |
| Gross sales | Σ `subtotal` of recognised sales (checkout-time snapshots, never current menu prices) |
| Discounts | 0.00 — not recorded; labelled "not recorded" |
| Tax | 0.00 — not recorded; labelled "not recorded" |
| Refunds | 0.00 — nothing is ever collected before completion, so nothing to refund |
| Net sales | gross − discounts − refunds |
| Collected | Σ `total` of recognised sales |
| Average order value | net ÷ recognised order count (0 when none) |

Cancelled orders are **never** sales; pending/confirmed/preparing/ready/served
are counted as pending. The brief's example (1,000 + 1,500 completed, 2,000
cancelled) reports **2,500**, tested. Labelled revenue, **not profit** — no
cost data exists.

Dashboard: today's and this month's sales, net sales and AOV for the range,
orders placed / paid / cancelled / pending, financial breakdown, sales by
order type (count, net, %), current table-status counts, daily breakdown with
trend bars, sales by table (all tables, including zero rows; only dine-in
orders carry a table), and sales by hour.

**Dates.** Grouped by `created_at` (when the order was placed). "Today" comes
from the **database clock** (`app/utils/clock.py`) — the same clock that
stamps `created_at` — so no second timezone system. Ranges are
`[start 00:00, day-after-end 00:00)`; boundary tests cover 23:59:59 and
00:00:00 across a month end. Custom ranges ≤ 366 days; bad input falls back
to this month with a message.

### Migration

**`b5e2f8c41a07`** (`down_revision = 7c4e1a9b52d3`), hand-written: creates
`restaurant_tables` and `reservations`; adds the six `orders` columns, two
FKs, `ix_orders_table_id`, `ix_orders_created_at` and three CHECKs; widens
`ck_orders_status` for `served` and `ck_audit_logs_event_type` for 5 events.
Downgrade maps `served` → `ready`, deletes the 5 new audit event rows (same
policy as earlier revisions) and drops everything; no order row is lost.

Verified: `tests/test_migrations.py` (migrated schema == models across all 11
tables, round trip) and `tests/test_ops_migration.py` (pre-existing orders
backfilled `online`/NULL, DB rejects dine-in without table, `served`
accepted, downgrade keeps both orders). **Applied to live MySQL 8.0.46 and
verified** — see "M10 final verification" below.

### Indexes

`ix_orders_created_at` (report ranges), `ix_orders_table_id` (board, table
report), `ix_reservations_user_id` (my reservations),
`ix_reservations_date_time` (staff list, availability); the unique slot index
also serves table lookups. `orders.source`/`status` not indexed — reports
already filter by date first. Staff queue now eager-loads `Order.table`.

### Tests — 90 new

| File | Tests | Covers |
| --- | ---: | --- |
| `test_restaurant_ops.py` | 43 | customer cancel matrix, ownership, 401/404/409, CSRF, reason length, UI button, staff/admin cancel recorded, lifecycle, **3 race tests**, tables CRUD/capacity/status + DB CHECKs, source/table rules + DB CHECK, historical table, table RBAC + audit, board |
| `test_sales.py` | 17 | cancelled ≠ sales, gross/discount/tax/refund/net/collected/AOV, daily + monthly, presets, invalid ranges, hourly, by source/table, historical prices, month/midnight boundaries, served = pending, RBAC, "not profit" |
| `test_reservations.py` | 29 | owner/slot/`reserved_at`, same/different table & slot, off-slot time, DB unique constraint, cancel frees slot, capacity/guests, out-of-service, date/time validation, slot-aware availability, staff transitions, **threaded concurrent booking**, owner spoofing, IDOR, CSRF, 409, RBAC, username-only staff view, dashboard own-data-only, staff/admin dashboards unchanged, `served` step |
| `test_ops_migration.py` | 1 | migration against existing data, round trip |

One existing test changed: `test_foundation.py` pins the set of tables and
now includes the two new ones. No assertion was weakened.

**Non-vacuity proven:** dropping the status condition from the conditional
UPDATE fails exactly the three race tests; dropping
`uq_reservations_table_slot` fails the four double-booking tests (including
the threaded one). Both restored.

**Harness finding:** Flask-SQLAlchemy picks `StaticPool` (one shared
connection) whenever the configured URI is in-memory at `create_app` time, so
overriding `app.config["SQLALCHEMY_DATABASE_URI"]` afterwards still shares one
connection across threads. The concurrency test patches `TestingConfig`
*before* `create_app` and asserts the pool is not `StaticPool`.

### Security review (new code)

Every new route has `require_role`/`customer_required`/`login_required`;
all POSTs are CSRF-protected (tested on cancel routes); no identity is read
from form/args/headers; IDOR returns 404 for orders and reservations; enum and
numeric inputs validated in services and backed by DB CHECK/UNIQUE; no `|safe`
in new templates (reasons rendered escaped); no PII beyond username on staff
views; no new secrets, debug code or dependencies.

### Known limitations (M10)

- No payment, tax, discount or refund data — those rows read 0.00 until a
  payments milestone adds real records (issue #31).
- Table status is not auto-freed when a dine-in order completes; staff move
  it OCCUPIED → CLEANING → AVAILABLE on the board.
- Fixed 2-hour slots; no walk-in/reservation reconciliation (a booked table
  is not blocked from dine-in checkout at that time).
- Staff cannot place orders on a customer's behalf (no POS); dine-in orders
  come from customer checkout.
- Report and "today" dates follow the database clock (UTC on SQLite, the
  server zone on MySQL) — correct as long as the MySQL server runs in
  restaurant-local time.
- `scripts/seed_demo.py` does not seed tables yet (an edit was declined during
  the milestone); an admin adds them at `/admin/tables/new`.

### M10 final verification — real MySQL (2026-09-29) ✅ production-verified

Performed against the project's live **MySQL 8.0.46** database
(`quickjunctiondb`, REPEATABLE-READ, server clock UTC+05:45), not SQLite.

**Migration.** Live DB was at `7c4e1a9b52d3` (5 users, 2 orders, 18 menu
items). A `mysqldump --single-transaction` backup was taken first (kept
outside the repo). `flask db upgrade` applied `b5e2f8c41a07` with **no
error** — including `ck_orders_source_table` alongside the `table_id`
`ON DELETE RESTRICT` foreign key, the combination previously only reviewed
offline. `flask db current` → **`b5e2f8c41a07 (head)`**. `flask db check`
reports only the long-standing enum-CHECK autogenerate false positive
(documented since M03/M04) — no column, table, index or FK drift. Existing
data intact: both orders backfilled `online`/no table, counts and
`order_items` price snapshots unchanged.

**Schema (from `information_schema`).** `restaurant_tables` and
`reservations` present, InnoDB; every M10 column with the expected type and
default; CHECKs `ck_restaurant_tables_capacity_range`, `…_status`,
`ck_reservations_guest_count_positive`, `ck_reservations_status`,
`ck_orders_source`, `ck_orders_cancellation_actor`, `ck_orders_source_table`,
`ck_orders_status` (now includes `served`); FKs all `RESTRICT`; indexes
`uq_reservations_table_slot` (unique), `ix_reservations_user_id`,
`ix_reservations_date_time`, `ix_orders_table_id`, `ix_orders_created_at`.

**Direct constraint probes — 21/21 as expected**, inside one transaction
that was rolled back (0 rows left): rejected dine-in without table,
takeaway/delivery/online with table, capacity 0 and 51, duplicate table
name, invalid table/order status, unknown source, nonexistent table (FK),
guest count 0, deleting a table referenced by orders, and a **duplicate live
reservation for the same slot (1062)**; accepted valid rows, `served`, and
**two cancelled (`holds_slot` NULL) rows for the same slot** — confirming
MySQL treats NULLs as distinct in the unique slot index.

**Full suite on MySQL** (`TEST_DATABASE_URL` → a disposable
`quickjunction_test` database; the live DB is never used by tests):
**589 passed, 1 skipped, 0 failed**, 18 warnings, 248 s. SQLite:
**588 passed, 2 skipped** (the MySQL-only race tests), 24 warnings. All
warnings are the pre-existing `migrations/env.py` deprecation (#13).

The first MySQL run had 7 failures, fixed by category:

| Category | Failure | Fix |
| --- | --- | --- |
| **A — real bug** | `b5e2f8c41a07.downgrade()` dropped `ix_orders_table_id` and `ix_reservations_user_id` while foreign keys still needed them → MySQL 1553; a real `flask db downgrade` would have stopped half-way (MySQL DDL is non-transactional) | drop FKs before indexes; drop `reservations` without dropping its indexes first. Upgrade path unchanged, so the live DB (upgraded before the fix) is identical. |
| B — MySQL-specific | PyMySQL reports CHECK violations (3819) as `OperationalError`, SQLite as `IntegrityError` (`test_menu::test_7b`, 2 M10 tests, `test_ops_migration`) | `rejected_by_check_constraint()` in `tests/conftest.py`: accepts either class **only** if the message is a CHECK violation, so a lost connection cannot pass |
| C — test infra | `test_foundation` asserted tests never use MySQL | now asserts the stronger rule: a MySQL test DB must be a `*_test` database and never the app's `DATABASE_URL` — also enforced in the `app` fixture, so `drop_all()` can never reach the live DB |
| C — test infra | migration tests share one MySQL database (each gets a fresh in-memory DB on SQLite), so one test's leftovers broke the next | autouse fixture wipes the disposable test DB before migration tests on MySQL |
| pre-existing | full downgrade-to-base fails on MySQL in **pre-M10** revisions (see #32) | not changed (historical migrations); `test_downgrade_and_reupgrade_are_reversible` skips on MySQL only, with the reason; still runs on SQLite. M10's own round trip is tested on MySQL by `test_ops_migration` |

**Concurrency on MySQL** (`tests/test_mysql_concurrency.py`, runs only
against MySQL): two threads, two pooled connections, barrier-synchronised,
15 rounds per test, stable over 5 consecutive runs (75 + 75 contested races):
- customer cancel vs staff start-preparing — **exactly one wins every
  round**, final row is either `cancelled` with metadata or `preparing` with
  none; never both. Non-vacuity: with the status condition removed from the
  UPDATE, both succeeded (`['cancel', 'prepare']`) and the test failed.
- same table/date/slot booking — **exactly one `ok`, one clean
  `ReservationError` conflict**, exactly one live reservation.
- Finding (test-only): a MySQL REPEATABLE-READ session that has already read
  keeps its snapshot, so verification reads must end their transaction first
  (`expire_all()` is not enough). The application is unaffected — the
  conditional UPDATE and unique index use InnoDB's locking current read, and
  services commit before refreshing.

**End-to-end** (`tests/test_m10_end_to_end.py`, passes on MySQL and SQLite):
customer logs in → lands on `/account/` dashboard → sees free tables →
slot-aware search → books T01 (a forged `user_id` for another customer is
ignored) → confirmation shows owner + `reserved_at` → listed under My
reservations → another customer's reservation is 404 → dine-in order at T02
with correct source/table → cancels while pending (actor/by/reason/time
recorded) → staff board shows the active order, reservations list shows
usernames only (no email) → staff start preparing another order → customer
cancel of it is **409** and the order stays `preparing` → valid table
transitions succeed, `available → cleaning` is refused → staff get 403 on
reports → admin report for today: 2 completed sales = ₹1540.00, 3 placed,
1 cancelled excluded, by source (dine-in 1, takeaway 1), by table (T01 1,
T02 0), daily and hourly rows correct. Historical safety: menu repriced
385 → 999 leaves the completed order at ₹770.00 with its 385.00 snapshot and
table T01; cancellation metadata intact; a cancelled reservation keeps its
row but frees its slot, which is then rebooked.

**Security review.** Every M10 route carries `require_role` /
`customer_required` / `login_required`; no route reads a user id or role from
form, args, JSON or headers (grep-verified; spoofing tested); IDOR returns
404 for orders and reservations; customer cancel is ownership-scoped inside
the UPDATE; staff views show username only; all SQL is ORM or bound
`sa.text` parameters (the one f-string, in the test wipe fixture, interpolates
table names read from the server); no `|safe`; no secrets in source (the
backup and DB password never printed or committed); state transitions are
single conditional UPDATEs committed atomically. `.env` runs
`APP_ENV=development` as MySQL `root` — acceptable locally, refused by
`ProductionConfig` (see `docs/MYSQL_SETUP_HANDOFF.md` §5).

**Verdict: M10 is production-verified on MySQL**, with the limitations
listed under the M10 section and known issues #31–#32.

---

## Milestone 11 — Payments, refunds, automatic table release ✅

Baseline before changes: **588 passed, 2 skipped** (SQLite). Built on the
existing order, audit, RBAC and reporting code — no second order or sales
system; the report still derives every figure from `orders` + `payments`.

### Payment model

`Payment` (`payments`): `order_id` (FK orders, RESTRICT, **UNIQUE** — one
payment per order), `method` (`cash`/`card`/`wallet`, CHECK), `amount`
(`Numeric(10,2)`, CHECK > 0), `refunded_amount` (default 0, CHECK
`0 ≤ refunded_amount ≤ amount`), `captured_at` (DB clock), `recorded_by_id`
(FK users), `refunded_at`, `refund_reason` (≤ 255; latest), `updated_at`.
Every refund is also an audit row carrying its own amount, so the history
is complete even though the row keeps one cumulative total.

**Scope decisions.** Payment is taken at the counter by staff — there is no
card gateway (offline-first; no card data is stored). One payment per order;
split bills and tips are out of scope. The amount is always the order's
server-side `total` — a client-posted `amount`/`total` is ignored (tested).
**Tax and discounts are still not recorded** and stay 0.00 "not recorded" in
reports: no rule for them exists in the project, and inventing a rate would
be invented accounting. They need a decision (e.g. VAT %, service charge,
discount policy) before they can be built.

### Rules

| Rule | Enforcement |
| --- | --- |
| Pay any non-cancelled order once | `record_payment` locks the order row (`SELECT … FOR UPDATE`), re-reads status + payment; UNIQUE `order_id` catches a concurrent second insert |
| A cancelled order cannot be paid | same locked re-read |
| **A paid order cannot be cancelled until fully refunded** (staff or customer) | `NOT EXISTS (unrefunded payment)` inside the cancel UPDATE in `orders._apply_transition` — same order row the payment path locks. Customers see no cancel button once paid and are told to ask staff |
| Refunds are ADMIN-only, partial or full, never above the amount | conditional `UPDATE … WHERE refunded_amount + x <= amount` + CHECK; invalid amounts (0, negative, text, NaN, Infinity) rejected |
| Money is Decimal end to end | 3 × 0.10 = 0.30 exactly (tested) |

Consequence: a cancelled order can never hold money, so the report needs no
special "paid then cancelled" accounting.

### Automatic table release

When a dine-in order becomes `completed` or `cancelled` and **no other
active order remains on that table**, the table moves `OCCUPIED → CLEANING`
in the same transaction as the order change. A table that staff had already
moved away from OCCUPIED is left alone. Staff still mark it AVAILABLE after
cleaning (M10 known limitation closed). The order-status audit row covers
this; the automatic table change has no separate audit event.

### Routes

| Route | Role |
| --- | --- |
| `POST /staff/orders/<id>/payment` (`method`) | STAFF, ADMIN |
| `POST /staff/orders/<id>/refund` (`amount`, `reason`) | **ADMIN** |

Staff order page: payment card (collect buttons per method, or paid details
+ admin refund form). Queue: "Paid" column (eager-loaded, no N+1). Customer
order page: Paid badge, method, time, refunded amount. Audit:
`payment_recorded`, `payment_refunded`.

### Report definitions (changed)

| Figure | Before (M10) | Now (M11) |
| --- | --- | --- |
| Refunds | 0.00 "not recorded" | Σ `refunded_amount` on completed orders |
| Net sales | gross − 0 − 0 | gross − discounts − refunds |
| Paid orders | = completed orders | completed orders **with a payment** |
| Collected | Σ `total` of completed | Σ (`amount − refunded_amount`) on completed orders |
| Paid in advance | — | net payments on orders not completed yet |
| Completed but unpaid | — | completed orders with no payment (money owed) |
| Discounts, tax | 0.00 "not recorded" | unchanged — still not recorded |

`tests/test_sales.py::test_cancelled_and_unfinished_orders_are_not_sales`
was updated for the new "collected" definition (it now records a payment on
one of the two completed orders and asserts collected = that payment, plus 1
unpaid). `test_completed_order_keeps_its_table_after_table_is_freed` now
asserts the automatic CLEANING instead of setting it by hand. Both are the
requested behaviour changes, not weakened assertions.

### Migration

**`c3a9d7e21f58`** (`down_revision = b5e2f8c41a07`): creates `payments`,
widens `ck_audit_logs_event_type` by 2 events. Downgrade: deletes the 2 new
audit event rows, restores the constraint, `drop_table('payments')` only
(MySQL-safe — no index dropped before its foreign key; see #32). No existing
row touched. Schema-match and round-trip tests pass on SQLite and MySQL.
**Applied to the live `quickjunctiondb` and verified** — see "M11 live MySQL verification" below.

**Results:** SQLite **608 passed, 5 skipped** (the MySQL-only races); MySQL
test database **612 passed, 1 skipped** (#32), 0 failed.

### Tests — 20 + 3 new

- `tests/test_payments.py` (20): server-side amount (forged amount ignored),
  audit, invalid method, double payment (service + DB UNIQUE), DB refund
  CHECK, cancelled order unpayable, RBAC (401/403) + CSRF, partial→full
  refund bounds, 6 invalid refund amounts, stale concurrent refund cannot
  overdraw, refund ADMIN-only + audit, paid order not cancellable by customer
  or staff until fully refunded (partial is not enough), stale cancel after
  payment refused, report figures from payments (refunds, net, paid,
  collected, prepaid, unpaid, AOV), table released only after the last
  active order, release never overrides a non-occupied table, Decimal.
- `tests/test_mysql_concurrency.py` (+3, MySQL only): two cashiers → exactly
  one payment; payment vs cancel → never both (the order is either cancelled
  and unpaid or paid and not cancelled); two full refunds → exactly one.
  15 rounds each, stable over 5 runs.

**Non-vacuity:** removing the "no unrefunded payment" clause from the cancel
UPDATE fails both paid-cancel tests on SQLite and the payment-vs-cancel race
on MySQL (`['cancelled', 'paid']`). Restored.

### M11 live MySQL verification (2026-09-29) ✅ production-verified

Against the live **`quickjunctiondb`** (MySQL 8.0.46), commit `b3b6e89`.

**Backup.** `mysqldump --single-transaction` → `quickjunctiondb_pre_m11.sql`
(exit 0, 27,418 bytes, dump-completed footer present, 12 tables + data; kept
outside the repo; the M10 backup untouched).

**Migration.** Live DB was at `b5e2f8c41a07`. `flask db upgrade` applied
`c3a9d7e21f58` with no error. `flask db current` → **`c3a9d7e21f58
(head)`**, equal to the repository head. `flask db check` shows only the
documented enum-CHECK autogenerate false positive (now also listing the new
`ck_payments_method`); no table/column/index/FK drift.

**Schema (`information_schema`).** `payments` InnoDB; columns and types as
modelled (`decimal(10,2)` money, `refunded_amount` default 0.00,
`captured_at`/`updated_at` default now()); PK; UNIQUE `order_id`; FKs
`order_id → orders` and `recorded_by_id → users`, both RESTRICT; CHECKs
`ck_payments_amount_positive`, `ck_payments_refund_within_amount`,
`ck_payments_method`. `orders` unchanged by M11 (its M10 CHECKs intact).
Audit CHECK: all **26** `AuditEvent` values accepted by direct insert and an
unknown value rejected (3819) — in a rolled-back transaction.

**Existing data survived.** Before and after: users 5, orders 2, order_items
2, menu_items 18, audit_logs 17 (max id 17), payments 0; both orders
unchanged (`pending`, `online`, ₹229.00).

**Behaviour on the live DB — 44/44 checks, zero residue.** Run through the
real routes and services on one connection inside an outer transaction
rolled back at the end (the scoped session was swapped, for that process
only, for a plain `Session` with `join_transaction_mode="create_savepoint"`,
so every service commit released a savepoint). Covered:

- payments: staff record **cash, card, wallet**; amount = server total, a
  forged `amount`/`total` of 1.00 ignored (₹498.00 recorded); duplicate
  refused; customer 403; cancelled order cannot be paid;
- refunds: admin partial (1.00 + reason) and full; over-refund refused both
  after full and as a single oversized request; DB CHECK blocks overdraw
  (3819); a stale second full refund refused; **staff 403, customer 403**;
- cancellation: unpaid pending order cancels; paid order refused for customer
  (409) and staff; partially refunded refused; fully refunded cancels (actor
  `staff`); a stale cancel that never saw the payment refused by the guard
  inside the UPDATE;
- tables: dine-in occupies; completing A leaves the table OCCUPIED while B is
  active; cancelling B → **CLEANING**; historical `table_id` kept; a table
  staff had moved to AVAILABLE is not forced to CLEANING;
- report (today): completed 2, gross 996.00, **refunds 5.00, net 991.00**,
  paid 1, collected 493.00, completed-but-unpaid 1, paid-in-advance 995.00,
  cancelled 3 (never sales), **tax 0.00 / discounts 0.00 "not recorded"**,
  by source dine-in 2, by table T1 493.00 / T2 498.00; admin page renders;
  exactly 4 `payment_recorded` + 4 `payment_refunded` audit rows written.

After rollback every live row count equalled the baseline and no
verification user remained. Two side effects outside the tables, both
harmless: the app's file logger wrote 35 lines for the throwaway users
(ids 6–8) to the git-ignored `logs/security.log`; and InnoDB does not roll
back AUTO_INCREMENT, so the next ids skip ahead (users 12, orders 21,
payments 9, audit 98) — nothing is reused.

**Concurrency** (needs several committing connections, so run on the
disposable `quickjunction_test` on the same server, via the suite): two
cashiers → one payment; payment vs cancel → never both; two full refunds →
one — 15 rounds each, all passing.

**Full suites.** SQLite **608 passed, 5 skipped** (MySQL-only races), 24
warnings, 128 s. MySQL `quickjunction_test` **612 passed, 1 skipped** (#32),
18 warnings, 439 s (both run concurrently, hence the durations). Counts equal
the M11 baseline; 0 failures. Warnings are the pre-existing `env.py`
deprecation (#13).

**Security (read-only review).** Payment route takes only `method` from the
client; order from the URL id + DB, amount from the locked order row. Refund
route is `require_role(ADMIN)` and acts on `order.payment`, never a
client-supplied payment id; amount parsed to `Decimal` and bounded by the
conditional UPDATE + CHECK. Duplicate payment: UNIQUE `order_id`. Races:
row lock + in-UPDATE guards. No raw/f-string SQL, no `|safe`, no debug
output, no secrets in the repo.

**Verdict: M11 is production-verified on live MySQL.** Remaining: tax and
discounts not recorded (#31); full downgrade-to-base on MySQL (#32).

---

## Milestone 12 — Tax + discounts ✅

First milestone of the fast-track plan (M12 tax/discounts → M13 inventory →
M14 kitchen → M15 UI → M16 final audit). Baseline: SQLite **608 passed, 5
skipped**; MySQL test DB **612 passed, 1 skipped**.

### Pricing formula (`app/services/pricing.py` — the only place it lives)

```
discounted_subtotal = subtotal - discount_amount
tax_amount          = discounted_subtotal x tax_rate / 100   (ROUND_HALF_UP to 0.01)
total               = discounted_subtotal + tax_amount
```

Decimal end to end. Percentage discounts: `subtotal x pct / 100`, half-up.
A discount can never exceed the subtotal.

### Configuration

`PricingSettings` (`pricing_settings`, one row, id 1), seeded by the
migration with **tax 13.00 %** and **staff maximum discount 20.00 %** — the
application's configured defaults, not a legal claim. Defaults live once, in
`app/models/pricing_settings.py`; no `0.13` anywhere else. DB CHECKs: tax
0–50 %, staff cap 0–100 %. Admin edits them at **`/admin/settings`**
(`require_role(ADMIN)`, CSRF, validated server-side, audited as
`pricing_settings_changed` with old → new).

### Order snapshot (never recomputed)

New `orders` columns: `discount_type` (`percent`/`fixed`), `discount_value`,
`discount_amount`, `discount_reason`, `discounted_by_id`, `tax_rate`,
`tax_amount`. Checkout snapshots today's tax rate with zero discount;
`total` now equals the formula above. A later discount re-prices using the
**order's own `tax_rate`**, never the current setting (tested by changing the
rate to 5 % and discounting an old 13 % order). Menu price changes never
reach an order. Existing orders were backfilled with discount 0 and tax 0 —
exactly what they were charged.

DB CHECKs: `discount_amount` between 0 and `subtotal`; `tax_amount >= 0`;
`ck_orders_total_formula`: `ABS(total - (subtotal - discount_amount +
tax_amount)) < 0.005` — a half-cent tolerance because SQLite stores NUMERIC
as binary float (on MySQL DECIMAL it is exact; any real error is ≥ 1 cent).

### Discounts — who and when

| Actor | May discount |
| --- | --- |
| Customer | never (no route; checkout ignores posted discount/tax/total fields — tested) |
| STAFF | up to `staff_max_discount` % of the subtotal; a fixed amount is measured as a % too |
| ADMIN | up to 100 % |

Every non-zero discount needs a reason (≤ 255 chars); value 0 removes the
discount. Only **unpaid** orders that are not completed/cancelled can be
discounted. Route: `POST /staff/orders/<id>/discount` (STAFF, ADMIN; CSRF;
only type/value/reason are read from the form — forged `discount_amount`,
`tax_amount`, `total`, `discounted_by_id` are ignored, tested). Audited as
`order_discount_applied` with type, value, amount and new total.

### Payments, refunds, cancellation

Unchanged code paths: payment still takes the server-side `order.total`,
which now includes discount and tax. Refunds remain bounded by the actual
payment. Paid-order cancellation rules unchanged.

**Real bug found by the MySQL race test and fixed.** `apply_discount` locked
the order row but checked "already paid?" via `locked.payment` — a lazy load,
which under MySQL REPEATABLE READ is a *snapshot* read and could miss a
payment committed after the transaction's first read. The race test caught
it immediately (payment 226.00 recorded, then a discount moved the total to
203.40). Fixed with a locking `SELECT … FOR UPDATE` on `payments`. SQLite
could never show this. (`record_payment`'s similar `locked.payment` read is
already backstopped by the UNIQUE `order_id`; the cancel guard is a
`NOT EXISTS` inside the UPDATE, a locking read — neither is exposed.)

### Reporting

Reports now read the snapshots: **Discounts** = Σ `discount_amount`, **Tax**
= Σ `tax_amount` (each order's own rate), **Net sales** = gross − discounts −
refunds (tax excluded — collected for the tax authority). The "not recorded"
labels are gone. Changing settings after the fact does not move any reported
figure (tested).

### UI

Staff order page: subtotal / discount (with reason) / tax (rate) / total and a
discount form (unpaid, unfinished orders only; shows the role's cap).
Customer order page: the same breakdown. Checkout: tax preview at the current
rate (display only — recomputed server-side). Admin nav: **Settings**.

### Migration

**`d7f1e3a9c2b4`** (`down_revision = c3a9d7e21f58`): creates and seeds
`pricing_settings`; adds the 7 order columns, FK `discounted_by_id → users`
(RESTRICT) and 4 CHECKs; widens the audit allow-list by 2 events. Downgrade
drops the FK before the columns (MySQL-safe, see #32). Schema-match and
round-trip tests pass on SQLite and MySQL. **Not applied to live
`quickjunctiondb` yet (#34).**

### Tests

- `tests/test_pricing.py` (**32**): default snapshot; percentage, fixed and
  zero discounts; half-up rounding (0.065 → 0.07, 4.9995 → 5.00); staff cap
  exactly / just over (percent and fixed); admin 100 %; 6 invalid/excessive
  values; reason required and bounded; DB CHECKs; settings changes never
  touch past orders and re-pricing uses the order's own rate; menu repricing;
  5 invalid settings; settings page 401/403/403/admin + audit; discount route
  401/403 + forged fields ignored + audit; customer cannot self-discount at
  checkout; CSRF; payment takes the discounted taxed total and locks pricing;
  stale discount after payment refused; completed/cancelled not
  discountable; refunds bounded by the payment; report uses snapshots after
  settings change; order and checkout pages show the breakdown.
- `tests/test_mysql_concurrency.py` (+1, MySQL only): discount vs payment —
  the payment always equals the order's final total; stable over 5 runs
  after the fix (failed every run before it).
- **Existing tests updated** (behaviour change, not weakening): 13 assertions
  that hard-coded "total == subtotal" (no tax existed) now assert the exact
  taxed values, e.g. 59.97 → tax 7.80 → 67.77, 498.00 → 562.74, and one M11
  report assertion now expects tax 325.00 instead of 0.00.
  `test_17_client_total_manipulation_ignored` was strengthened to also forge
  `tax_amount` and `discount_amount`.

**Non-vacuity:** removing the paid-order check and the staff cap from
`apply_discount` fails exactly the 3 matching tests; restored.

**Results:** SQLite **640 passed, 6 skipped** (608 + 32; +1 MySQL-only
skip), 24 warnings. MySQL test DB **645 passed, 1 skipped** (#32), 18
warnings, 417 s. 0 failures.

### Security review

New routes: discount `require_role(STAFF, ADMIN)`, settings
`require_role(ADMIN)`; both CSRF-protected. Only type/value/reason (and the
two settings values) come from the client; every amount is computed
server-side from the locked order row. Caps enforced from the actor's
server-side role. Row lock + locking payment read close the discount/payment
race. No raw/f-string SQL, no `|safe`, no debug output, no secrets.

---

## Milestone 13 — Inventory / stock management ✅

Baseline: SQLite **640 passed, 6 skipped**; MySQL test DB **645 passed, 1
skipped**. A practical restaurant inventory, not an ERP.

### Architecture — extends, does not duplicate

The M03 `Ingredient` and `MenuItemIngredient` tables were **extended** rather
than a parallel inventory model added:

- **`Ingredient`** + `unit` (`g`/`kg`/`ml`/`l`/`piece`), `current_quantity`,
  `minimum_quantity` (CHECK ≥ 0), `is_active` ("tracked in inventory"),
  `updated_at`. Quantities `Numeric(12,3)`.
- **`MenuItemIngredient.quantity`** = the **recipe** amount per portion.
  0 (server default) means "listed for recommendations, not stock-tracked"
  — every link the menu form's comma list creates — so the menu form and
  recommendations are unchanged, and editing a menu item's ingredient list
  never erases a recipe amount (SQLAlchemy only inserts/deletes changed
  association rows; tested).
- **`StockMovement`** (`stock_movements`, new): the ledger — `movement_type`
  (`purchase`, `restock`, `sale`, `waste`, `adjustment`), signed
  `quantity_change`, `quantity_after`, `order_id` (sales only; CHECK),
  `actor_id`, `note`, `created_at`.

### Rules (`app/services/inventory.py`)

- **Quantity never changes without a ledger row.** One private writer,
  `_move`, applies `UPDATE … SET current_quantity = current_quantity +
  :delta` (atomic under concurrency) and records the resulting level in the
  same transaction. Creating/editing an ingredient never touches quantity;
  opening stock is a PURCHASE.
- **Sale deduction** happens inside the existing atomic `→ COMPLETED`
  transition, in the same transaction (a failure rolls back both — tested
  by injecting a failure after the deduction). Quantity = Σ portions ×
  recipe amount over tracked recipe lines. **Idempotent twice over**: the
  function skips ingredients already deducted for that order, and UNIQUE
  `(order_id, ingredient_id)` rejects a second SALE row at the database.
  Cancelled orders never deduct; a completed order cannot be cancelled.
- **Insufficient stock** is refused **at checkout** ("Sorry, we are out of
  bun, patty…"). Completion is never blocked — a served order must be able
  to close — so concurrent orders can take stock negative; it shows as
  **short** (#35).
- **Low stock**: tracked and `current ≤ minimum` (with a minimum set) or
  negative.
- WASTE and ADJUSTMENT require a note. Quantities are Decimal, finite,
  bounded (≤ 1,000,000), non-zero; WASTE is entered positive and stored
  negative; ADJUSTMENT is signed.

### Authorization

| Action | Customer | STAFF | ADMIN |
| --- | --- | --- | --- |
| View stock, history, usage | ✗ 403 | ✓ | ✓ |
| Record purchase / restock / waste | ✗ | ✓ | ✓ |
| Record adjustment (count correction) | ✗ | ✗ (route + service) | ✓ |
| Create/edit ingredients, recipes | ✗ | ✗ 403 | ✓ |

Every manual change has an actor (the movement row) and an audit event;
sales carry the completing staff member and the order id.

### Routes / UI

| Route | Role |
| --- | --- |
| `GET /staff/inventory?days=7\|30\|90` — stock list, status (ok / low / short / not tracked), low-stock banner, usage / wastage / purchases+restocks in the window | STAFF, ADMIN |
| `GET /staff/inventory/<id>` — movement history (ledger with running level, actor, note) + record form | STAFF, ADMIN |
| `POST /staff/inventory/<id>/movement` | STAFF, ADMIN (adjustment ADMIN only) |
| `GET/POST /admin/inventory/new`, `/admin/inventory/<id>/edit` | ADMIN |
| `GET/POST /admin/menu/<item_id>/recipe` — per-portion amounts, add an ingredient | ADMIN |

Nav: **Inventory** for staff/admin; **Recipe** button on the admin menu list.
Reports show quantities only — no cost is stored, so no valuation is claimed
(#36).

Audit events added: `stock_item_saved`, `stock_movement_recorded`,
`recipe_updated` (31 total).

### Migration

**`e5b8c1d4f7a2`** (`down_revision = d7f1e3a9c2b4`): 5 ingredient columns +
2 CHECKs; `menu_item_ingredients.quantity` + CHECK; `stock_movements` with 3
FKs (RESTRICT), 3 CHECKs, the unique idempotency key and
`ix_stock_movements_ingredient_created`; audit allow-list +3. Existing
ingredients start at 0 and existing links at recipe 0 — no behaviour change
until an admin enters stock and recipes. MySQL-safe downgrade (drop_table /
column drops only). **Not applied to live `quickjunctiondb` yet (#34).**

### Tests

- `tests/test_inventory.py` (**25**): ingredient creation + validation (no
  movement from a definition); purchase / restock / waste / adjustment
  ledgered with correct running levels and actors; 9 invalid movements
  (zero, negative, text, NaN, oversize, missing note for waste/adjustment,
  manual "sale", unknown type); staff cannot adjust; recipe amounts survive
  the menu form; exact deduction on completion, none before it; retried
  processing deducts nothing; DB rejects a second SALE row; cancelled /
  unfinished orders deduct nothing; untracked ingredients skipped; failed
  completion rolls back the deduction; checkout refuses what cannot be made
  (service + customer-facing message); served order completes even when
  stock goes short; low-stock detection; RBAC (customer 403 ×5, staff view +
  purchase allowed, admin pages 403, staff adjustment refused) + audit;
  admin ingredient + recipe management + audit + low banner; CSRF.
- `tests/test_mysql_concurrency.py` (+1, MySQL only): two order completions
  and a purchase hit one ingredient simultaneously, 15 rounds — the level is
  exact every round and always equals the ledger sum; stable over 3 runs.

**Non-vacuity:** removing the idempotency skip → the DB unique key still
refuses the duplicate (test fails loudly); removing the deduction call → 6
tests fail; removing the checkout stock check → 2 fail. All restored.

**Results:** SQLite **665 passed, 7 skipped** (640 + 25; +1 MySQL-only
skip), 24 warnings. MySQL test DB **671 passed, 1 skipped** (#32), 18
warnings, 736 s (run overlapped the SQLite run). 0 failures. No existing test
needed changing (only the pinned table list gained `stock_movements`).

### Security review

All six routes `require_role`-gated as tabled; POSTs CSRF-protected; the
service re-checks the ADJUSTMENT role; recipe form reads only `q_<int>` keys
and refuses ingredients not linked to the item; all SQL via ORM/bound
parameters; no `|safe`; no secrets or debug output. Customers see only an
"out of …" message at checkout — never stock levels.

---

## Milestone 14 — Kitchen operations ✅

Baseline: SQLite **665 passed, 7 skipped**; MySQL test DB **671 passed, 1
skipped**. A focused kitchen screen — no new statuses, no new write path.

### Design

- **Queue** (`app/services/kitchen.py::queue`): orders in PENDING /
  CONFIRMED / PREPARING / READY, grouped into four columns, **oldest first**.
  SERVED / COMPLETED / CANCELLED leave the board. Items and table are
  eager-loaded — a flat 3 queries however long the queue (tested).
- **Actions**: one forward step per column (confirm → start preparing → mark
  ready). Each button posts to the **existing** `POST
  /staff/orders/<id>/status` route, so CSRF, the transition allow-list, the
  atomic conditional UPDATE (M10), the paid/stock rules (M11/M13) and the
  `order_status_changed` audit all apply unchanged. Serving/completing and
  cancelling stay on the full staff order page. The route gained
  `return_to=kitchen` — an **allow-list of one named page**, never a URL, so
  it cannot become an open redirect (tested with four hostile values).
- **Timestamps**: new nullable `orders.preparing_at` / `orders.ready_at`,
  set by the database clock **inside the same conditional UPDATE** that
  moves the order to PREPARING / READY — so only the winning transition
  stamps them, and later steps never rewrite them. Existing orders keep NULL
  (their timing was never recorded).
- **Card**: order number, age (red after 30 min), source and table, cooking
  / ready time, each item with quantity. **No customer data** — no username,
  email or anything else (tested). Notes: orders have no notes field, so
  none are shown (#37).
- **Stats** (header): prepared today (count of `ready_at` today), average
  preparation time (`ready_at − preparing_at`, today), longest-waiting active
  order. Deliberately minimal.
- Wall-screen friendly: `<meta http-equiv="refresh" content="30">` via a new
  `head` block in `base.html`; no JavaScript.

| Route | Role |
| --- | --- |
| `GET /staff/kitchen` | STAFF, ADMIN (customer 403, anonymous 401) |

Nav: **Kitchen** for staff/admin.

### Concurrency

Unchanged mechanism, now also covering the stamps: the MySQL cancel-vs-
start-preparing race test (15 rounds) was **strengthened** to assert that a
cancelled order has no `preparing_at` and a preparing one has it — stable
over 3 runs. A SQLite stale-view test shows a losing kitchen tap leaves no
stamp.

### Migration

**`f3a6d9b2e8c5`** (`down_revision = e5b8c1d4f7a2`): two nullable DateTime
columns on `orders`; no audit change. **Not applied to live
`quickjunctiondb` yet (#34).**

### Tests

`tests/test_kitchen.py` (**14**): queue grouping, oldest-first, finished
orders hidden; query count flat; stamps set on PREPARING / READY and never
rewritten; a losing (stale) transition stamps nothing; average prep time,
prepared-today (yesterday excluded) and longest-waiting; empty stats; RBAC
(401 / 403 / staff 200 / admin 200); board shows items, quantities,
table/source, refresh — no customer name or email; kitchen buttons drive
the real workflow, audit, and return to the board; `return_to` allow-list
vs four hostile values; skipping a step is rejected and audited; customer
403 on kitchen actions; CSRF; cancelled orders leave the board.

**Non-vacuity:** removing the `preparing_at` stamp fails the timestamp test;
removing the status filter from the queue fails 2 tests. Restored.

**Results:** SQLite **679 passed, 7 skipped** (665 + 14), 24 warnings.
MySQL test DB **685 passed, 1 skipped** (#32), 18 warnings, 341 s. 0
failures. No existing assertion was weakened (one MySQL race test gained two
assertions).

### Security review

Kitchen route `require_role(STAFF, ADMIN)`; all state changes go through the
existing CSRF-protected, role-gated, allow-listed, atomic status route;
`return_to` is a fixed allow-list; no customer PII in the view; no `|safe`;
no new SQL outside the ORM.

---

## Milestone 15 — UI/UX overhaul ✅

Presentation layer only: **no backend logic, business rule, route guard or
schema changed** (no migration). Same stack — Flask templates, vendored
Bootstrap 5.3.3, one small stylesheet, no new JavaScript or dependency.
Baseline: SQLite **679 passed, 7 skipped**; MySQL test DB **685 passed, 1
skipped**.

### Design system (`app/static/css/app.css`)

- **Brand**: one terracotta accent (`#b4462b`, 5.4:1 on white — AA for
  text) wired into Bootstrap's own variables (`--bs-primary`, link colour,
  focus ring, `.btn-primary` / `.btn-outline-primary`), so existing templates
  follow it without edits. Dark ink navbar.
- **Components**: page header (`.qj-page-header`, `.qj-eyebrow`), KPI tile
  (`.qj-kpi` + accent/warn variants), section headers, table header styling
  and hover, rounded cards, customer welcome band (`.qj-hero`). All earlier
  classes kept.
- **Status badges** — one partial per vocabulary, each status with its own
  colour pair from Bootstrap 5.3's AA-contrast "subtle" palette, and the
  status **text** always rendered (colour is never the only signal):
  `_status_badge.html` (7 order statuses — SERVED now distinct from READY,
  uniqueness tested), `_table_status_badge.html`, new
  `_reservation_badge.html` (replacing three inline copies).
- Fixed a pre-existing mojibake in the stylesheet header.

### Navigation (`base.html`)

Role-based, and a display convenience only — every route still enforces
its role server-side (tested per role, including direct GETs):

| Role | Links |
| --- | --- |
| Anonymous | Menu · Cart · Sign in · Register |
| Customer | Dashboard · Menu · For you · My orders · Reservations · Cart · profile |
| Staff | Dashboard · Orders · Kitchen · Tables · Reservations · Inventory · profile |
| Admin | staff links + **Manage** ▾ (Sales reports · Payments & refunds · Menu & recipes · Users (staff accounts) · Settings · Audit log) |

Staff/admin no longer see the customer-only Cart / "My orders" / "For you".
The current section is marked `aria-current="page"` (sub-pages highlight
their section). Added a skip-to-content link and a `main` landmark; focus
rings extended to form controls.

### Dashboards (`/account/`, one per role)

Built by the new **`app/services/dashboard.py`** — composition only, every
figure from an existing service (sales, kitchen, tables, reservations,
inventory, orders, recommendations); no new query logic or money
arithmetic. Data scope follows RBAC:

- **Customer**: welcome band with quick actions, *current order* card,
  recent orders (with "can cancel"), top-3 "Picked for you" from the
  existing recommendation engine, upcoming reservations, tables free now.
  Own data only.
- **Staff**: kitchen counts by column, table status counts, today's
  reservations, low-stock list, today's order *counts*. **No money** —
  sales stay ADMIN-only; the dashboard does not widen that (asserted: no
  currency symbol on the staff dashboard).
- **Admin**: the staff view plus today's net sales, month net sales,
  collected today with paid/unpaid split, refunds this month, orders /
  cancelled / paid-in-advance today, pending staff accounts, and quick
  actions. KPIs link to their detail pages.

The old single `account.html` was replaced by `dashboard/customer.html`,
`dashboard/staff.html` and `dashboard/admin.html` (admin extends staff).

### New read-only admin views (`app/routes/admin_views.py`, ADMIN only, GET only)

- **`/admin/payments`** — latest 200 payments: order, table, time, method,
  amount, refunded (+ reason), recorded by, order status; totals taken /
  refunded. Refunds are still made on the order page (M11 route).
- **`/admin/audit`** — latest 200 audit events, filterable by event type via
  an **allow-list** (an unknown/hostile value falls back to "all" and never
  reaches SQL); metadata rendered as escaped text (XSS payload tested).

### Tests — 22 new (`tests/test_ui_overhaul.py`)

Anonymous / customer / staff / admin navigation shows exactly the permitted
links; staff are also refused the admin URLs directly (the menu list stays
viewable by staff, as since M03); `aria-current`; skip link + landmarks;
404 page renders the layout; customer dashboard own-data-only; staff
dashboard operational and money-free; admin dashboard sales figures (net
100.00 vs collected 113.00 with tax); payments page RBAC + refund display;
audit page RBAC, allow-list filter, hostile filter value, escaping; every
order status has a unique badge (7 cases); **crawl** — every link each role
is shown returns 200 (3 cases). No existing test changed: the pinned
strings ("Order queue", "2 pending", "Book a table", "Tables free right
now", "Upcoming reservations", no staff links for customers, no
recommendation links for staff/admin) were designed around.

**Results:** SQLite **701 passed, 7 skipped** (679 + 22), 24 warnings.
MySQL test DB **707 passed, 1 skipped** (#32), 18 warnings, 363 s. 0
failures. The existing template scan (`|safe` / autoescape) covers every new
template.

### Not done here

A visual review in a real browser (#38) — the rendering tests assert
content and RBAC, not appearance. Planned for the M16 demo audit.

---

## Milestone 16 — Final integration, security and demo audit ✅

No new features. Baseline: SQLite **701 passed, 7 skipped**; MySQL test DB
**707 passed, 1 skipped**.

### Live database brought current (closes #34)

`mysqldump --single-transaction` → `quickjunctiondb_pre_m16.sql` (exit 0,
29,074 bytes, completed, 13 tables; M10/M11 backups kept). `flask db
upgrade` applied `d7f1e3a9c2b4` → `e5b8c1d4f7a2` → `f3a6d9b2e8c5` with no
error; `flask db current` = **`f3a6d9b2e8c5 (head)`** = repository head.
`flask db check`: only the documented enum-CHECK false positive. Verified:
row counts unchanged (5 users, 2 orders, 18 menu items, 36 ingredients, 51
links, 17 audit rows); `pricing_settings` seeded 13.00 / 20.00; both old
orders backfilled discount 0 / tax 0 (formula CHECK holds); ingredients at 0
stock, recipe links at 0; every new CHECK and the stock idempotency key
present; all 31 audit events accepted (rolled-back probe).

### Data-integrity audit — live DB, 10 checks, 0 violations

Order total = subtotal − discount + tax; subtotal = Σ line totals; line =
unit snapshot × qty; payment = order total; no cancelled order holds
unrefunded money; stock = ledger sum; sale movements only on completed
orders; reservation slot flag ↔ status; dine-in ↔ table; cancellation
records complete. The same checks close the new end-to-end demo test.

### Security audit and fixes

- **Security headers (closes #7)** — `app/utils/headers.py`: CSP
  `default-src 'self'`, **`script-src 'self'` with no `'unsafe-inline'`**,
  `object-src 'none'`, `base-uri`/`form-action 'self'`,
  `frame-ancestors 'none'`; `X-Frame-Options: DENY`; `nosniff`;
  `Referrer-Policy: same-origin`; `Permissions-Policy`; HSTS only when cookies
  are Secure (production). To make the strict script policy possible, the
  only two inline handlers (submit-once button, inventory window select) were
  moved into `static/js/loading.js` as `data-submit-once` / `data-autosubmit`
  — progressive enhancement, no behaviour lost. Inline `style=""` stays
  allowed (styles cannot run code).
- **No caching of signed-in pages (closes #25)** — `Cache-Control: no-store`
  + `Vary: Cookie` on every page served to a signed-in user; public pages and
  static assets unaffected.
- **Whole-app route sweep** — `tests/test_final_audit.py` enumerates all 78
  route/method pairs from the URL map: anonymous callers reach only an
  explicit public allow-list (home, menu, cart, health, login, register);
  the 18 admin-only pairs refuse customers and staff; the 14 staff pairs
  refuse customers. Proven non-vacuous: removing the guard from
  `/admin/payments` and `/staff/kitchen` failed 4 tests; restored.
- Also asserted: headers on every response including 404s; no inline script
  in any template (so the CSP can never silently break a page); DEBUG off in
  testing/production.
- Reviewed and found sound (no change needed): Argon2id hashing, session
  revocation (M09), CSRF app-wide, ownership-in-query IDOR protection (404),
  server-side money everywhere, atomic/locked transitions for every race
  (orders, payments, refunds, discounts, stock, reservations), audit writer
  refusing secret keys, no `|safe`, ORM/bound SQL only.

### Performance

Query counts measured per page at 5 and 30 orders: **every page flat** (no
N+1) — dashboards 15, reports 7, staff orders 5, kitchen 5, payments 4,
tables/inventory 3, reservations 2, customer orders 1. One real waste fixed:
the admin dashboard built today's sales report twice; it now builds it once.

### Browser walkthrough (closes #38)

Run on a scratch SQLite DB (migrated from empty through all 11 revisions,
seeded with `scripts/seed_demo.py` + demo orders/stock) — never the live DB.
In Chrome: **customer** dashboard (hero, current order, status badges,
reservations, free tables) and a discounted order (349.00 − 34.90 + 40.83
tax = 354.93, paid); **staff** dashboard (kitchen counts, table statuses, low
stock, no money) and the kitchen screen, including a real "Start preparing"
that moved the card and returned to the board; **admin** dashboard (net
458.00 vs collected 517.54 with tax, paid in advance 354.93), sales report
and audit log (which faithfully recorded the session, including a refused
customer login on the admin portal). Console: **no CSP violations or JS
errors**.

### Tests — 9 new

- `tests/test_final_audit.py` (8): anonymous sweep, admin-only sweep ×2
  roles, staff sweep, security headers, no-store caching, no inline script,
  debug off.
- `tests/test_demo_flow.py` (1): the complete demo through real HTTP —
  admin settings/tables/stock/recipe → staff sign-up + approval → customer
  registers, browses, dine-in order (13 % tax) and cancels (table
  auto-released) → takeaway order → reservation (rival customer gets 404 on
  both) → kitchen (no customer name) → staff discount over the admin-set 15 %
  cap refused, 10 % applied → confirm / prepare / ready → customer cancel
  refused → card payment at the server total → completion deducts stock →
  staff refund refused, admin refund → report figures (gross, discounts, tax,
  refunds, net, collected, cancelled) → payments and audit pages → menu
  repricing and a tax change leave the order untouched → all integrity checks.

**Results:** SQLite **710 passed, 7 skipped** (701 + 9), 24 warnings. MySQL
test DB **716 passed, 1 skipped** (#32), 18 warnings, 348 s. 0 failures. No
existing test changed.

---

## Final state (end of M16)

### Milestones

M01–M09 foundation → auth/RBAC/audit → menu → cart/orders → staff workflow →
preferences + recommendations → local LLM explanations → UI polish → session
revocation; M07.x AI dataset/adapter iterations (V4 in production behind a
deterministic guard); fast-track M10 restaurant operations, cancellation,
tables, reservations, sales → M11 payments/refunds → M12 tax/discounts → M13
inventory → M14 kitchen → M15 UI overhaul → **M16 final audit**.

| Item | Value |
| --- | --- |
| Migration head | **`f3a6d9b2e8c5`** — repository and live `quickjunctiondb` |
| Tests | SQLite **710 passed, 7 skipped (MySQL-only races)**; MySQL test DB **716 passed, 1 skipped (#32)**; 0 failing |
| Database | MySQL 8.0.46 (live verified at every schema milestone); SQLite for tests |
| Security | Argon2id, server-side session revocation, CSRF, RBAC on every route (swept), ownership-in-query IDOR, CSP + anti-framing + no-store, audit log with secret-key refusal |
| Data integrity | DB CHECK/UNIQUE constraints for money formulas, statuses, stock ledger idempotency, reservation slots; 10 integrity checks pass on live data |

### Architecture (one line per layer)

Flask app factory + blueprints (routes parse/authorize) → services (all
business rules, money arithmetic in `pricing`/`payments`, atomic conditional
UPDATEs and row locks for every race) → SQLAlchemy models with CHECK/UNIQUE
backstops → MySQL; Jinja templates on vendored Bootstrap with one small
design layer; reporting and dashboards are pure reads composed from the
services — no duplicated sales or order data anywhere.

### Demo flow (≈ 10 minutes, `scripts/seed_demo.py` accounts, password `demo-password-1`)

1. **admin** → Dashboard (sales KPIs) → Manage ▸ Settings (tax 13 %, staff
   cap) → Menu & recipes ▸ *Recipe* on a dish → Inventory ▸ record a purchase.
2. **customer** → Menu → add to cart → Checkout (tax preview) → dine-in at a
   table → Dashboard shows the current order → cancel it (table goes to
   cleaning) → order again → Book a table.
3. **staff** → Kitchen → Confirm → Start preparing → Mark ready → order page
   → apply a discount (cap enforced) → record payment → Serve → Complete
   (stock deducted on the Inventory page).
4. **admin** → refund part of it → Sales reports (gross / discounts / tax /
   refunds / net / collected) → Payments & refunds → Audit log (every step
   above is there).

### Remaining known limitations (all documented above)

#3 cart discarded on login · #4 checkout idempotency by cart clearing ·
#5 in-process rate limiter · #8 no audit retention job · #12/#39 unpaginated
lists · #13 `env.py` deprecation warnings · #14–#18 recommendation-engine
limits · #20a/#21–#24/#27 local-LLM limits · #26a logout revokes all devices ·
#28 no production deployment config · #29 older tests not audited for the
identity-cache weakness · #32 full downgrade-to-base fails on MySQL (pre-M10
migrations) · #35 stock checked not reserved · #36 no ingredient costs ·
#37 no kitchen notes. Plus: `.env` connects as MySQL `root` — the app should
use its own least-privilege account (`docs/MYSQL_SETUP_HANDOFF.md` §5).

### Next steps (if the project continues)

Least-privilege MySQL account and a production deployment config (#28);
pagination on the long lists (#12/#39); optional kitchen notes (#37);
cleaning up #32 and #13; ingredient costs if profit reporting is wanted
(#36).

---

# Final UI/UX Transformation

Presentation layer only. **No model, migration, business rule, route,
guard, payment/refund/inventory/order/reservation logic or security control
changed.** Two small presentation-side additions: `app/services/dashboard.py`
also passes a 7-day `build_report(...)` to the admin dashboard (the existing
report service — no new query logic) for its charts, and
`app/utils/imagery.py` picks a decorative photo per dish.
Baseline: SQLite **710 passed, 7 skipped**; MySQL test DB **716 passed, 1 skipped**.

## Design system (`app/static/css/app.css`, one sectioned stylesheet)

- **Palette** (tokens on `:root`, redefined for dark): charcoal ink
  `#1d1a17` on warm cream `#f6f1e9`, soft surface `#fffcf7`, terracotta brand
  `#b4462b` (AA on white), muted gold `#c28a2c` (text variant `#87590f` for
  AA on cream), sage `#3f7a5a` for success, muted red for destructive.
  Bootstrap's own variables point at the tokens, so every existing utility
  follows the theme.
- **Typography**: Fraunces (display: headings, hero, KPI numbers) + Inter
  (UI, tables, forms). Both OFL, vendored as variable `woff2` (84 KB total),
  with system fallbacks.
- **Icons**: Bootstrap Icons 1.11.3 (MIT), vendored — one icon set everywhere.
- **Glass** only where it has a job: top navigation, hero service strip, menu
  toolbar, reservation search panel, ops top bar. Cards are solid surfaces.
- **Components**: page header; KPI tile (icon, label, value, note — the value
  is sized to its tile with container queries so amounts never clip);
  universal status badge (`qj-status`: icon + text, never colour alone) for
  orders, tables, reservations, payments (**new `_payment_badge.html`**: Paid /
  Unpaid / Partially refunded / Fully refunded) and stock; order progress
  stepper; empty states (icon, sentence, next action); receipt-style totals;
  segmented control; toasts; confirmation modal; server-rendered bar charts
  with tooltips and screen-reader text; meters; stacked distribution bar.
- **Buttons**: primary, secondary, success, destructive, ghost, glass — one
  radius, one hover behaviour.
- **Brand**: "Q" mark + stacked QUICK / JUNCTION wordmark (navbar, sidebar,
  footer) and an SVG favicon.
- **Dark mode**: Bootstrap 5.3 `data-bs-theme`; follows the system preference;
  the toggle is remembered in `localStorage` (`static/js/theme.js` runs before
  first paint, so there is no flash).

## Nepali currency format

The `money` filter renders Nepali style — **`Rs. 1,23,456.78`** (South Asian
lakh grouping, non-breaking space so an amount never wraps) instead of
`₹123456.78`. Presentation only: still pure `Decimal`, still quantised to two
places. Tests that pinned four-digit amounts were updated to the grouped form
(`1,540.00`, `1,017.00`, `1,305.15`, `1,234.00`); the money-format test gained
lakh and crore cases. The underlying values are unchanged.

## Layout

- **Guests and customers**: sticky glass top navigation (transparent over hero
  photos) and a full footer.
- **Staff and admin**: dark sidebar (Overview / Service / Business / Manage
  groups, icons, active state, user box, logout) that becomes an off-canvas
  drawer below 992 px, plus a slim glass top bar with context, theme toggle and
  profile. Same links per role as M15 (the nav tests are unchanged).

## Customer experience

Home: full-bleed restaurant hero with a glass service strip, value props, dish
cards and a reservation call-to-action band. Menu: photo hero, sticky glass
toolbar with **live dish search** (client-side filter of what is on the page)
and category pills, photo food cards (category tag, veg/non-veg mark with
text, cuisine, spice, price, quantity + Add). Dish detail: large photo, fact
tiles, order panel. Dashboard: time-of-day greeting, quick-action tiles, a dark
"current order" spotlight with progress stepper, photo recommendation cards,
reservation tickets and free tables. Cart with dish thumbnails; checkout;
order detail (stepper, receipt totals, payment badge, cancel in a separated
danger zone with confirmation). Reservations: photo hero, glass search panel,
**visual table picker** (radio cards with seat dots — one form posting exactly
the fields the old per-table buttons posted; the server still re-checks),
ticket-style history, photo detail card. Sign in / register: split screen
with photography.

## Staff experience

Dashboard: greeting, five KPIs (active orders, occupied tables, reservations,
low stock, orders today), kitchen columns, table distribution bar, today's
reservations, low-stock meters — still **no money** for staff. Kitchen
display: large tickets per lane with an age badge; 15+ min is **warm**, 30+
min **late** (text label as well as colour); large one-tap buttons. Tables:
floor grid with a status stripe, seat dots, the active order and a legend.
Inventory: KPIs (tracked, low, out of stock, used recently), stock-vs-minimum
meters, row tints, status badges (zero stock now reads "out of stock"). Order
queue and order detail with payment badges, stepper and a separated refund
zone.

## Admin experience

Admin dashboard: sales KPIs, a **7-day revenue chart**, **order activity by
hour**, sales by order type, table occupancy and management shortcuts.
**Sales report redesigned**: range segmented control (Today / This week /
This month / Last month) plus a collapsible custom-range and monthly-statement
panel; a dark headline with net sales, average order, today/month and a
**gross → discounts → refunds → net breakdown bar**; KPI rows; net sales per
day chart; ranked order-type mix; revenue-by-hour chart; ranked sales by
table; tables now; and the full daily statement table with a sticky header.
Payments page with payment badges.

## Imagery

23 Unsplash photos (Unsplash License), fetched once and re-encoded to WebP
(cards 720 px, 20–130 KB; scenes ≤1600 px, ≤250 KB; 2.2 MB on disk in total —
a page only loads what it shows, and cards lazy-load with fixed dimensions to
avoid layout shift). They are **vendored under `app/static/img/`, not
hotlinked**, so the CSP stays `img-src 'self'` and the site still works
offline. One mapping lives in `app/utils/imagery.py` (dish keyword → cuisine →
fallback; word-start matching so "steak" never matches "tea"); photo ids are
in `app/static/img/CREDITS.md`. Photos are decorative (`alt=""`); dish names
carry the meaning.

## Interaction

`static/js/app.js` (about 150 lines, progressive enhancement): theme toggle;
toast auto-dismiss (flash messages are rendered server-side as toasts, so
they still read without JS); a **confirmation modal for destructive forms**
(`form[data-confirm]`: customer cancel, reservation cancel, clear cart,
staff/admin cancel, refund) that re-submits with the same submitter, so the
request is identical; the menu live filter. `loading.js` is unchanged. Motion
is CSS only (150–600 ms) and is disabled under `prefers-reduced-motion`.

## Accessibility

Skip link, landmarks, `aria-current` on navigation, `aria-current="step"` on
the stepper, visible focus rings everywhere (cards too, via
`:has(:focus-visible)`), a labelled search field, charts that expose each
value as text, status never by colour alone, and AA contrast verified (below).

## Security preserved

CSP unchanged (`script-src 'self'`, `img-src 'self' data:`, `font-src 'self'`)
— nothing external is loaded. No inline script, no `on*=` handler and no
`|safe` (the existing template scan still passes). CSRF tokens on every form,
RBAC, route sweep and no-store caching are unchanged. The staff dashboard
still shows no currency.

## Tests

Six new tests in `tests/test_final_ui.py` (vendored assets served; every image
the helper can choose exists and is under 300 KB; CSP still self-only; menu
shows photos and Nepali prices with no `₹`; destructive forms carry a
confirmation; sidebar shell only for staff/admin) plus two new money-format
cases. Changed assertions (presentation only, behaviour identical): the four
grouped amounts above, and `"Welcome, alice"` → the time-of-day greeting
(`", <em>alice</em>."`).

**Results:** SQLite **718 passed, 7 skipped, 0 failed** (725 collected).
MySQL test DB (`quickjunction_test`): **724 passed, 1 skipped (#32), 0 failed (725 collected)**.

## Browser verification (scratch SQLite DB — never the live `quickjunctiondb`)

Migrated from empty, seeded with `scripts/seed_demo.py` plus demo orders,
payments, a refund, stock and reservations. In Chrome:

- **Customer**: sign in → dashboard → menu (search "vegan" → 7 dishes) → Add →
  cart (toast) → clear-cart dialog (kept) → checkout → order placed → order
  detail → book a table (visual picker, T03) → reservation confirmed → cancel
  order #9 through the confirmation dialog.
- **Staff**: dashboard → kitchen → *Start preparing* on #5 (moved lanes) →
  tables → inventory.
- **Admin**: dashboard → sales reports (week and month) → order #1 → refund
  Rs. 50 through the confirmation dialog → payments (partially refunded
  badge) → settings, audit, menu and staff pages.
- **Automated contrast audit** of all rendered text (WCAG ratio below 3
  flagged) on every customer, public, staff and admin page in **light and
  dark**; the checker was proven with an injected low-contrast probe. Found
  and fixed: the desktop sidebar rendered transparent (Bootstrap
  `offcanvas-lg`) — light text on a light background; the gold wordmark on
  cream (2.7:1); dish tags and one kitchen lane label in dark mode; white on
  sage button in dark mode. Re-run: **0 findings**.
- **Clipping/overflow audit** at 1440 / 1280 / 1024 / 768 / 390 px: found and
  fixed clipped KPI amounts on the sales report and payments header, chart
  tooltips widening the page, a no-wrap payment line and the report headline
  at 1024 px. Re-run: **0 page overflow, 0 clipped values**.
- Console: **0 JavaScript errors, 0 CSP violations**; the theme preference
  persists.

## Known limitations

- "Popular menu items" and "recent activity" are not on the admin dashboard:
  no existing service provides them, and new queries are out of scope for a
  presentation pass (the audit log page covers activity).
- Menu search filters the items already on the page (the whole menu or one
  category); it is not a server-side search.
- Photos are matched by keyword, so a new dish may get a generic plate photo
  until a keyword is added in `app/utils/imagery.py`.
- The test browser window could not be resized; small viewports were checked
  by rendering pages in a fixed-width same-origin frame (390 / 768 / 1024 px),
  not on physical devices.

> **Quick Junction feature development and UI development are complete. Project is frozen for final documentation/demo/presentation.**


---

# Windows Setup Automation (fresh-machine installation)

Setup tooling only: **no application code, model, migration or route changed.** The
goal is that a new Windows 11 PC goes: install Python + MySQL (guide) → copy/clone →
run `setup_quick_junction.bat` → fresh `quick_junction` database with the dedicated
`qj_user` account → full migration chain → verified → ready to run.

## Facts verified from the repository before writing anything

| Question | Answer (source) |
| --- | --- |
| Python | **3.10 or 3.11** — scikit-learn 1.7.2 and scipy 1.15.3 require >= 3.10; numpy 1.24.3 has no wheels for 3.12+ (`requirements.txt`, package metadata) |
| MySQL | 8.0, tested on **8.0.46** (the final 8.0 release; 8.0 reached end of life April 2026). 8.4 LTS **not tested** |
| Driver | **PyMySQL 1.2** (`mysql+pymysql://`). A brand-new `caching_sha2_password` account connected through PyMySQL without the `cryptography` package (probe account created and dropped) — no dependency change needed |
| Required variables | `SECRET_KEY`, `DATABASE_URL` (`BaseConfig.validate`); `.env` is loaded with `load_dotenv`, which does not override variables already set |
| Database / account | `quick_junction` / `qj_user` (`.env.example`); root is warned about in development and refused in production (`database_uses_root`) |
| Schema from empty | yes — 11 revisions, single head **`f3a6d9b2e8c5`**; `d7f1e3a9c2b4` seeds `pricing_settings` |
| Seed data | optional (`scripts/seed_demo.py`, idempotent, refuses production) |
| First admin | no admin registration and no admin-creation command: demo seed (development) or promote a registered user with SQL |
| Folders | none to create — `logs/` is created by `configure_logging`; no upload directory exists |
| Other services | none; the local LLM is optional and development mode warms it up, so all database steps run with `LLM_WARMUP=false` |

## Files created

- **`setup_quick_junction.bat`** (root) — checks Windows, Python 3.11/3.10, MySQL; creates
  `.venv`; installs `requirements.txt`; runs the database setup; prints the start
  command. Does not launch the app; never deletes data.
- **`scripts/setup_database.bat`** — database part only (non-destructive).
- **`scripts/reset_database.bat`** — **destructive**, requires typing
  `RESET QUICK JUNCTION`; drops/recreates only the Quick Junction database.
- **`scripts/find_mysql.bat`** — shared detection: PATH, `%ProgramFiles%\MySQL\MySQL Server *`,
  the `MySQL*` Windows service, or a path the user types.
- **`scripts/db_setup.py`** — the logic (`setup` / `verify` / `reset`): admin login via
  PyMySQL (`getpass`, never printed or saved); `CREATE DATABASE` only if missing
  (utf8mb4); `qj_user` at `127.0.0.1` and `localhost` with **SELECT, INSERT, UPDATE,
  DELETE, CREATE, ALTER, DROP, INDEX, REFERENCES on that database only** (not `ALL`, no
  global grants); random 32-character password written only to `.env`; `flask db upgrade`;
  checks revision = repository head, all 14 model tables InnoDB/utf8mb4, foreign keys,
  CHECK constraints, the seeded pricing row; starts the app and requests `/health` and
  `/menu`; optional demo data. Stops at the first failure with a hint.
- **`docs/DATABASE_SETUP_GUIDE.md`** — 20-section beginner guide (Python and MySQL 8.4 /
  8.0 installer choices marked REQUIRED/OPTIONAL/NOT REQUIRED, `.env`, migrations,
  verification, first admin, 14 troubleshooting items, checklist, architecture, security,
  backup/restore, development vs production).
- **`.gitattributes`** — `*.bat text eol=crlf`, so batch files keep CRLF on checkout.

README: short "Quick Setup on Windows" section; also corrected two stale lines (head
`38297b707b89` → `f3a6d9b2e8c5`, "221 tests" → 725) and a corrupted `.venv\Scripts\activate`
line (a control character had replaced `\a`).

## Testing actually performed (2026-09-30, this machine)

Environment: Windows 11, **Python 3.10.11**, **MySQL 8.0.46** (service MySQL80). A fresh
copy of the repository (tracked and new files only — no `.env`, `.venv`, `models/`) was
made in a scratch folder. To avoid touching anything real, the database and account names
were overridden to **`qj_setup_test` / `qj_setup_user`** (`QJ_DB_NAME` / `QJ_DB_USER`);
the MySQL administrator password was supplied through `QJ_MYSQL_ADMIN_PASSWORD` so the run
could be automated.

| Test | Result |
| --- | --- |
| `setup_quick_junction.bat` on the fresh copy | **passed**: .venv created, requirements installed, database + both account hosts created, `.env` created, **11 migrations applied as the least-privilege account**, head `f3a6d9b2e8c5` verified, 14 tables InnoDB/utf8mb4, 19 FKs, 37 CHECKs, pricing row, smoke test, demo data |
| Re-run via `scripts/setup_database.bat` | **passed**: database kept, 0 migrations applied, `.env` byte-identical |
| Real server from the fresh `.env` (no overrides) | `/health`, `/menu` 200; admin sign-in over HTTP with CSRF; dashboard, reports, audit, kitchen 200; audit log recorded the sign-in; no root warning |
| `reset_database.bat`, wrong phrase | refused, nothing deleted (exit 1) |
| `reset_database.bat`, `RESET QUICK JUNCTION` | dropped and rebuilt only `qj_setup_test`, 11 migrations, verified |
| Wrong admin password / unreachable port | clean stop with a hint (exit 1) |
| `db_setup.py verify` | passed |
| Password leak check | generated application password absent from all captured output |
| pytest in the fresh copy | 725 collected: **713 passed, 12 skipped, 0 failed** (7 MySQL-only + 5 that need `models/`) |
| pytest in the main repository | **718 passed, 7 skipped, 0 failed** |
| Live `quickjunctiondb` | row counts, max audit id and head `f3a6d9b2e8c5` **identical** before and after |
| Clean-up | `qj_setup_test` and `qj_setup_user` dropped; server back to its original databases and accounts |

## Known setup limitations

- Tested on this development machine with a fresh copy of the project, **not** on a
  separate, newly installed Windows PC; MySQL 8.4 LTS was not tested.
- The interactive prompts (administrator username, hidden `getpass` password) were not
  exercised by the automated runs, which used the environment-variable path; the reset
  phrase prompt was exercised through standard input.
- The script cannot install Python or MySQL; those are manual steps (guide sections 3–4).
- `qj_user` also runs migrations, so it holds schema privileges on its database; a
  separate migration account is recommended for production (guide section 18).
- No admin-creation command exists; the first admin comes from demo data or SQL.
- The older `setup.bat` / `setup.ps1` (winget installs, `GRANT ALL`, launches the app)
  are still in the repository; `setup_quick_junction.bat` is the documented path.

---

# M4 — Account Security & Staff Onboarding ✅

Branch `feat/m4-account-security` (from `9787947`, M3). Date: 2026-10-08.
Security detail: [`docs/SECURITY.md` §20](SECURITY.md).

## Implementation

| Feature | Where | Behaviour |
| --- | --- | --- |
| Password change | `GET/POST /account/password` → `accounts.change_password` | Any signed-in role. Verifies the current password (Argon2id), applies the existing policy, requires confirmation and a different password, stores an Argon2id hash. Bumps `session_version` and re-stamps the current session, so every *other* session ends. Wrong current password: per-account limiter (5 per 15 min, then 429) plus a failed `password_changed` audit row |
| Admin-issued reset | `POST /admin/accounts/<id>/reset` → `accounts.issue_password_reset` | ADMIN only; not allowed on the admin's own account or a deactivated one. Issues a one-time code (shown once) and ends the target's sessions immediately. The account holder sets the new password at `/account/setup`; the admin never chooses or sees it |
| Staff invitation | `GET/POST /admin/accounts/invite` → `accounts.invite_staff` | ADMIN enters username + email only; role fixed to STAFF in the service. Account created inactive, with a hash of discarded random bits. Code shown once |
| Code redemption | `GET/POST /account/setup` → `accounts.redeem_code` | Public, CSRF-protected, refused while signed in. Validates the new password first, then consumes the code with a conditional UPDATE (single use under concurrency), sets the password, bumps `session_version`, voids the account's other codes; an invitation also activates the account |
| Account management | `GET /admin/accounts[?role=…]`, `POST …/<id>/deactivate`, `POST …/<id>/activate` | ADMIN only. Lists every account (CUSTOMER, STAFF, ADMIN) with status (Active / Invited / Deactivated / Pending approval). Deactivation bumps `session_version` and voids open codes. No self-deactivation; the last active admin cannot be deactivated (all admin rows locked `FOR UPDATE` in id order) |
| Public staff sign-up removed | `app/routes/auth.py`, `register_user` | `/register/staff` → 404; `register_user` can only create CUSTOMER |

One-time codes (`account_tokens`): `secrets.token_urlsafe(32)` (256 bits),
stored as SHA-256 hex only, `expires_at` from `STAFF_INVITE_TTL_HOURS` (72) /
`PASSWORD_RESET_TTL_HOURS` (24), `used_at` set on redemption, supersession or
deactivation. Codes travel only in POST bodies and in the one response that
shows them: never in a URL, flash message, log line or audit row.

## Security decisions

1. **Revocation uses the existing `session_version` counter**, not a new
   session table. `get_current_user` already compares it on every request
   and rejects `is_active=False`; M4 bumps it on password change, reset
   issue, code redemption and deactivation. Reactivating does not revive old
   cookies or voided codes.
2. **Reset = code, not a temporary password.** No weak/default password
   path exists; the admin never knows the user's password.
3. **Reset ends sessions at issue time** (suspected compromise) but does not
   lock the old password until redemption, so a mistaken reset cannot lock a
   user out. Deactivate for immediate lockout.
4. **Unkeyed SHA-256 for codes** (not Argon2): codes are 256 random bits, so
   there is nothing to brute-force, and the digest gives an indexed lookup.
5. **One generic rejection message** for unknown/used/expired/voided codes.
6. **No role, status or user id read from any form**; subjects come from
   the URL and are re-fetched; services re-check `actor.role == ADMIN`.
7. **Atomicity (M2) kept:** each change and its audit row go through
   `commit_with`; failures/rejections are independent `commit=True` rows.

## Schema / migration

`e8b4d2a6c913` (revises `a7c2e9d4b1f3`), hand-written like its
predecessors: creates `account_tokens` (FK `user_id` RESTRICT, FK
`created_by_id` SET NULL, unique `token_hash`, CHECK on `purpose`, index on
`(user_id, purpose)`) and widens `ck_audit_logs_event_type` by 8 events.
Downgrade deletes M4-type audit rows, restores the old CHECK and drops the
table (`drop_table` alone — known issue #32). Head: **`e8b4d2a6c913`**
(13 linear revisions, single head).

Verified: upgrade → downgrade (to `a7c2e9d4b1f3`) → upgrade on a scratch SQLite file and on a freshly recreated MySQL 8.0.46 `quickjunction_test` database; `flask db heads` shows the single head `e8b4d2a6c913`. The live `quickjunctiondb` was not touched and still needs `flask db upgrade`.

## Tests

- `tests/test_m4_account_security.py` — **59 tests**: password change (each
  role, other sessions ended, wrong current password, rate limit, six invalid
  new passwords, login required, plaintext never in responses/logs/DB);
  invitations (create + complete, role-escalation attempt, invalid/duplicate
  input, staff/customer/anonymous denied, `/register/staff` gone, code
  randomness and hash-only storage, single use, expiry, unknown codes, a bad
  password does not burn the code, supersession, signed-in users refused);
  resets (full flow, code never flashed or redirected, session revocation,
  non-admins/anonymous denied, self/unknown/deactivated refused, re-issue
  voids the old code); account management (admin-only list, deactivation ends
  sessions and blocks login, reactivation does not revive sessions/codes,
  deactivated invitation unusable, non-admins denied, POST-only and no role
  field, no self-deactivation, last-admin rule in the service and over HTTP);
  audit (rollback when the audit write fails — management, redemption,
  password change; no secrets in any audit row; purpose CHECK enforced).
- `tests/test_mysql_concurrency.py` — **2 new MySQL races**:
  `test_one_time_code_redeemed_concurrently_exactly_once`,
  `test_two_admins_deactivating_each_other_leave_one_admin`. CI's guard now
  expects 11.
- Updated for the removal of public staff sign-up: `test_staff_approval.py`
  (pending staff are created directly), `test_demo_flow.py`,
  `test_final_audit.py`, `test_foundation.py`, `test_create_admin.py`.

| Run | Result |
| --- | --- |
| Collected | **922** (861 after M3 + 59 + 2) |
| Targeted (`test_m4_account_security.py`) | **59 passed** |
| SQLite, full suite | **911 passed, 11 skipped, 0 failed** (11 = MySQL-only concurrency tests) |
| MySQL 8.0.46, full suite (`quickjunction_test` on the local server) | **921 passed, 1 skipped, 0 failed** (skip = known issue #32) |
| MySQL concurrency (`tests/test_mysql_concurrency.py`) | **11 of 11 executed and passed**, stable over 5 consecutive runs |

## Known limitations

- No email delivery; the admin hands the code over in person or by phone.
- `/account/setup` has no dedicated rate limit (guessing is infeasible, but
  rejected attempts add audit rows) — part of the shared-limiter item (S1).
- No "resend invitation": for an expired one, Activate then Reset password.
- No search box on `/admin/accounts` (role filter only); the list is
  unpaginated (as with known issues #12/#39).
- Admins cannot be promoted, demoted or created from the web (by design;
  `flask create-admin` only). No role-change feature for any account.
- The login limiter is still the in-process dict (per worker).

## Remaining risks

- A code shown on screen can be seen or copied by anyone who sees the
  admin's page, until it is redeemed or expires.
- Pre-M4 pending staff still go through the old approval screen; that path
  stays until those accounts are gone.

## Files changed

Added: `app/models/account_token.py`, `app/services/accounts.py`,
`app/routes/admin_accounts.py`, `app/templates/account/password.html`,
`app/templates/account/setup.html`, `app/templates/admin/accounts.html`,
`app/templates/admin/account_invite.html`,
`app/templates/admin/account_code.html`,
`migrations/versions/e8b4d2a6c913_add_account_tokens.py`,
`tests/test_m4_account_security.py`.

Modified: `app/models/__init__.py`, `app/models/audit_log.py`,
`app/routes/__init__.py`, `app/routes/account.py`, `app/routes/auth.py`,
`app/routes/forms.py`, `app/services/auth.py`, `app/templates/base.html`,
`app/templates/login.html`, `app/templates/register.html`, `config.py`,
`.github/workflows/ci.yml`, the five test files above,
`tests/test_mysql_concurrency.py`, `docs/PROJECT_PROGRESS.md`,
`docs/SECURITY.md`, `docs/STATUS.md`, `docs/PRODUCTION_READINESS.md`,
`CHANGELOG.md`.

---

# M5 — Menu & Restaurant Foundation ✅

Branch `feat/m5-menu-restaurant-foundation` (from `2927925`, M4 merged).
Date: 2026-10-08. Security detail: [`docs/SECURITY.md` §21](SECURITY.md).

Purpose: the data and operational foundation for M6 (customer design
system), M7 (restaurant-owned assets) and M8 (customer identity), without
building any of them. Still one restaurant per installation.

## Implementation

| Capability | Where | Behaviour |
| --- | --- | --- |
| Restaurant profile | `RestaurantProfile` (`restaurant_profile`), `app/services/restaurant.py`, `GET/POST /admin/settings/restaurant` | One row (id 1, DB CHECK): name, tagline, address, phone, email, default menu language. `get_restaurant()` reads it once per request (cached on `g`) and falls back to the same values the migration creates if the row is missing or unreadable, so every page can name the restaurant. ADMIN-only edit; the changed fields are audited old -> new (`restaurant_profile_changed`) in the same transaction |
| Restaurant vs software | `base.html` and the customer page titles | Customer shell: brand, `<title>`, sign-in page and footer use the profile ("© *name* · Powered by Quick Junction"; tagline and contact details replace the fixed marketing sentence). Operations shell, ops page titles, account pages and "Calculated by Quick Junction" keep the software name |
| Display order | `categories.sort_order`, `menu_items.sort_order` (0–10000, default 0) | Categories: sort_order, name, id. Items: category order, then item sort_order, name, id. Used by the public menu, home preview, staff order entry, `/staff/menu` and the admin lists. Set as a number on the admin forms |
| Bilingual menu | `CategoryTranslation`, `MenuItemTranslation`; `app/utils/locale.py::localized` | Per-locale name/description, one per (entity, locale). The existing columns stay canonical. `localized(entity)`: the current locale's translation if present, else canonical; a translation without a description keeps the canonical description. Admins enter Nepali on the existing category/item forms; a blank Nepali name removes it |
| Locale | `app/utils/locale.py`, `POST /locale` | `en`/`ne` only. Session, then `Accept-Language` (`ne-NP` → `ne`), then the restaurant default, then `en`. A valid `?lang=` sets the session. The switcher (customer shell) posts to `/locale` with the current path; `next` must be local. `<html lang>` follows the locale in the customer shell, always `en` in the operations shell. The choice survives sign-in/out |
| Nepali font | `static/fonts/noto-sans-devanagari-devanagari-wght-normal.woff2` (Fontsource 5.3.0, OFL) | Added after Inter/Fraunces in both stacks with a Devanagari `unicode-range`: only used for Devanagari glyphs and only downloaded on pages that contain them. No CDN; CSP unchanged |
| Sold-out control | `GET /staff/menu`, `POST /staff/menu/<id>/availability`; `menu.set_availability` | STAFF and ADMIN. Explicit target state (`available=1|0`), one conditional UPDATE of `is_available` only, audited as `menu_item_availability_changed` with `"source": "staff_menu"`. Sidebar: "Menu availability" in the Service group. The admin edit form stays ADMIN-only and no longer writes `is_available` at all (see the fix below) |
| One public-menu rule | `menu.public_menu_query` | Available item in an active category; used by the menu, `cart.get_available_menu_item` (and checkout) and recommendations. The two copies are gone |

Not changed: order snapshots, kitchen, inventory, recommendation corpus,
local LLM input (all canonical text); cart, checkout, order history and
recommendation pages show canonical names.

## Decisions and adjustments made while implementing

1. **Staff sold-out page is `/staff/menu`, not a button on `/admin/menu`.**
   The existing test contract says staff never see an `/admin/...` link; a
   staff-namespace page keeps it.
2. **Explicit state, not a toggle**, so duplicate or concurrent clicks
   converge instead of flipping back and forth.
3. **`?lang=` and `POST /locale` both exist.** `?lang=` gives shareable
   links; the visible switcher is a CSRF-protected POST.
4. **The switcher returns to the path without its query string.** Echoing
   the query string put attacker-chosen text into the page (caught by the
   existing `test_17` price-spoofing test); the cost is that a category
   filter is dropped when switching language.
5. **`restaurant_profile.id` is not AUTO_INCREMENT.** MySQL 8 refuses a
   CHECK constraint on an AUTO_INCREMENT column (error 3818). This was
   caught only by the MySQL run.
6. **SQLite batch rebuilds run with foreign keys off** in `c2d5f8a1b3e6`:
   rebuilding `categories`/`menu_items` otherwise fails on SQLite once rows
   reference them. MySQL alters in place.
7. **Translation edits touch only the locales submitted.** A Nepali-only
   form never deletes an English translation, and a POST without the Nepali
   fields leaves translations alone.
8. **Audit event added:** `restaurant_profile_changed` (no existing event
   fits). Availability reuses `menu_item_availability_changed`.
9. **No `hours` field.** The final brief dropped opening hours ("no
   scheduling yet"); add it with the reservation-slot work.

## Schema / migrations

| Revision | Content |
| --- | --- |
| `b1c4e7f9a2d5` (revises `e8b4d2a6c913`) | `restaurant_profile` (CHECK `id = 1`, CHECK default_locale, FK `updated_by_id` SET NULL), one row created: name "Quick Junction" (the pre-M5 name), `en`, no tagline/address/phone/email; audit CHECK + `restaurant_profile_changed` |
| `c2d5f8a1b3e6` (revises `b1c4e7f9a2d5`) | `categories.sort_order`, `menu_items.sort_order` (NOT NULL DEFAULT 0, CHECK 0–10000); `category_translations`, `menu_item_translations` (UNIQUE (entity, locale), CHECK locale, FK CASCADE) |

Head: **`c2d5f8a1b3e6`** (15 linear revisions, single head). Verified:
upgrade → downgrade to `e8b4d2a6c913` → upgrade on a scratch SQLite file
(CLI) and inside `tests/test_m5_migration.py` on SQLite and on MySQL 8.0.46,
with existing menu rows that survive the downgrade; also by CLI (`flask db upgrade` / `downgrade e8b4d2a6c913` / `upgrade`) on a freshly recreated MySQL `quickjunction_test` (seed row present, translation columns `utf8mb4`). The live
`quickjunctiondb` was not touched.

## Tests

- `tests/test_m5_catalog.py` — **108 tests**:
  - **profile:** fallback, per-request cache, singleton and locale CHECKs,
    admin update and audit metadata, no-op save writes nothing, row created
    when missing, staff/customer/anonymous refused, service refuses
    non-admins, posted id ignored, six invalid inputs, rollback when the
    audit write fails, CSRF, customer vs operations branding, escaping;
  - **ordering:** public and management order, tie-break by id, default 0,
    rendered order, service and DB range checks, admin forms;
  - **translations:** ne/en/fallbacks, description fallback, categories,
    uniqueness, unsupported locale (DB and service), FK, cascade, Devanagari
    insert/read/update, admin enter/edit/keep/clear, other locales left
    alone, description-without-name refused, category form, escaping;
  - **locale:** default, restaurant default, four `Accept-Language` cases,
    `?lang=` persistence, five invalid values never reflected, switcher
    redirect, eight off-site `next` values, unsupported locales, CSRF and
    GET, switcher placement, operations shell stays `en`, survives
    sign-in/out, Nepali menu and detail page, font served and declared;
  - **availability:** staff and admin both directions with audit,
    customer/anonymous refused, GET 405, CSRF, invalid state, 404, nothing
    else changes, admin form still refused to staff, no duplicate audit,
    service refuses customers, rollback on audit failure, staff nav link;
  - **public-menu rule:** sold-out item off the menu, cart and checkout;
    inactive category hidden everywhere;
  - **canonical text:** snapshot unchanged by later translation edits and
    by ordering in Nepali; kitchen and TF-IDF document have no Nepali;
  - **queries:** `/menu` in Nepali issues the same number of queries for
    6 or 30 items.
- `tests/test_m5_migration.py` — 1 test (above).
- `tests/test_mysql_concurrency.py` —
  `test_two_staff_marking_one_dish_sold_out_change_it_once` (15 rounds).
  CI's guard now expects 12.
- Contract updates to existing tests: `test_final_audit.py` (`/locale` is a
  new public endpoint; `staff_menu.` added to the staff-only sweep, which
  also proves customers are refused), `test_foundation.py` (three new
  tables). No existing assertion was removed or weakened.

| Run | Result |
| --- | --- |
| Collected | **1032** (922 after M4 + 108 + 1 + 1) |
| M5 targeted (`test_m5_catalog.py`, `test_m5_migration.py`) | **109 passed** (SQLite and MySQL) |
| SQLite, full suite | **1020 passed, 12 skipped, 0 failed** (12 = MySQL-only concurrency tests) |
| MySQL 8.0.46, full suite (`quickjunction_test`) | **1031 passed, 1 skipped, 0 failed** (skip = known issue #32) |
| MySQL concurrency (`tests/test_mysql_concurrency.py`) | **12 of 12 executed and passed**, stable over 5 consecutive runs |

## Review fixes (before merge)

1. **Production-safe profile row.** `b1c4e7f9a2d5` no longer seeds
   "Quick Junction Demo Restaurant". On a real installation `flask db
   upgrade` creates exactly one row: `id = 1`, `name = "Quick Junction"`,
   `default_locale = "en"`, and `tagline`, `address`, `phone`, `email` all
   NULL. "Quick Junction" is what every customer page already showed before
   M5, so the upgrade changes nothing customers see and invents no
   restaurant; the footer omits "Powered by Quick Junction" while the name is
   still the software's own, and shows no contact lines. The code fallback
   (`DEFAULT_RESTAURANT_NAME`, used when the row is missing, e.g. in
   `create_all()` tests) is the same value, so behaviour is deterministic.
   The admin sets the real details at **Restaurant**. The single-row CHECK
   is unchanged. (The migration was edited in place: it has never been
   applied to the live database or merged.)
2. **Stale admin edits can no longer restore availability.**
   `update_menu_item` never writes `is_available`; the admin edit form no
   longer has the checkbox (it shows the current state and links to Menu
   availability) and records `menu_item_updated` only. Availability changes
   only through `set_availability` (`/staff/menu`, STAFF and ADMIN). The
   create form keeps the checkbox for a new item's initial state.
   `test_stale_admin_edit_cannot_undo_a_sold_out_change` walks the exact
   sequence (available → admin opens edit → staff marks sold out → admin
   submits the old form with "Available" ticked → still sold out, price edit
   saved); with the old code it fails. `test_menu.py::test_22` now expects
   the availability event from the dedicated control instead of the edit
   form.

## Known limitations

- Only menu content is bilingual; page chrome, messages, cart, checkout,
  order history and recommendations are English/canonical (full i18n
  deferred).
- Switching language drops the page's query string (e.g. a category filter).
- No per-user language preference; the choice lives in the session cookie.
- Restaurant identity is text only: no logo, colours, hero or gallery
  images; dish photos are still the keyword-chosen stock images.
- No opening hours on the profile.

## Deferred

- **M6:** Obsidian + Champagne customer design system, customer shell
  redesign, Nepali UI strings (Flask-Babel), browser test harness.
- **M7:** restaurant assets: logo, hero, favicon, menu and gallery images,
  upload and variant pipeline.
- **M8:** customer identity: name, mobile/email login, `preferred_language`
  on the user.

## Files changed

New: `app/models/restaurant_profile.py`, `app/services/restaurant.py`,
`app/utils/locale.py`, `app/routes/staff_menu.py`,
`app/templates/admin/restaurant.html`, `app/templates/staff/menu.html`,
`app/static/fonts/noto-sans-devanagari-devanagari-wght-normal.woff2`,
`app/static/fonts/OFL-noto-sans-devanagari.txt`,
`migrations/versions/b1c4e7f9a2d5_add_restaurant_profile.py`,
`migrations/versions/c2d5f8a1b3e6_add_menu_ordering_and_translations.py`,
`tests/test_m5_catalog.py`, `tests/test_m5_migration.py`.

Modified: `app/__init__.py`, `app/models/{__init__,audit_log,category,enums,menu_item}.py`,
`app/routes/{__init__,admin_menu,admin_settings,forms,main}.py`,
`app/services/{cart,menu,recommendations}.py`, `app/utils/authorization.py`,
`app/static/css/app.css`, `app/static/img/CREDITS.md`, `base.html` and 26
other templates (customer page titles, menu card/index/detail, home, login,
admin category/menu forms and lists, settings), `.github/workflows/ci.yml`,
`tests/{test_final_audit,test_foundation,test_mysql_concurrency}.py`,
`docs/{PROJECT_PROGRESS,STATUS,SECURITY,PRODUCTION_READINESS}.md`,
`CHANGELOG.md`.

## Locale switching fix (after merge, branch `fix/m5-locale-switching`)

Manual smoke testing reported that Nepali "appears only on the dashboard"
and "selecting Nepali does not work". Traced end to end in a real browser
and with CSRF enabled: the server flow (POST `/locale` → validate →
session → 303 to a safe local path → next request resolves `ne`) was
already correct, and every customer route renders the switcher. The causes:

1. **Switcher invisible over hero photos.** The unselected button is
   `.btn-ghost` (dark ink); on `qj-has-hero` pages (home, menu, customer
   dashboard, new reservation) the nav is dark glass, so "नेपाली" could not
   be seen until you reached a page without a hero. Fixed in `app.css`
   (white ink inside `.qj-has-hero .qj-topnav .qj-lang`).
2. **No visible change after switching.** The development database has
   **0** category/menu-item translations, so `ne` falls back to canonical
   English everywhere -- by design. Nepali text appears once entered on the
   admin category/item forms. No data was changed.
3. **Ops-shell leak.** Only `base.html` forced `lang="en"` for staff/admin;
   `current_locale()` still returned a carried-over `ne`, so staff/admin
   saw Nepali item names on `/menu` inside the English console.
   `current_locale()` now returns `en` for staff/admin, and `base.html` just
   uses it.

The switcher stays POST + CSRF only; unsupported values are 400;
`safe_next` is unchanged. The documented `?lang=` GET (a display
preference, M5 design) is unchanged. No migration.

Tests (`tests/test_m5_catalog.py`, +5): en → ne → en through the rendered
form with real CSRF tokens across every customer page (switcher present,
choice persists, translated/fallback content), a foreign CSRF token is
refused, staff/admin get English menu content with a Nepali session (and
the guest choice survives logout), hero contrast rule present. The `req`
helper now also drops Flask-WTF's `g`-cached token (known issue #29
pattern). The staff/admin and CSS tests fail on the unfixed code.

| Run | Result |
| --- | --- |
| M5 targeted (`test_m5_catalog.py`) | **113 passed** |
| SQLite, full suite | **1025 passed, 12 skipped, 0 failed** |
| MySQL 8.0.46, full suite (`quickjunction_test`) | **1036 passed, 1 skipped, 0 failed** (skip = known issue #32) |

Still English (unchanged M5 limitation): all page chrome and messages, and
item names in cart, checkout and orders.

Files: `app/utils/locale.py`, `app/templates/base.html`,
`app/static/css/app.css`, `tests/test_m5_catalog.py`,
`docs/PROJECT_PROGRESS.md`, `CHANGELOG.md`.

# M6.1 — Customer Design System Foundation ✅

Date: 2026-10-08. Branch `feat/m6.1-customer-design-system`. Presentation
only: no route, model, migration, authorization, CSRF, availability, order
or security-policy change. Architecture: [`docs/ARCHITECTURE.md`](ARCHITECTURE.md#presentation-shells-and-the-customer-design-system-m61).

## Locked decisions implemented

1. **Mobile bottom bar:**
   - customer shell only, below 576px: Menu / Cart / Book / Account;
   - stays inside the safe-area insets (`viewport-fit=cover` on customer
     pages only);
   - 56px items, and the body reserves the bar's height;
   - `aria-current` shows the active item, with a top marker as well as
     colour;
   - shows the cart count.
2. **Language accessibility, option A:** `<html lang="en">` everywhere.
   `localized()` now returns `Text(name, description, lang,
   description_lang)`, and templates mark translated text `lang="ne"`
   (food card, category pills, dish page, breadcrumb). A Nepali name with
   the canonical English description marks each correctly.
3. **Staff/admin sign-in stays neutral.** `/login/staff`, `/login/admin` and
   `/account/setup` render a neutral shell: product brand, operations theme
   and toggle; no customer nav, hero, footer, bottom bar or `site.css`. The
   customer `/login` is a customer page.
4. **CSS architecture.**
   - `app.css` holds shared and operations styles.
   - `site.css` is customer-only, loaded only in the customer branch, with
     every rule scoped to `.qj-site`.
   - The customer nav, cart count and footer rules moved out of `app.css`;
     they only ever rendered in the customer shell.
   - No build toolchain.
5. **Behaviour preserved:** same forms, endpoints, fields, CSRF and
   availability filter. Locale resolution is unchanged.

## Implementation

| Area | Change |
| --- | --- |
| `site.css` (new) | Obsidian/Champagne primitives, semantic tokens (incl. `--qj-on-brand`, `--qj-accent`, `--qj-on-accent`), spacing/type/radius/motion/touch scales, Bootstrap `--bs-*` mapping on `.qj-site`, customer nav, language switcher, bottom bar, footer, controls (44px min), hero, menu toolbar and category scroller (scroll-snap), food card, dish page, home, `:lang(ne)` rules, reduced motion, `forced-colors`, print |
| `base.html` | Three shells (`site` / `neutral` / operations). Customer shell: `qj-site`, `data-bs-theme="dark"`, no `theme.js`, no theme toggle, mobile-first nav (brand, language and cart outside the collapse), bottom bar. Stylesheets through `asset()` (`?v=` mtime) |
| `partials/_site.html` (new) | `hero()` macro, used by home (full + card), menu, customer dashboard, new reservation |
| Home | Restaurant name as the headline, tagline, address and phone, then today's dishes, ways to eat (dine in / takeaway / reserve), the booking panel, and "Made for you" (personalisation) last and visually secondary |
| Menu / food card | Solid toolbar (sticky from 768px), category scroller, quiet card with champagne price, 44px quantity and Add, "Sold out" flag and wording for unavailable items |
| Dish page | Category link in the breadcrumb, large name and price, "Available now" status, facts with the veg/non-veg mark, ingredient chips, order panel; no inline styles |
| `app.css` | Shared literals turned into tokens (`--qj-line-strong`, `--qj-on-brand`) for borders and text on brand fills. Blur removed from the food-card chips. Customer-only nav, cart-count and footer rules removed. Operations values unchanged |
| Glass and gradients | Customer templates no longer use `qj-glass`, `qj-glass-dark` or `btn-glass`. Spotlight, steps, brand mark, avatar, error code and table-pick are solid in `site.css`. The only gradient left is the hero scrim |

## Verification

Visual check with headless Chrome over CDP, using true device metrics.
Throwaway SQLite database with sample dishes, one Nepali category and
dishes, and a generated test customer.

- **Pages checked:** home, menu, dish (en and ne), cart, checkout, orders,
  booking, reservations, preferences, recommendations, password, sign-in,
  register, 404, and staff/admin sign-in.
- **Widths:** 360, 390, 768, 1024, 1280 and 1440px.
- **Result:** no horizontal page overflow, and no customer control under
  44px.
- **Fixed during the check:**
  - the menu toggler showed at desktop width;
  - language buttons were 38px tall;
  - the phone nav wrapped onto two rows;
  - the brand mark squashed on narrow screens;
  - print rendered pale link and badge colours.
- **Accessibility modes:**
  - forced colours: borders and system highlight on the selected language
    and category;
  - reduced motion: the hero animation is off;
  - print: dark on white, with the nav, bars and footer hidden.

| Run | Result |
| --- | --- |
| M6 focused (`tests/test_m6_design.py`) | **45 passed** |
| M5 (`tests/test_m5_catalog.py`) | **114 passed** (16 updated on purpose: 4-field `localized()` results, active language read from the switcher's `aria-pressed` and not from `<html lang>`, the new dish heading, the switcher contrast rule moved to `site.css`; +1 test for `<html lang="en">` with `lang="ne"` content) |
| SQLite, full suite | **1071 passed, 12 skipped, 0 failed** |
| MySQL 8.0.46, full suite (`quickjunction_test`) | **1082 passed, 1 skipped, 0 failed** (skip = known issue #32) |

## Known limitations

- Cart, checkout, orders, reservations, account and preferences only
  inherit the tokens; their layouts are unchanged (M6.2). On phones the
  cart and checkout tables scroll sideways inside their card.
- Checkout's "Place order" button is still the operations green.
- Dashboard picks, cart and order lines show canonical (English) dish
  names.
- Interface text is English (Flask-Babel is out of scope); only menu
  content is bilingual.
- Hero and dish photos are still the vendored stock images (M7).
- The contrast test covers the declared token pairs. Text over photos
  relies on the scrim and was checked by eye.
- Staff and admin who open customer URLs (`/`, `/menu`) still see them in
  the operations shell, as before.

## Files changed

New: `app/static/css/site.css`, `app/templates/partials/_site.html`,
`tests/test_m6_design.py`.

Modified: `app/templates/{base,home}.html`, `app/templates/menu/{index,detail}.html`,
`app/templates/partials/_menu_card.html`, `app/templates/dashboard/customer.html`,
`app/templates/reservations/new.html`, `app/static/css/app.css`,
`app/utils/{locale,imagery}.py`, `tests/test_m5_catalog.py`,
`docs/{PROJECT_PROGRESS,ARCHITECTURE}.md`, `CHANGELOG.md`.

# M6.2 — Responsive Customer Order Layouts ✅

Date: 2026-11-01. Three tasks on `main`, directly: Task 1 (checkout button
branding), Task 2 (preference page headings), Task 3 (responsive cart,
checkout and order-history layouts). Presentation only: no route, model,
migration, authorization, CSRF, pricing or order-logic change. Closes the
"cart, checkout, orders... layouts are unchanged (M6.2)" limitation recorded
in the M6.1 section above.

## What this closes from M6.1

- Checkout's "Place order" button is no longer the operations green
  (`btn-success`); it is `btn-primary`, the same customer-brand class the
  cart's "Go to checkout" button already used, resolved by the existing
  `.qj-site .btn-primary` champagne mapping in `site.css` — no new CSS.
- The three preference pages (`/preferences`, `/recommendations`,
  `/recommendations/explain`) now use the `qj-page-header`/`qj-eyebrow`
  pattern already standard on cart, checkout and order history, instead of
  a plain `<h1 class="h3">`.
- Cart, checkout and order-history tables no longer scroll sideways on a
  phone with no visual cue. Each page now renders two layouts from the same
  data: the existing `<table>`, wrapped `d-none d-md-block` and otherwise
  byte-identical; and a new, mobile-only `d-md-none` block of `.qj-panel`
  rows (the same component already used by `reservations/mine.html`'s
  tiles), visible below the 768px breakpoint. Cart's per-line quantity
  update and remove forms are reproduced in the mobile block with the same
  action, fields and CSRF token as the desktop row; the mobile quantity
  input uses a distinct id (`q-mobile-<item>`) to avoid a duplicate-id
  collision with the desktop row, since both exist in the DOM at once and
  only one is shown via CSS.
- Cart and checkout's totals panels now use the existing `.qj-summary` /
  `.qj-summary__total` component (defined in `app.css`, previously unused)
  instead of an ad hoc `<dl class="row">`.

## Verification

`tests/test_m6_2_responsive.py` (new, 11 tests): both layouts render from
the same data for a given fixture; the mobile cart forms carry the same
action/fields/CSRF token as the desktop row, with a non-colliding input id;
the clear-cart form and its `data-confirm` dialog still appear exactly once;
checkout's order-type radios, CSRF and `btn btn-primary btn-lg` submit are
unchanged; a real `checkout()` call still returns 302 to `/orders/<id>`; the
`.qj-summary`/`.qj-panel` components and the `.qj-site .btn`/
`.form-control-sm` 44px touch-target rule are still declared in CSS.

Live verification: registered a throwaway customer through the normal
`/register` flow, added an item, and walked cart → checkout → order history
end to end in a real browser session; the placed order appeared correctly
in both the desktop table and (once forced visible) the mobile block.

Mobile-width overflow check: `resize_window` does not change the actual
viewport in this environment (`window.innerWidth` stayed 1280 after every
resize attempt — a tooling limitation, not a code issue), so a genuine
360px-wide screenshot could not be taken. As a substitute, each page's
`.d-md-none` block was cloned into an isolated, explicitly 360px-wide
off-screen container and measured: `scrollWidth` was exactly 360 with zero
overflowing descendant elements on all three pages. This is real layout
measurement, not a visual screenshot, and should be spot-checked on an
actual device if pixel-perfect confirmation is wanted.

| Run | Result |
| --- | --- |
| `tests/test_m6_2_responsive.py` | **11 passed** |
| SQLite, full suite | **1092 passed, 12 skipped, 0 failed** |
| MySQL | not run for this work — see `docs/STATUS.md` |

## Known limitations

- The 12 MySQL-only concurrency tests were not re-run against a real MySQL
  instance for this work; the suite above is SQLite only.
- Mobile-width verification is a DOM/CSS measurement substitute, not a real
  device or browser-viewport screenshot, for the reason noted above.

## Files changed

Modified: `app/templates/cart/index.html`, `app/templates/orders/checkout.html`,
`app/templates/orders/history.html`, `app/templates/preferences/{explain,form,recommendations}.html`.

New: `tests/test_m6_2_responsive.py`.

Commits: `6357098` (preference page headings), `2e549022a0c43985f2719fb46d88a119b0e0c6a9`
(checkout button branding, responsive layouts, new test file).

# M7.5.4 — Payment-Ledger Legacy-Data Reconciliation Utility ✅ (tool only -- not yet run against production)

Date: 2026-11-05. Builds on the payment ledger work shipped between this
file's M6.2 entry above and this one -- M7.5.1 (ledger schema + one-time
migration backfill), M7.5.2 (ledger-backed payment/refund service), and
M7.5.3 (live route cutover) -- none of which were recorded in this file when
they shipped; this entry does not retroactively document them, only this
milestone. See `app/services/payment_ledger.py`'s "Cross-path note" and
`docs/STATUS.md`'s M7.5.4 row for that context.

## What this adds

`scripts/reconcile_payment_ledger.py`: a standalone operator tool that
backfills a ledger `payment` entry (and a `refund` entry, where the legacy
row was refunded) for an order paid through the legacy
`app/services/payments.py` route after the M7.5.1 migration's one-time
backfill ran but before the M7.5.3 cutover deployed -- closing the
reconciliation gap `app/templates/staff/order_detail.html`'s
`unreconciled_legacy_payment` guard has been warning about since M7.5.3.

Deliberately **not** a re-run of the migration's own backfill SQL: that SQL
recomputes `amount_settled` unconditionally for every order with a legacy
payment, which is only safe once, offline, with no concurrent writers. This
script instead locks one order at a time (`SELECT ... FOR UPDATE`),
re-verifies eligibility *inside* that lock immediately before writing, and
writes `amount_settled` only via a conditional `UPDATE ... WHERE
amount_settled = 0` -- so it can never discard genuine ledger activity
recorded on an order after this run's scan started.

Safety model: read-only dry run by default; `--apply` additionally requires
`--confirm "RECONCILE <n>"` naming the exact eligible count *this run's own
scan* printed; a non-SQLite target database name must end in `_test` unless
`--allow-production-target` is given (mirrors `scripts/restore_database.py`).
A record that does not cleanly fit -- both a legacy payment and an existing
ledger entry already present, an unexpectedly non-zero `amount_settled`, or
an out-of-range legacy refund amount -- is reported for manual review and
left untouched, never guessed at. The `unreconciled_legacy_payment` UI guard
is unchanged and stays in place.

## Verification

`tests/test_payment_ledger_reconciliation.py` (new, 13 tests, SQLite):
unrefunded/partially-refunded/fully-refunded legacy payments reconcile to
the correct ledger entries and `amount_settled`; re-running `--apply` is a
clean no-op; an order with both a legacy payment and an existing ledger
entry already (the ordinary pre-M7.5.1 state) is left alone and counted
separately; an unexpectedly non-zero `amount_settled` and an out-of-range
legacy refund amount are both flagged, not touched; a genuine ledger payment
recorded on an order after the scan is never clobbered; one order's forced
failure rolls back cleanly without blocking another order's reconciliation
in the same run; dry run never writes anything. One test is an opt-in,
skip-by-default MySQL check (`TEST_DATABASE_URL`).

`tests/test_mysql_concurrency.py` (1 new test, opt-in): races the script's
own per-order apply against a genuine `record_ledger_payment` call on the
same order, asserting that whichever wins the row lock first, the other
detects the conflict cleanly -- exactly one ledger payment entry and a
settlement within bounds either way, never a duplicate or an overwrite.

| Run | Result |
| --- | --- |
| `tests/test_payment_ledger_reconciliation.py` | **12 passed, 1 skipped** (SQLite; the MySQL test skips without `TEST_DATABASE_URL`) |
| `tests/test_mysql_concurrency.py` | **16 collected, 16 skipped** (SQLite; all MySQL-only, including the new one) |
| SQLite, full suite | **1258 passed, 21 skipped, 0 failed** |
| MySQL | **not run** -- no local MySQL server available this session; the opt-in tests above have not been executed for real |

## Known limitations

- **No production reconciliation has been performed.** This milestone ships
  the tool and its tests only. Before any real use: take a fresh backup,
  restore it into a disposable copy, dry-run against the copy, `--apply`
  against the copy and verify the report by hand, only then `--apply`
  against the real database immediately after a fresh backup. See
  `docs/PRODUCTION_READINESS.md` P7.
- The opt-in MySQL test and concurrency race have not been executed against
  a real MySQL server in this session.
- No audit_logs row is written by this script (matching the original
  migration's own backfill, which never wrote one either) -- the ledger
  entries themselves, each naming the script in their `reason`, are the
  durable record.

## Files changed

New: `scripts/reconcile_payment_ledger.py`, `tests/test_payment_ledger_reconciliation.py`.

Modified: `tests/test_mysql_concurrency.py` (one new concurrency test),
`.github/workflows/ci.yml` (concurrency-test guard count 15 → 16),
`docs/STATUS.md`, `docs/PRODUCTION_READINESS.md`.

# M7.5.4.7 — Retire Legacy Payment Writers ✅

Date: 2026-11-06. Builds on M7.5.4 above and the independent review/fix work
that followed it (M7.5.4.3's review, M7.5.4.4's stale-payment-read fix,
M7.5.4.5's verification), none of which were recorded in this file when they
shipped; this entry does not retroactively document them, only this
milestone.

## Why

M7.5.4.5's verification confirmed a structural gap no amount of locking
inside `scripts/reconcile_payment_ledger.py` could close on its own: if a
legacy refund committed through `app/services/payments.py`'s
`refund_payment` *after* reconciliation had already finished with an order,
nothing would ever notice -- `refund_payment` never touched the ledger or
the order row, so there was no event for anything downstream to react to.
The only way to close this for good was to stop that function from being
able to write at all.

## What this does

`app/services/payments.py` -- `record_payment`, `refund_payment`,
`PaymentError` -- is **deleted outright**, not hard-disabled behind a flag
and not redirected into `app/services/payment_ledger.py` (a mechanical
redirect would have changed callers' return types and row shapes -- a
`Payment` vs. a `PaymentLedgerEntry` -- for no safety benefit over deleting
it, since nothing live called it either way; see the M7.5.4.6 audit this
milestone implements). `app/services/payment_ledger.py`'s
`record_ledger_payment`/`refund_ledger_payment` are now the only code in
the application that can write a payment or a refund, in production and in
every test.

**Unchanged, as required:** the legacy `Payment` model and `payments`
table (historical rows remain exactly as readable as before), the
`payment_ledger_entries` schema and service, the staff payment/refund
routes, `scripts/reconcile_payment_ledger.py`'s logic and locking, and the
`unreconciled_legacy_payment` UI guard (`app/templates/staff/order_detail.html`,
`app/templates/partials/_payment_badge.html`) -- it stays in place; nothing
about this milestone lets it be removed, since no real reconciliation has
been run.

## Test migration

Every test that called the retired functions fell into one of two
categories:

- **Testing the legacy writer's own business rules** (double-payment
  rejection, refund-bound checks, stale-concurrent-refund protection,
  Decimal precision, the cancelled-order guard) -- removed outright where
  `tests/test_payment_ledger_service.py` already proves the identical
  property for the ledger-backed path (it does, in every case here), since
  the behavior under test no longer exists to regress. 11 such tests
  (`tests/test_payments.py`) and 2 such concurrency tests
  (`tests/test_mysql_concurrency.py`, redundant with
  `test_two_concurrent_partial_ledger_payments_cannot_overpay` and
  `test_two_full_ledger_refunds_cannot_overdraw`) were removed this way.
  `tests/test_pricing.py::test_refunds_still_bounded_by_the_actual_payment`
  was rewritten rather than removed, since its discount-then-refund-bound
  interplay was not otherwise covered -- now built on
  `record_ledger_payment`/`refund_ledger_payment`.
- **Using the legacy functions only as a fixture** to construct the
  "legacy-paid, pre-ledger `payments` row" shape the reconciliation tooling
  and the UI guard exist to handle (`tests/test_ui_overhaul.py`,
  `tests/test_payment_ledger_reconciliation.py`, and the M7.5.4.4
  stale-read regression and lock tests in `tests/test_mysql_concurrency.py`)
  -- rewritten against two new test-only fixtures in `tests/conftest.py`,
  `make_legacy_payment`/`refund_legacy_payment`, which insert the identical
  row shape directly rather than through the (now nonexistent) service
  functions. One MySQL-only test
  (`test_reconciliation_payment_lock_is_real_against_a_concurrent_legacy_refund`)
  needed its concurrent writer reproduced as an inline raw conditional
  `UPDATE` (the same statement `refund_payment` used internally) rather
  than a fixture call, since its entire point is racing a real concurrent
  writer against the reconciler's new row lock -- fixing, in passing, a
  pre-existing latent `NameError` (missing `Decimal` import) in that same
  test that nothing had caught because it is always skipped outside a real
  MySQL run.

`tests/test_payment_ledger.py`'s unused `record_payment` import (dead code,
unrelated to this test's own coverage) was also removed.

## Verification

| Run | Result |
| --- | --- |
| `tests/test_payments.py`, `test_pricing.py`, `test_ui_overhaul.py`, `test_payment_ledger_reconciliation.py`, `test_payment_ledger.py`, `test_payment_ledger_service.py`, `test_payment_ledger_migration.py`, `test_mysql_concurrency.py` (focused) | **0 failed** |
| `tests/test_mysql_concurrency.py` (collected) | **15** (was 17; the 2 removed tests covered only the retired writer's own business rules) |
| SQLite, full suite | **1249 passed, 20 skipped, 0 failed** (was 1258 passed, 21 skipped before M7.5.4.4; 1260/22 after it; 11 fewer passed + 2 fewer skipped here account for exactly the tests removed above) |
| MySQL | **not run** -- no local MySQL server available this session, same as M7.5.4/M7.5.4.4 |
| Repo-wide search | `record_payment`, `refund_payment`, `PaymentError`, `app.services.payments` -- no remaining imports or calls anywhere in `app/` or `tests/`; only historical prose mentions remain in docstrings/docs describing what the retired functions used to do |

## Known limitations (unchanged from M7.5.4)

**No production reconciliation has been performed.** This milestone closes
the post-commit-writer race at the code level by removing the writer that
could win it -- it does not itself reconcile any real installation's data.
The procedure in `docs/PRODUCTION_READINESS.md` P7 (fresh backup, dry run
against a disposable restore, verified `--apply` against that restore, only
then `--apply` against the real database immediately after a fresh backup)
is unchanged and still required before any real use.

## Files changed

Modified: `app/services/payment_ledger.py` (docstring/comment accuracy
only -- no behavior change), `scripts/reconcile_payment_ledger.py`
(docstring accuracy only -- no behavior change), `tests/conftest.py` (two
new fixtures), `tests/test_payments.py`, `tests/test_pricing.py`,
`tests/test_ui_overhaul.py`, `tests/test_payment_ledger_reconciliation.py`,
`tests/test_payment_ledger.py`, `tests/test_mysql_concurrency.py`,
`.github/workflows/ci.yml` (concurrency-test guard count 17 → 15),
`docs/STATUS.md`, `docs/PRODUCTION_READINESS.md`.

Deleted: `app/services/payments.py`.

# M7.4 — Inventory Concurrency Fix: Prevent Overselling at Completion ✅

Date: 2026-11-02, commit `67bbb74`. Not recorded in this file when it
shipped; this entry documents it now from the commit diff, the code's own
docstrings, and the tests, since those are the only contemporaneous record
available. Closes known issue #35 above.

## The race

Stock was checked at checkout (`shortages()`) but not reserved: two
customers' carts could both pass that check for the same scarce ingredient,
and the *second* order to reach completion would still complete, taking
`Ingredient.current_quantity` negative. At the time this was a deliberate
trade-off ("a served order is never blocked"), recorded as known issue #35.
M7.4 replaces that trade-off with a hard gate instead of removing the
advisory checkout check.

## What changed

`app/services/inventory.py::deduct_for_order` is now the authoritative,
concurrency-safe stock gate:

- Every ingredient the completing order needs is locked with
  `SELECT ... FOR UPDATE`, **in ascending ingredient-id order**, so two
  orders needing overlapping ingredients can never deadlock each other.
- Only after that lock is held does it compare locked quantity against
  requirement. If any ingredient is short, it raises `InventoryError` and
  deducts **nothing** for the order — not a partial deduction.
- `app/services/orders.py::_apply_transition` now imports `InventoryError`
  and catches it around the `deduct_for_order` call inside the
  `→ COMPLETED` transition, rolling back the whole transition (status
  change included) on a shortage. A completed order is therefore a
  guarantee the stock existed, not just a record that staff clicked a
  button.
- `app/models/ingredient.py`'s docstring was corrected to match: there is
  still no CHECK constraint on `current_quantity` (so a deliberate, signed
  admin `ADJUSTMENT` can still set it negative to correct a miscount), but
  the reason stock cannot go negative *from an order* is now the
  application-level lock, not "deliberately allowed to go negative."
- The checkout-time `shortages()` check is unchanged in behavior and now
  explicitly documented as advisory-only — it exists to give an honest
  answer before checkout, not to prevent the race; the race is prevented at
  completion.

## Tests

- `tests/test_inventory.py::test_completion_refused_when_stock_is_insufficient`
  replaces the old `test_served_order_completes_even_if_stock_went_short`
  (which asserted the now-removed behavior): two orders buy the same
  scarce stock; the first completes, the second's completion raises
  `OrderStatusError` with "Not enough stock…", the order stays `READY`, and
  the ingredient's quantity and ledger are both unchanged — nothing was
  deducted for the refused order.
- `tests/test_mysql_concurrency.py::test_two_orders_racing_to_complete_cannot_oversell_a_scarce_ingredient`
  (new, MySQL-only): two orders race via real threads to complete against
  stock sized for exactly one of them; asserts exactly one wins (`COMPLETED`)
  and one is refused (`READY`), stock never goes negative, and exactly one
  `SALE` movement row exists for the ingredient (on the winner only) —
  repeated over multiple rounds per the file's `ROUNDS` convention.
- `.github/workflows/ci.yml`'s concurrency guard count moved from 12 to 13
  passed, confirming the new test actually executes against MySQL in CI,
  not just on SQLite where it is skipped.

This test is still present today, still counted in the current CI
concurrency guard (now 15, after later work added and then removed other
races — see M7.5.4/M7.5.4.7 above), and still passing: confirmed by reading
the current file and by the CI run cited under M7.5.5.1 below.

## Verified still intact at the current checkpoint

Re-checked against HEAD (`3fb5c7d`) during the 2026-11-10 documentation
reconciliation: no commit since `67bbb74` has touched the locking or
exception-handling logic (`git log` on `app/services/inventory.py` and
`app/services/orders.py` shows only the unrelated M7.5.x payment-ledger
work after it); `tests/test_inventory.py` passes 25/25 on SQLite.

## Known limitations

- This closes the *stock* race only. It does nothing about ingredient
  costing/valuation (#36), which remains open and is unrelated.
- Recipes are still read at completion time, not snapshotted per order (a
  recipe changed between order placement and completion uses the *current*
  recipe) — unchanged by this milestone, not a concurrency issue.

## Files changed

Modified: `app/services/inventory.py`, `app/services/orders.py`,
`app/models/ingredient.py`, `tests/test_inventory.py`,
`tests/test_mysql_concurrency.py`, `.github/workflows/ci.yml`.

# M7.5.4.9 — Payment-Ledger Integrity Audit (Standing, Read-Only) ✅

Date: 2026-11-07, commit `d425b72`. Not recorded in this file when it
shipped; this entry documents it now from the script's own module
docstring, the test file, and the commit diff.

## What this adds

`scripts/audit_payment_ledger.py`: a **permanent** operator/CI health
check, not a one-time migration tool like M7.5.4's reconciliation script.
It answers, on demand, "is `payment_ledger_entries` internally consistent,
and does it agree with `Order.amount_settled` and the legacy `payments`
table?" It never writes anything — no inserts, updates, deletes, locks, or
repairs — and does not call or alter `scripts/reconcile_payment_ledger.py`
in any way; it only reads the same schema that script writes to.

Checks performed: a ledger payment entry's `refunded_amount` projection
must equal the sum of its linked refund entries (A1); a refund/correction
entry's `reversed_entry_id` must resolve to an actual `payment`-type entry
(A2) belonging to the same order (A3); `Order.amount_settled` must equal
the signed sum of its ledger entries (A4), with the zero-ledger-entries
case split out as its own, more severe label (C1) since it should be
structurally impossible post-M7.5.1; and a legacy `payments.refunded_amount`
must never exceed the ledger's own recorded refund total for that order
(B2, deliberately one-directional — see the script's own docstring for
why). An order with a legacy payment but no ledger entry yet is reported
separately as "awaiting reconciliation," never mixed into integrity
findings — that is M7.5.4's expected, documented gap, not corruption.

Exit codes mirror `scripts/reconcile_payment_ledger.py`'s own conventions:
0 (clean), 1 (a finding, or a malformed/disallowed `--database-url` —
usable directly as a cron/CI health check), 2 (no `--database-url`/
`DATABASE_URL` given).

Read-only design is dialect-aware: on MySQL it opens a genuinely separate
pooled connection (rolled back, never committed) so it cannot affect an
ambient session's pending work or transaction boundary; on SQLite (where
`StaticPool` hands out the *same* physical connection to every caller,
verified empirically) it instead reads through the ambient `db.session`
itself under `session.no_autoflush`, never calling
`commit()`/`rollback()`/`expire_all()`.

## Tests

`tests/test_payment_ledger_audit.py` (new, 24 tests): every rule (A1–A4,
B2, C1) and its "stays clean" counterpart exercised against the standard
`db` fixture; the "awaiting reconciliation" classification kept separate
from findings; the CLI (`main()`) exit codes and the same
production-target gate convention `test_reconcile_cli_safety.py`
established, using the same `create_app()`-monkeypatch technique for the
same reason (`config.BaseConfig` binds `DATABASE_URL` at class-definition
time).

| Run | Result |
| --- | --- |
| `tests/test_payment_ledger_audit.py`, SQLite, run locally 2026-11-10 | **22 passed, 2 skipped** (the 2 skips are MySQL-only) |
| Same file, MySQL 8.0, CI run `42489009615` | all 24 executed: none appears among that job's 7 skipped tests, and the job had 0 failures |

## Known limitations

- This is a diagnostic tool, not a fix: a finding still requires manual
  investigation or a run of `scripts/reconcile_payment_ledger.py`
  (M7.5.4) or `payment_ledger.py`'s own write paths. It changes nothing by
  itself.
- Not yet wired into a scheduled CI/cron job — exists as a script an
  operator or a future automation can invoke, per its own docstring design
  for exactly that use.

## Files changed

New: `scripts/audit_payment_ledger.py`, `tests/test_payment_ledger_audit.py`.

# M7.5.5.1 — Real-Schema Backup → Restore → Payment-Ledger-Audit Drill ✅

Date: 2026-11-08, commits `c048e8f` (added), `3b9cd36` (reverted — see
below), `3fb5c7d` (re-added, fixed). Not recorded in this file when it
shipped; this entry documents it now from the test file's own docstring and
the commit history.

## The gap this closes

`tests/test_backup_restore.py::test_live_backup_and_restore_drill` already
proves the backup/restore *mechanism* for real against MySQL, but only for
one small custom table it creates for the purpose, with no foreign keys and
no CHECK constraints. It never proved that the *actual* Quick Junction
schema — `orders`/`payments`/`payment_ledger_entries`, with their real FKs
and CHECK constraints — round-trips correctly, or that a restored copy's
financial data still passes M7.5.4.9's integrity audit. That is the gap the
M7.5.5 read-only inspection identified.

## What this adds

`tests/test_payment_ledger_backup_restore_drill.py`: an additive
integration test that calls the real, unmocked entry functions of
`scripts/backup_database.py` (`create_backup`),
`scripts/restore_database.py` (`restore_backup`) and
`scripts/audit_payment_ledger.py` (`run_audit`) against a real-schema
MySQL database seeded with orders/payments/ledger entries. It wipes every
table in the disposable `TEST_DATABASE_URL` database (simulating total data
loss, the same pattern `test_live_backup_and_restore_drill` already
established), restores into it, and then re-runs the integrity audit
against the restored copy to confirm it is still clean. It does not modify
or weaken `backup_database.py`, `restore_database.py`, or
`audit_payment_ledger.py`.

## The revert and fix (transparency, not hidden)

The first version (`c048e8f`) made the MySQL CI job hang reproducibly —
confirmed on two consecutive runs, both stalling at the same point with no
output for ~38 minutes before GitHub's 45-minute job timeout killed it. It
was reverted (`3b9cd36`) to restore a green `main` while the hang was
diagnosed offline, per the revert commit's own message.

`3fb5c7d` re-added the test; its only difference from the reverted
`c048e8f` version is one added `_db.session.rollback()` (plus its comment)
immediately before the table wipe. Per that comment: the test's own
session had an open transaction (SQLAlchemy autobegin after a
`.refresh()`), which held a shared metadata lock on the tables it had
read; the wipe's `DROP TABLE` runs on a *different* connection, needs an
exclusive metadata lock, and so blocked behind it until MySQL's
`lock_wait_timeout`. The wipe step was the blocked party, not the lock
holder. The comment records this as reproduced against a real MySQL
server (error 1205) before the fix was written; this entry relies on that
comment and on the green CI run below, not on an independent
reproduction.

## Verification

| Run | Result |
| --- | --- |
| `tests/test_payment_ledger_backup_restore_drill.py` | **1 test, MySQL-only** (skips without `TEST_DATABASE_URL`) |
| CI run `42489009615` on commit `3fb5c7d` (`gh run view`) | **SUCCESS** — `Tests (SQLite)`, `Tests (MySQL 8.0)`, `Dependency audit` all green |
| Tests (SQLite) job | **1286 passed, 28 skipped** |
| Tests (MySQL 8.0) job | **1307 passed, 7 skipped** |
| MySQL concurrency guard | **15 passed** (not skipped) |

This is the current, fully verified state of the full suite as of this
checkpoint — no regression from the revert/re-add cycle.

## Known limitations

- MySQL-only; skips entirely on SQLite (the mechanism it tests — real
  `mysqldump`/restore round-trip — has no SQLite equivalent in this
  codebase).
- Restores into the *same* disposable database rather than a separately
  created one, a deliberate deviation documented in the test's own
  docstring (CI's MySQL service account has no `CREATE DATABASE` grant);
  `restore_database.py`'s own safety gate (`ensure_target_is_empty`) is
  exercised identically either way.

## Files changed

New (after the revert/re-add cycle): `tests/test_payment_ledger_backup_restore_drill.py`.

# S1-B — Rate Limiting on the Application Routes ✅

Commit `9ca483b`, 2026-11-12; verified and closed by CI run `43231240136`
(see Verification). Builds on S1-A (commit `60195ae`, the Redis-backed limiter; CI green on
SQLite, MySQL 8.0, `redis:7.4` and the dependency audit). S1-B reuses that
implementation; it does not replace it.

## What this adds

| Route | Policy | Identifier |
| --- | --- | --- |
| `POST /login`, `/login/staff`, `/login/admin` | 5 failed attempts / 15 min | client IP + normalized username |
| `POST /account/password` | 5 wrong current passwords / 15 min (unchanged; now on the shared backend) | session user id |
| `POST /register` | 10 / 60 min | client IP |
| `POST /account/setup` | 10 / 15 min | client IP |
| `POST /checkout` | 8 / 5 min | session customer id |
| `POST /reservations` | 10 / 5 min | session customer id |
| `GET /recommendations/explain` | 4 / min | session customer id |

- All numbers in one table, `RATE_LIMITS` in `config.py`, validated at
  startup and applied by `init_rate_limiting`.
- Refusals return 429 with `Retry-After` (seconds until the oldest entry
  leaves the window, from the Redis server clock or the local clock); form
  routes re-render with a flash message as login always did, the others use
  the existing `render_error` HTML/JSON convention.
- Limits are checked after authentication/authorization and before any
  service call, so a 429 creates or changes nothing (no order, payment,
  ledger entry, stock movement, reservation, consumed code, or model call).

## Login concurrency

The login view (and password change) moved from check → verify → record to
`try_reserve` → verify → resolve: wrong secret keeps the reservation as the
failure; right secret `reset`s the key as before; no verdict (an error, or a
rejected *new* password) `release`s that one reservation. While Redis is
healthy the reservations are atomic in the shared store, so concurrent
requests across workers cannot get more than 5 wrong passwords checked per
key between successes. During a Redis outage the bound is per worker only,
and a lost Redis reply can over-count (never under-count). An unresolved
reservation (crashed worker) expires with the window. Login also refuses
usernames outside `USERNAME_PATTERN` without a database lookup, closing an
accent-variant bypass on MySQL's accent-insensitive collation. S1-B added
`FailureRateLimiter.release` (Redis `ZREM` of the reservation's own member)
and the retry time returned by the Lua script. Full design and trade-offs:
`docs/SECURITY.md` §22.5.

## Verification

**CI — the verification of record.** Commit
`9ca483bba7256434ab1e6a3201ce83be3ac96a3f`, CI run `43231240136`: **SUCCESS**,
all four jobs green, **0 failed** in every job.

| Job | Result |
| --- | --- |
| Tests (Redis rate limiter), real `redis:7.4` | **23 passed, 0 skipped** (guard requires exactly 23); in-memory limiter tests 60 passed, route tests 41 passed |
| Tests (MySQL 8.0), full suite | **1423 passed, 30 skipped, 0 failed** |
| MySQL concurrency guard | **15 passed** |
| MySQL username-collation guard | **3 passed** — an accented variant cannot authenticate as an existing ASCII account under the job's own collation |
| Tests (SQLite), full suite | **1399 passed, 54 skipped, 0 failed** |
| Dependency audit (pip-audit) | **passed** |

Every skip is an expected, environment-dependent skip — none is a failure,
and none is a test a guard requires:

- **MySQL job (30):** 23 Redis tests (no Redis service in this job; they run
  in the Redis job), 5 AI-model tests (`models/` is git-ignored), 1 migration
  test for known issue #32, 1 privilege-separation drill that also needs
  `QJ_MYSQL_ADMIN_PASSWORD` (not provided in CI).
- **SQLite job (54):** 23 Redis tests, 26 MySQL-only tests (including the 15
  concurrency and 3 collation tests, which ran in the MySQL job), 5 AI-model
  tests.

**Local runs before CI** (development machine; no Redis or MySQL available):

| Run | Result |
| --- | --- |
| Full suite, SQLite (local, Windows, Python 3.10, `.venv_new`) | **1404 passed, 49 skipped, 0 failed** after the pre-CI corrections (1392 / 46 before them; baseline before S1-B: 1351 passed, 37 skipped). Differs from CI's 1399 / 54 only by the 5 AI-model tests, which run locally where `models/` exists |
| `tests/test_ratelimit.py` + `tests/test_ratelimit_routes.py`, both orders | 101 passed |
| `tests/test_ratelimit_redis.py` against a `fakeredis` TCP server | 23 passed in 3 of 4 runs; the 4th failed one unmodified S1-A concurrency test, which fails the same way on the S1-A commit under fakeredis. Diagnosed: fakeredis replies exceeded the test's 1.0 s socket timeout, so those calls fell back to per-worker memory by design; Redis itself admitted exactly the limit every time. Not evidence of Redis behaviour — the CI run above is |
| `tests/test_mysql_username_collation.py`, MySQL 8.0 | not runnable locally — verified in CI (above) |
| `git diff --check` | clean |

## Known limitations

- Degraded mode (Redis down) limits per worker and starts from a fresh
  count; counts are not carried across the switch (`docs/SECURITY.md` §22.6).
- With 4 login failures on record, a second simultaneous attempt is refused
  while the first holds the last slot, even if its password is right.
- IP-keyed limits are shared by everyone behind one NAT.
- No audit events for the new 429s; no alerting on degraded mode.
- No Redis server is deployed anywhere yet.

## Files changed

`app/utils/ratelimit.py`, `app/utils/errors.py`, `config.py`,
`app/routes/auth.py`, `app/routes/account.py`, `app/routes/orders.py`,
`app/routes/reservations.py`, `app/routes/preferences.py`,
`tests/conftest.py`, `tests/test_ratelimit.py`, `tests/test_ratelimit_redis.py`,
`.github/workflows/ci.yml`, `docs/SECURITY.md`, `docs/STATUS.md`,
`docs/PROJECT_PROGRESS.md`, `docs/PRODUCTION_READINESS.md`.
New: `tests/test_ratelimit_routes.py`.

Pre-CI corrections after self-review: `app/services/auth.py`
(`authenticate_user` refuses names outside `USERNAME_PATTERN` after the dummy
hash comparison -- an accent-variant bypass of the per-username login limit on
MySQL's accent-insensitive collation, present since before S1-A);
`tests/test_m5_catalog.py`, `tests/test_m6_design.py` (a fixture username
`op` became `operator`: 2 characters is not a username any production path
can create);
new `tests/test_login_username_pattern.py` (12 cases from 4 functions,
all backends) and `tests/test_mysql_username_collation.py` (3, MySQL-only,
CI guard requires all 3 to pass); the concurrency wording in
`docs/SECURITY.md` §22.5/§22.6 and above made precise; a stale type hint.

---

# O1 — Local Organization & Branch Identity

Implemented 2026-11-13 on top of `2b7e892`; commit `44e63c2`, verified by
CI run `43347276196` (see Verification). Each branch keeps its own
independent database and installation; O1 gives that installation a
persistent local identity, generated offline, and nothing more.

## What this adds

| Table | Columns | Notes |
| --- | --- | --- |
| `organizations` | `id`, `public_id` (UUID, unique), `name`, `hq_id` (nullable, unique), `created_at` | |
| `branches` | `id`, `organization_id` → `organizations.id` **ON DELETE RESTRICT**, `public_id` (UUID, unique), `name`, `hq_id` (nullable, unique), `created_at` | |
| `installation` | `id` (**CHECK id = 1**, not AUTO_INCREMENT), `public_id` (UUID), `branch_id` → `branches.id` **ON DELETE RESTRICT**, `created_at` | same singleton pattern as `restaurant_profile` |

- **Models:** `app/models/installation.py` (`Organization`, `Branch`,
  `Installation`), registered in `app/models/__init__.py`. A `public_id` is
  a random `uuid4` generated once, when its row is inserted. Changing it
  afterwards by direct ORM attribute assignment, or through
  `session.merge()`, raises `ValueError`; bulk ORM updates
  (`Query.update()`, `session.execute(sa.update(...))`,
  `bulk_update_mappings()`) and raw SQL bypass that check, and the database
  does not enforce immutability. `hq_id` is an opaque
  string (format not decided) left NULL for a future HQ link.
- **Migration `4c7e2a9f1b38`** (revises `e39e6dffcb5d`): creates the three
  tables, reads `restaurant_profile.name` (falls back to "Quick Junction"
  if that row is missing or blank) and inserts exactly one Organization,
  one Branch of it and the Installation row, all with that name, local
  UUIDs and NULL `hq_id`s. It reads no other table and changes no existing
  row. A fresh database gets the same result, since `b1c4e7f9a2d5` seeds
  the profile earlier in the chain. `downgrade()` drops only the three
  tables (the identity is lost; re-upgrading mints a new one -- restore a
  backup to keep the original).
- **Read-only service:** `app/services/installation.py::get_installation()`
  returns a frozen `InstallationIdentity` snapshot. It never creates,
  repairs or replaces anything, and raises `InstallationIdentityError` when
  the identity is missing, when there is not exactly one installation row
  (id 1), one organization and one branch, when a link is broken, when a
  `public_id` is not a canonical lowercase UUID, or when a name is empty.
  Nothing in the request path calls it yet.
- **CLI:** `flask installation show` prints the organization and branch
  names, public UUIDs and HQ ids ("not linked" when NULL), the installation
  UUID and creation time, and `HQ linked: yes/no`. Read-only; exits 1 with
  the service's message if the identity is missing or invalid.
- **Backups:** unchanged. `scripts/backup_database.py` dumps the whole
  database, so the three tables are included, and a restore brings back the
  exact UUIDs (proven on MySQL by the new test below).

Not changed: no `branch_id` on any operational table; no route,
authorization rule, user, role, payment or inventory behaviour; no owner
chosen; no licensing, cloud registration, HQ platform, organization portal
or synchronization.

## Verification

**CI — the verification of record.** Commit
`44e63c2205dbadea2a08983db40fd4ba76076014`, CI run `43347276196`:
**SUCCESS**, all four jobs green, **0 failed** in every job.

| Job | Result |
| --- | --- |
| Tests (MySQL 8.0), full suite | **1450 passed, 30 skipped, 0 failed** (S1-B: 1423 / 30). The +27 is exactly the O1 test count and the skip count is unchanged, so **all 27 O1 tests executed on MySQL** |
| O1 installation-identity guard | **6 passed, 0 skipped** (`tests/test_installation_migration.py` 5 + `tests/test_installation_backup_restore.py` 1, including the MySQL-only constraint test and the real `mysqldump`/restore UUID round trip) |
| MySQL concurrency guard | **15 passed** |
| MySQL username-collation guard | **3 passed** |
| Tests (SQLite), full suite | **1424 passed, 56 skipped, 0 failed** (S1-B: 1399 / 54; +2 skips are the two MySQL-only O1 tests) |
| Tests (Redis rate limiter) | **passed** -- 23 Redis tests passed (guard requires exactly 23); in-memory limiter 60 and route 41 passed |
| Dependency audit (pip-audit) | **passed** |

Expected skips, none a test a guard requires: MySQL job (30) -- 23 Redis
tests, 5 AI-model tests, 1 known issue #32 migration test, 1
privilege-separation drill (needs `QJ_MYSQL_ADMIN_PASSWORD`); SQLite job
(56) -- 23 Redis tests, 28 MySQL-only tests (including the 2 O1 ones), 5
AI-model tests.

**Local runs before CI:**

| Run | Result |
| --- | --- |
| `tests/test_installation.py` (21, SQLite) | relationships; UUID generation at insert only; `public_id` assignment blocked (ORM attribute level); `public_id` and `hq_id` uniqueness (repeated NULL `hq_id` allowed); singleton (second id = 1 by PK, id = 2 by CHECK); RESTRICT on deleting a referenced organization or branch (raw SQL and ORM); repeated reads identical and write nothing; missing / malformed / non-canonical / duplicated identity and missing tables fail clearly and are not repaired; CLI output, HQ-linked output, CLI failure -- **21 passed** |
| `tests/test_installation_migration.py` (SQLite) | fresh chain → one identity named "Quick Junction"; missing profile row → fallback name; restart (new app), repeated reads, CLI and a no-op re-`upgrade` leave the identity unchanged; populated installation (users, menu, 3 orders, ledger payments and a refund, a legacy payment, table, reservation, ingredient, stock movement, preference, profile renamed "Cafe Himalaya") → one identity with that name, every pre-existing table's rows, row count and highest id identical, payment-ledger audit report identical; downgrade drops only the three tables and leaves everything else identical; re-upgrade works -- **4 passed, 1 skipped** (the MySQL-only test) |
| `tests/test_installation_backup_restore.py` | MySQL-only: real `mysqldump` contains the three tables and all three UUIDs; real restore returns the identical rows; `get_installation()` reads the same identity after the restore -- **skipped locally; passed on MySQL in CI run `43347276196`** |
| Existing tests updated | `tests/test_foundation.py` (table set +3), `tests/test_m5_migration.py` (head is now `4c7e2a9f1b38`) |
| Full suite, SQLite (local, Windows, Python 3.10, `.venv_new`) | **1429 passed, 51 skipped, 0 failed** (before O1: 1404 / 49) |
| MySQL 8.0 (local) | **not run** -- no `TEST_DATABASE_URL` on the development machine; MySQL evidence is the CI run above. CI's `test-mysql` job gains a guard: `tests/test_installation_migration.py` + `tests/test_installation_backup_restore.py` must report exactly `6 passed` (none skipped); confirmed locally that the guard fails on a SQLite-only run (`4 passed, 2 skipped`) |
| `git diff --check` | clean |

## Known limitations

- MySQL evidence (migration, constraints, backup/restore) comes from CI
  (run `43347276196`) only; nothing has been run against a local MySQL
  server or a real installation.
- Downgrading this revision discards the identity; there is no tool to
  re-create a specific identity other than restoring a backup.
- `public_id` immutability is partial: only direct ORM attribute assignment
  and `session.merge()` are blocked. Bulk ORM updates (`Query.update()`,
  `session.execute(sa.update(...))`, `bulk_update_mappings()`) and raw SQL
  can change it, and the database does not enforce immutability (verified
  during the O1 review). `get_installation()` validates only the format,
  not that it is the "original" value.
- Downgrading through this revision drops the identity even when an older
  revision further down the same downgrade (e.g. `e39e6dffcb5d`'s ledger
  pre-check) then refuses and the command fails (verified during the O1
  review); see `docs/DATABASE_SETUP_GUIDE.md` §12.1.
- `get_installation()` insists on exactly one organization and one branch
  -- correct for O1's one-database-per-branch model; a later milestone that
  stores more must revisit that check.

## Files changed

New: `app/models/installation.py`, `app/services/installation.py`,
`migrations/versions/4c7e2a9f1b38_add_local_installation_identity.py`,
`tests/test_installation.py`, `tests/test_installation_migration.py`,
`tests/test_installation_backup_restore.py`.
Changed: `app/models/__init__.py`, `app/cli.py`, `.github/workflows/ci.yml`,
`tests/test_foundation.py`, `tests/test_m5_migration.py`, `docs/STATUS.md`,
`docs/PROJECT_PROGRESS.md`, `docs/SECURITY.md`,
`docs/DATABASE_SETUP_GUIDE.md`.

---

# O2 — Organization Membership & Branch Assignment

Implemented 2026-11-13 on top of `ad2b34e` (O1 closed); commit `080fd5b`,
pushed to `origin/main` and verified by CI run `43356441796` (see
Verification). Records which staff and administrator
accounts belong to this installation's organization and which branch each
is assigned to. **It grants and revokes no access** -- that is O3.

## Concepts kept apart

| Concept | Where | O2 changes it? |
| --- | --- | --- |
| Login account | `users` | No -- no column, role, password, id or session version changes |
| Organization membership | `organization_memberships` | New |
| Branch assignment | `branch_assignments` | New |
| Role and permissions | `users.role` via `require_role` | No -- still the only authority (O3) |

## What this adds

| Table | Columns | Integrity |
| --- | --- | --- |
| `organization_memberships` | `id`, `organization_id` → `organizations` (RESTRICT), `user_id` → `users` (RESTRICT), `status` (`active`/`revoked`), `created_at`, `created_by_id`, `revoked_at`, `revoked_by_id` (both → `users`, SET NULL) | UNIQUE (`organization_id`, `user_id`); UNIQUE (`id`, `organization_id`) as a composite-key target; CHECK status allow-list; CHECK `status`/`revoked_at` agree |
| `branch_assignments` | `id`, `organization_id`, `membership_id`, `branch_id`, the same lifecycle columns | FK (`membership_id`, `organization_id`) → memberships and FK (`branch_id`, `organization_id`) → branches, both RESTRICT, so a cross-organization assignment cannot exist; UNIQUE (`membership_id`, `branch_id`); the same two CHECKs |
| `branches` (O1) | -- | + unique index `uq_branches_id_organization` (`id`, `organization_id`): a plain `CREATE UNIQUE INDEX`, no rebuild. Declared in `app/models/organization.py`; O1's model file is unchanged |

- **Migration `4f1d8b2c6a90`** (revises `4c7e2a9f1b38`): first checks that
  the database holds exactly one organization and one branch of it and
  otherwise stops before any DDL, changing nothing. Then creates the above,
  widens `ck_audit_logs_event_type` by six events, and backfills: every
  `admin` and `staff` account -- active or not, approved or pending,
  invited or not -- gets one active membership and one active assignment to
  the local branch (`created_by_id` NULL); `customer` accounts get neither.
  No owner is chosen and the backfill writes no audit row. A fresh database
  has no accounts, so no memberships, until `flask create-admin`.
- **Downgrade** deletes the six O2 audit events, restores the previous
  allow-list and drops the two tables and the index -- losing every
  membership, assignment and their revocation history. Re-upgrading
  backfills fresh rows (new ids, all active). Take and verify a backup
  first; the O1 note about an older revision refusing a downgrade after
  newer ones have already run applies here too.
- **Service `app/services/organization.py`:** `add_member`,
  `assign_branch`, `revoke_membership`, `reinstate_membership`,
  `revoke_assignment`, `reinstate_assignment` (each commits together with
  its audit rows, or rolls everything back on any exception -- including a
  failed audit write; status changes lock the row first); `list_members`
  and `check_consistency` (read-only). Revoking a membership revokes its
  active assignments in the same transaction; reinstating it restores none.
  Repeated revoke/reinstate is a no-op that writes nothing. Customers cannot
  be members; a revoked membership cannot be assigned; a branch of another
  organization is refused; the actor, when given, must be an active admin;
  a lost duplicate race becomes an `OrganizationError`.
- **Account creation:** `create_admin()` (the `flask create-admin` path),
  `invite_staff()` and `scripts/seed_demo.py` read the installation
  identity before writing any account and enroll the new staff/admin
  account in the same transaction as the account and its audit row, through
  `enroll_new_account()` (which never commits or rolls back itself).
  Without a valid identity, `create_admin()` and `invite_staff()` refuse
  (`RegistrationError` / `AccountError` carrying the identity message) and
  create nothing; `seed_demo` exits 1 without creating any demo account,
  membership or assignment, though it may already have seeded its
  idempotent categories and menu items, which it writes before the
  accounts. No path ever creates a staff/admin account outside the
  organization. Successful CLI output is unchanged.
- **Audit events:** `membership_created|revoked|reinstated`,
  `branch_assignment_created|revoked|reinstated` (`user_id` = acting admin,
  NULL for command-line paths; ids in metadata).
- **CLI `flask organization members`:** organization and branch, each
  member's account role and state (active / inactive / pending approval /
  invited), membership and assignment status, then consistency problems
  (staff/admin without a membership, a customer member, an active
  membership with no assignment, an active assignment under a revoked
  membership). Read-only; exit 1 when it finds a problem.
- **No** UI, write command, role, permission, owner, HQ link or
  synchronization. Login, `require_role` and `authorization.py` are
  untouched.

## Verification

**CI — the verification of record.** Commit
`080fd5b7b6b3cef7a4744cd9c57a4f87719cbd2b`, CI run `43356441796`:
**SUCCESS**, all four jobs green, **0 failed** in every job.

| Job | Result |
| --- | --- |
| Tests (MySQL 8.0), full suite | **1495 passed, 30 skipped, 0 failed** (O1: 1450 / 30). The +45 is exactly the O2 test count and the skip count is unchanged, so **all 45 O2 tests executed on MySQL**: the migration (fresh, populated backfill with existing data identical, refusal on an unexpected identity, downgrade and re-upgrade), the database constraints and the service |
| O2 organization-membership guard | **45 passed, 0 skipped** -- including both MySQL-only tests: the concurrent `add_member` race (exactly one membership; the loser gets `OrganizationError`) and MySQL's own enforcement of the composite foreign keys, unique keys, CHECKs and RESTRICT |
| O1 installation-identity guard | **6 passed** (unaffected by pinning O1's migration tests to O1's revision) |
| MySQL concurrency guard | **15 passed** |
| MySQL username-collation guard | **3 passed** |
| Tests (SQLite), full suite | **1467 passed, 58 skipped, 0 failed** (O1: 1424 / 56; +2 skips are the two MySQL-only O2 tests) |
| Tests (Redis rate limiter) | **passed** -- 23 Redis tests passed (guard requires exactly 23); in-memory limiter 60 and route 41 passed |
| Dependency audit (pip-audit) | **passed** |

Expected skips, none a test a guard requires: MySQL job (30) -- 23 Redis
tests, 5 AI-model tests, 1 known issue #32 migration test, 1
privilege-separation drill (needs `QJ_MYSQL_ADMIN_PASSWORD`); SQLite job
(58) -- 23 Redis tests, 30 MySQL-only tests (including the 2 O2 ones), 5
AI-model tests.

**Local runs before CI:**

| Run | Result |
| --- | --- |
| `tests/test_organization.py` (40; SQLite) | DB constraints (both uniques, cross-organization composite-FK rejection in both directions, status and revoked-consistency CHECKs, RESTRICT on user/membership/branch/organization); add/assign incl. pending and inactive staff, customer refused, duplicates refused, revoked membership refused, other-organization branch refused, non-admin actor refused, missing identity; revoke cascade, reinstate without assignments, assignment revoke/reinstate, reinstate under revoked membership refused, no-op repeats, failed audit write rolls back everything; `invite_staff`/`create_admin` enroll atomically, refuse without identity, leave nothing on failure; customer registration enrolls nobody; **revoked membership leaves staff and admin sign-in and role checks unchanged**; list/consistency/CLI; seed_demo enrolls staff and admin only, is idempotent, refuses without identity -- **39 passed, 1 skipped** (MySQL-only concurrent `add_member` race) |
| `tests/test_organization_migration.py` (5; SQLite) | fresh DB → zero memberships; populated installation (O1's seeded trading data plus admin, inactive admin, approved/pending/deactivated/invited staff, customers) → exactly the 6 staff/admin accounts, all active, one local-branch assignment each, every pre-existing table identical, ledger audit identical, no audit rows; downgrade drops only O2 objects and events, restores the allow-list, leaves everything identical; re-upgrade works; an extra branch or organization refuses the upgrade and changes nothing -- **4 passed, 1 skipped** (MySQL-only constraint test) |
| Existing tests adjusted | `test_foundation.py` (+2 tables); `test_m5_migration.py` (head); `test_installation_migration.py` (each `upgrade()` pinned to O1's own revision so it keeps testing O1 alone -- test-only, no O1 behaviour change); opt-in `installation_identity` fixture (new in `tests/conftest.py`, not autouse) on the account-creation tests in `test_create_admin.py`, `test_m4_account_security.py`, `test_demo_flow.py`, `test_ratelimit_routes.py` |
| Full suite, SQLite (local, Windows, Python 3.10, `.venv_new`) | **1472 passed, 53 skipped, 0 failed** (before O2: 1429 / 51) |
| MySQL 8.0 (local) | **not run** -- no `TEST_DATABASE_URL` locally; MySQL evidence is the CI run above. CI's `test-mysql` job gains a guard: both O2 files must report exactly `45 passed` (none skipped); confirmed locally that it fails on a SQLite-only run (`43 passed, 2 skipped`) |
| `git diff --check` | clean |

## Known limitations

- MySQL evidence comes from CI (run `43356441796`) only; nothing has been
  run against a local MySQL server or a real installation.
- Membership grants nothing: a revoked member signs in and works exactly as
  before until O3 makes permissions consult membership. There is no UI or
  write command, so revocation is reachable only from code.
- One installation holds one branch (O1), so a member can be assigned only
  to the local branch here. The schema is many-to-many; real multi-branch
  assignment needs HQ and synchronization (later milestones).
- Accounts inserted directly (tests' `make_user`, manual SQL) are not
  enrolled; `flask organization members` reports them.
- Lifecycle history is in the audit log only; a downgrade deletes it.
- The backfill counts every staff/admin account as an active member, even
  deactivated ones -- deliberate, since account flags still decide access.
- **The public service functions own the session transaction**
  (`add_member`, `assign_branch`, `revoke_membership`,
  `reinstate_membership`, `revoke_assignment`, `reinstate_assignment`): a
  success commits all pending session work, and a refusal, an error or a
  no-op rolls all of it back -- not only the organization rows. Callers
  must commit unrelated work first or use a separate clean session;
  otherwise it is committed early or silently discarded (confirmed in the
  O2 review). Same behaviour as `set_active`/`commit_with`; not enforced
  in code yet (a dirty-session guard can be added before O3 introduces
  callers). `enroll_new_account()`, used by the account-creation paths,
  never commits or rolls back.
- Only the duplicate-membership race is exercised on real MySQL. The
  duplicate-assignment race and concurrent revoke/reinstate rely on the
  unique keys and on `SELECT ... FOR UPDATE` (taken membership first, then
  assignment, everywhere), which SQLite ignores, so that locking has not
  been run under real concurrency (O2 review F3).
- `revoke_membership()` on a membership that is already revoked is a no-op
  even if an assignment under it is still active -- a state only raw SQL
  can produce. `flask organization members` reports it and
  `revoke_assignment()` fixes it (O2 review F4).
- `flask create-admin` handles `RegistrationError` and database errors
  only; an `OrganizationError` from enrollment would print a traceback. It
  cannot occur for a new admin account (the role is allowed and the
  account cannot already be a member) (O2 review F5).

## Files changed

New: `app/models/organization.py`, `app/services/organization.py`,
`migrations/versions/4f1d8b2c6a90_add_organization_membership.py`,
`tests/test_organization.py`, `tests/test_organization_migration.py`.
Changed: `app/models/__init__.py`, `app/models/audit_log.py`, `app/cli.py`,
`app/services/accounts.py`, `app/services/auth.py`, `scripts/seed_demo.py`,
`.github/workflows/ci.yml`, `tests/conftest.py`, `tests/test_foundation.py`,
`tests/test_m5_migration.py`, `tests/test_installation_migration.py`,
`tests/test_create_admin.py`, `tests/test_m4_account_security.py`,
`tests/test_demo_flow.py`, `tests/test_ratelimit_routes.py`,
`docs/STATUS.md`, `docs/PROJECT_PROGRESS.md`, `docs/SECURITY.md`.

---

# O3.1 — Authorization Regression Baseline (test-only)

Implemented 2026-11-13 on top of `8b815d1` (O2 closed); commit `7252adb`,
pushed to `origin/main` and verified by CI run `43434000168` (see
Verification). The first step of O3, which will replace global-role checks
(`users.role` via `require_role`) with organization and branch permissions.
O3.1 **records** how authorization behaves today, so a later O3 step that
widens or drops a check by accident fails a test. It does not prescribe the
future permission matrix and **changes no production behaviour**: no
application code, model, migration, template, configuration, decorator or
permission constant was added or changed. O3 permission enforcement has
not started.

## What this adds

| File | Tests | Pins |
| --- | --- | --- |
| `tests/authz_baseline_world.py` | helper, not a test module | One realistic installation per test, built in the ordinary test database: the O1/O2 identity rows, one account per access class plus a second customer and separate target accounts, a menu item, an ingredient, two tables, orders placed through the real `checkout()` (one paid through `record_ledger_payment`, so it can be refunded) and reservations for two customers. Passwords are hashed once per process. `sign_in()` creates exactly the session `login_user` creates (user id + session version) |
| `tests/test_authz_baseline_routes.py` | 809 | **Route inventory:** all 91 served (URL rule, method) pairs -- 71 application URL rules plus Flask's static rule -- each with exactly one row, compared with the live URL map, so adding, removing or re-methoding a route fails until the baseline is updated. **Matrix:** every pair against eight account classes (728 cases), each with valid data and its own fresh database; an allowed request must reach the route's own success response, and a denial must be the gate's (302 to `/login?next=...`, an HTML 403, an ownership 404, or a redirect to `/account/` for the signed-out-only pages). An inactive or pending account's session must also be cleared. **Effects:** 17 POST routes redirect the same way whether the operation succeeded or a business rule refused it; for those, the change is read back from the database, so it must have happened when the class is allowed and must not have happened when it is denied. **Complements:** JSON 401 for all 72 protected pairs and JSON 403; the dashboard is chosen by global role (revenue figures on the admin dashboard only); staff reach any order through `/staff/orders/<id>` while the customer routes stay ownership-scoped; a signed-in `POST /login` does not switch accounts; the three role values |
| `tests/test_authz_baseline_services.py` | 47 | Sign-in through the real login form by account class and portal (10 cases); sessions ending on deactivation and on revoked staff approval; customer ownership of orders and reservations with two customers (including the service-level ownership check on cancellation); the services' own checks, each asserted by its exact refusal message (discount role and staff cap, restaurant profile, stock adjustment, menu availability, the two order-entry wrappers, staff invitation, password-reset rules, activation rules, the last active admin, O2 membership actors); and the `test_gap_*` findings below |

Account classes (`CLASSES`): anonymous, customer, staff, admin, inactive
staff, inactive admin, pending staff, and **pending admin** (an ADMIN with
`staff_approved = false`, as `flask create-admin` creates every admin). The
current gate treats inactive accounts and pending staff as anonymous (their
session is cleared) and a pending admin as a full admin.

**Gap findings** (`test_gap_*`): the call is asserted to *succeed* for an
actor the route would refuse. The route is the only gate today. A later O3
milestone that adds the missing check must change the matching test on
purpose, never delete it silently:

- `record_ledger_payment` and `refund_ledger_payment` accept any actor
  (refunds are ADMIN-only at the route);
- `update_settings` (tax rate, staff discount cap) accepts any actor;
- `record_movement` checks the role only for adjustments, so any actor can
  record a purchase;
- `update_order_status` validates the transition, not the actor;
- the shared core `checkout()` checks no role (the two wrappers do);
- `create_table`, `update_table`, `update_reservation_status`,
  `save_ingredient` and `set_recipe` take no actor at all;
- any admin may issue a reset code for another admin, or deactivate
  another admin while one other active admin remains (O3 Task 1, R1 and
  R2);
- the account services check the actor's role but not that the actor is
  active;
- staff approval and revocation live in the route
  (`admin_staff._set_approval`), with no service function and no actor.

## Verification

**CI — the verification of record.** Commit
`7252adbd7dcdfcd7b291cf1a6bfeae6c14139de0`, CI run `43434000168`:
**SUCCESS**, all four jobs green, **0 failed** in every job.

| Job | Result |
| --- | --- |
| Tests (MySQL 8.0), full suite | **2351 passed, 30 skipped, 0 failed** (O2: 1495 / 30). The +856 is exactly the O3.1 test count and the skip count is unchanged, so **all 856 O3.1 tests executed on MySQL** |
| O2 organization-membership guard | **45 passed** |
| O1 installation-identity guard | **6 passed** |
| MySQL concurrency guard | **15 passed** |
| MySQL username-collation guard | **3 passed** |
| Tests (SQLite), full suite | **2323 passed, 58 skipped, 0 failed** (O2: 1467 / 58) |
| Tests (Redis rate limiter) | **passed** -- 23 Redis tests passed (guard requires exactly 23); in-memory limiter 60 and route 41 passed |
| Dependency audit (pip-audit) | **passed** |

The expected skips are unchanged from O2 (MySQL job 30, SQLite job 58).

**Local runs before CI:**

| Run | Result |
| --- | --- |
| The two O3.1 test files (SQLite) | **856 passed** (809 + 47), re-run immediately before the commit |
| Full suite, SQLite (local, Windows, Python 3.10, `.venv_new`) | **2328 passed, 53 skipped, 0 failed** (before O3.1: 1472 / 53) |
| Mutation checks (in memory, scratch plugins outside the repository) | Removing the `/admin/audit` gate, widening refunds to STAFF, and dropping customer order ownership failed **12** cases, exactly the expected ones. A simulated service-level refusal of the order-status and refund services for allowed roles failed **5** cases, exactly the allowed classes; before the review's effect checks it would have passed unnoticed |
| MySQL 8.0 (local) | **not run** -- no `TEST_DATABASE_URL` locally; MySQL evidence is the CI run above |
| `git diff --check` | clean |

## Known limitations

- **Pending ADMIN semantics are not resolved.** `staff_approved = false`
  blocks only STAFF. An ADMIN in that state, which includes every admin
  `flask create-admin` creates, has full admin access, and O3.1 pins that as
  existing behaviour. The approved O3 policy says pending accounts get no
  workforce access and the O3 migration refuses pending workforce accounts.
  Read literally for ADMIN, that would refuse or lock out every existing
  admin. The meaning of "pending" for ADMIN must be decided before O3
  enforces membership.
  *Resolved 2026-11-14:* pending applies to STAFF only; an active ADMIN is
  eligible whatever `staff_approved` says. The O3 migration does not refuse
  pending workforce accounts (this supersedes the wording above). See
  `docs/STATUS.md` "Pending STAFF and ADMIN eligibility".
- The gap tests record missing service-level checks; O3.1 fixes none of
  them.
- The mutation plugins live outside the repository, so that evidence can't
  be reproduced from the repository.
- The route matrix shares one app context per test (known issue #29). Only
  the cart's preparatory request runs before the measured one, and it does
  not cache the current user; if that changed, signed-in classes would fail
  loudly rather than pass wrongly.
- The 856 tests lengthen CI: the MySQL job took about 27 minutes (O2: about
  18) against its 45-minute timeout.
- MySQL evidence comes from CI only; nothing was run against a local MySQL
  server or a real installation.

## Files changed

New: `tests/authz_baseline_world.py`, `tests/test_authz_baseline_routes.py`,
`tests/test_authz_baseline_services.py`. No existing file changed in the
O3.1 commit. Documentation closure: `docs/STATUS.md`,
`docs/PROJECT_PROGRESS.md`.

## Next

**O3.2 — Permission Foundation.** Not started; it waits for review and
explicit approval.

---

# O3.2 — Permission Foundation

Implemented 2026-11-13 on top of `cb0107a` (O3.1 closed); commit `f477f1a`,
pushed to `origin/main` and verified by CI run `43450199986` (see
Verification). Adds the permission layer O3 will authorize through, **without
using it anywhere**: every route and service still authorizes through
`require_role` / `login_required` / `customer_required` and its own checks,
so the O3.1 baseline passes unchanged. No membership enforcement, schema
change, migration or production behaviour change.

## What this adds

One module, `app/utils/permissions.py`:

| Part | What it is |
| --- | --- |
| Catalog | `Permission`: **26** unique, stable identifiers (`enum.unique`, so a duplicated value fails at import). Defining a permission grants it to nobody. `PERMISSION_SCOPES` tags each one organization- or branch-scoped; scope is not evaluated yet, because an installation has one branch (O1) |
| Context | `AuthContext`: frozen, slotted, hashable. Fields: `user_id`, `global_role`, `is_active`, `staff_approved`, plus `organization_id`, `branch_id`, `organization_role` and `branch_role`, which are `None` unless a caller supplies them. Loosely typed values are refused (`TypeError`). `auth_context_for_user(user)` builds it from the `User` row; `current_auth_context()` builds it through `get_current_user()`, so the session, deactivation, pending-staff and session-version rules apply exactly as today. Never stored in the session; nothing is taken from request data |
| Evaluation | `has_permission(context, permission)` / `permissions_for(context)`. True only for a real, eligible context holding a `Permission` member. Denied: no context (or a non-context such as a `User` row), an unknown identifier, a raw string even when spelled like a real permission, an inactive account, a pending STAFF account |
| Compatibility grants | `COMPATIBILITY_GRANTS`, per global role, derived from today's route gates and service checks -- not the final O3 policy (see below) |
| Membership roles | `OrganizationRole` (owner, admin) and `BranchRole` (manager, staff), the approved O3 roles. No storage; `ORGANIZATION_ROLE_GRANTS` and `BRANCH_ROLE_GRANTS` are **empty**, so a role in a context, even one set by hand, grants nothing |
| Service helper | `require_permission(context, permission)`: returns, or raises `PermissionDenied` (carrying the permission). Deliberately not a `ValidationError`, which routes catch and turn into a flash and redirect |
| Route helper | `@permission_required(permission)`: the same responses as `require_role` (login redirect with `next` or JSON 401; HTML or JSON 403). A non-`Permission` argument is a `TypeError` when the route is defined |

**Compatibility grants** (each commented in the code with the route or
service it comes from):

- **STAFF (10):** `orders.view`, `orders.manage`, `payments.record`,
  `discounts.apply`, `tables.operate`, `reservations.manage`, `menu.view`,
  `menu.availability`, `inventory.view`, `inventory.record`.
- **ADMIN:** the STAFF set plus 14: `refunds.create`, `payments.view`,
  `settings.pricing.manage`, `branch.profile.manage`, `tables.manage`,
  `menu.manage`, `inventory.adjust`, `inventory.manage`, `reports.view`,
  `audit.view`, `accounts.manage`, `organization.members.manage`,
  `organization.admins.manage` (an admin may reset or deactivate another
  admin today) and `branch.members.manage` (the O2 assignment services).
- **CUSTOMER:** none; customers stay on ownership checks.
- **Granted to no role:** `organization.view` (no such capability exists
  today) and `organization.owner.manage` (no owner exists).

**`settings.pricing.manage`.** `/admin/settings` edits only the tax rate and
the staff discount cap (the one-row `pricing_settings` table,
`update_settings`), so the permission is named for that capability, not for
general settings (none exists) and not as `pricing.manage`, which could be
read as covering menu item prices (`menu.manage`). It is **branch-scoped**:
the row lives in each branch's own database and applies only to that
branch's orders, like the restaurant profile (`branch.profile.manage`).
Changed from the first draft (`pricing.manage`, organization scope) in the
O3.2 review.

**Eligibility** (`AuthContext.is_eligible`) reproduces today's rule exactly:
active, and not a STAFF account awaiting approval. `staff_approved` is not
consulted for ADMIN, so an ADMIN with `staff_approved = false` keeps the
ADMIN grants, as it keeps ADMIN access today.

## Verification

**CI — the verification of record.** Commit
`f477f1abf2b9673d90503273e8750e79f4e2a729`, CI run `43450199986`:
**SUCCESS**, all four jobs green, **0 failed** in every job.

| Job | Result |
| --- | --- |
| Tests (MySQL 8.0), full suite | **2899 passed, 30 skipped, 0 failed** (O3.1: 2351 / 30). The +548 is exactly the O3.2 test count and the skip count is unchanged, so **all 548 O3.2 tests executed on MySQL** |
| O2 organization-membership guard | **45 passed** |
| O1 installation-identity guard | **6 passed** |
| MySQL concurrency guard | **15 passed** |
| MySQL username-collation guard | **3 passed** |
| Tests (SQLite), full suite | **2871 passed, 58 skipped, 0 failed** (O3.1: 2323 / 58) |
| Tests (Redis rate limiter) | **passed** -- 23 Redis tests passed (guard requires exactly 23); in-memory limiter 60 and route 41 passed |
| Dependency audit (pip-audit) | **passed** |

The expected skips are unchanged from O3.1 (MySQL job 30, SQLite job 58).

**Local runs before CI:**

| Run | Result |
| --- | --- |
| `tests/test_permissions.py` (SQLite) | **548 passed**: pinned identifiers and uniqueness; context immutability, type checks and construction from every O3.1 account class; exact ADMIN, STAFF and CUSTOMER grants; pending admin keeps the ADMIN grants and pending staff hold nothing; unknown and raw identifiers, missing or fake contexts and inactive accounts denied; every combination of global, organization and branch role holds no more than its global role; both helpers; and compatibility -- every O3.1 workforce route (54) mapped to a permission, `has_permission` agreeing with the O3.1 pinned outcome for every route and all 8 classes, the services that check roles themselves agreeing when called for real, and `@permission_required` answering exactly like `require_role` for all 8 classes, HTML and JSON |
| O3.1 baseline (both files, unchanged) | **856 passed** |
| Full suite, SQLite (local, Windows, Python 3.10, `.venv_new`) | **2876 passed, 53 skipped, 0 failed** (before O3.2: 2328 / 53) |
| Mutation checks (in memory, scratch plugin outside the repository) | Seven simulated faults, each caught: STAFF granted `tables.manage` (5 failures), ADMIN losing refunds (3), eligibility ignored (116), pending admin denied (59), owner granting everything (10), raw strings accepted (1), the route helper answering 403 to anonymous requests (16) |
| MySQL 8.0 (local) | **not run** -- no `TEST_DATABASE_URL` locally; MySQL evidence is the CI run above |
| `git diff --check` | clean |

## Known limitations

- **Nothing uses the permission layer yet.** No route or service has been
  moved onto it; that is later O3 work. Until then the compatibility grants
  only state today's behaviour, checked by tests against the O3.1 baseline.
- **Pending ADMIN semantics are still not resolved** (see O3.1). O3.2
  preserves today's behaviour: `staff_approved` decides eligibility for
  STAFF only. What "pending" means for ADMIN must be decided before O3
  enforces membership.
  *Resolved 2026-11-14:* pending applies to STAFF only; an active ADMIN is
  eligible whatever `staff_approved` says, which is exactly O3.2's rule. The
  O3 migration does not refuse pending workforce accounts (this supersedes
  the wording in O3.1). See `docs/STATUS.md`.
- The organization and branch roles grant nothing and have no storage; the
  role policy is not implemented.
- `AuthContext` does not resolve the organization and branch ids itself.
  The lookup it would use, `get_installation()`, rolls the database session
  back on errors, which could discard a caller's pending work; no O3.2
  decision needs the ids, so callers pass them explicitly.
- The route-to-permission mapping exists only in `tests/test_permissions.py`,
  to prove the compatibility grants; which permission each route checks
  becomes real only when routes move onto the layer.
- `@permission_required` reuses the private `_unauthorized` and
  `_forbidden` helpers from `app/utils/authorization.py`, so its responses
  cannot drift from `require_role`'s.
- The new tests clear `g.current_user` before each request because of known
  issue #29 (one app context per test).
- The MySQL CI job took about 28 minutes against its 45-minute timeout.
- MySQL evidence comes from CI only; nothing was run against a local MySQL
  server or a real installation.

## Files changed

New: `app/utils/permissions.py`, `tests/test_permissions.py`. No existing
file changed in the O3.2 commit. Documentation closure: `docs/STATUS.md`,
`docs/PROJECT_PROGRESS.md`.

## Next

**O3.3 — the next step of the approved O3 implementation sequence.** Not
started; it waits for review and explicit approval. O3 as a whole is not
complete.

---

# O3.3 — Membership Roles (storage and backfill)

Implemented 2026-11-14 on top of `98ea31e` (O3.2 closed); commit `add6005`,
whose first CI run (`43596369223`) failed on MySQL (see "First CI run"
below); corrected in commit `025ed55`, pushed to `origin/main` and verified
by CI run `43602384705` (see Verification). **O3.3 is closed.** Stores the
approved O3 membership roles on the O2 rows and backfills them, **without
enforcing anything**: no route, service, eligibility rule or permission check
changed, and the role grant maps stay empty, so a stored role grants nothing.

## Approved decisions

- **Eligibility policy (2026-11-14):** `staff_approved` applies to STAFF
  only; pending STAFF are ineligible until approved; an active ADMIN is
  eligible whatever `staff_approved` says; inactive accounts never are;
  customers are never members. Unchanged in code (it is O3.2's rule).
- **D1** pending, inactive and invited STAFF are backfilled
  (`branch_role = 'staff'`) and never make the migration refuse.
- **D2** an ADMIN or STAFF account without a membership refuses the
  migration; none is created.
- **D3** ADMIN assignments get `branch_role = NULL`; no manager is inferred.
- **D4** the CHECK allows `'owner'`; nothing writes it (owner designation is
  a later, CLI-only milestone).
- **D5/D6** every membership -- any status, ADMIN or STAFF -- needs an
  assignment row to the local branch. Evidence for ADMIN: every creation
  path writes both rows (`enroll_new_account`, the O2 backfill),
  `check_consistency()` already reported an ADMIN's missing assignment
  (`tests/test_organization.py::test_consistency_check_reports_each_kind_of_gap`),
  and revocation never deletes rows.
- **D7** an active assignment under a revoked membership refuses.
- **D8** no repair command; refusal messages name the problem, the ids and
  the fix; recovery is documented (`docs/DATABASE_SETUP_GUIDE.md` §11.1).

## What this adds

| Part | What it is |
| --- | --- |
| Schema | `organization_memberships.organization_role` VARCHAR(16) NULL with `ck_organization_memberships_organization_role`, and `branch_assignments.branch_role` VARCHAR(16) NULL with `ck_branch_assignments_branch_role`. Each CHECK accepts only the exact lowercase values (`owner`/`admin`; `manager`/`staff`) or NULL, with **dialect-specific text**: SQLite `organization_role IN ('owner', 'admin')` (SQLite compares bytes by default); MySQL `CAST(organization_role AS BINARY) IN ('owner', 'admin')` (likewise for `branch_role`), because MySQL compares with the column's collation -- `utf8mb4_unicode_ci` in production, `utf8mb4_0900_ai_ci` on a default server -- which is case- and accent-insensitive (and PAD SPACE for `unicode_ci`). The model declares both (`role_check_sql`, `ddl_if(dialect=...)`), so `create_all` emits the same text as the migration for each dialect. No index, foreign key or audit event |
| Enums | `OrganizationRole` and `BranchRole` now live in `app/models/organization.py`; `app/utils/permissions.py` imports them, so its existing imports name the same classes |
| Migration `9a3e6c1d7b54` | Validates (R1--R9, read-only, LEFT JOINs) before any DDL; adds each column with one `ALTER TABLE` carrying its CHECK; backfills with two UPDATEs; verifies the result and that no id, row or lifecycle value changed, in the transaction Alembic stamps the version in |
| Services | `enroll_new_account`, `add_member` and `assign_branch` write the role the account's global role implies (`organization_role_for` / `branch_role_for`); reinstating keeps it. Signatures and transaction ownership unchanged |
| Consistency / CLI | New `check_consistency` kinds: `role_mismatch`, `unexpected_owner`, `membership_without_assignment` (a revoked membership with no assignment row; `missing_assignment` still covers active ones). `flask organization members` prints each membership's organization role and each assignment's branch role, and still exits 1 on a problem |

**Refusals (R1--R9),** all reported at once, nothing changed: R1 not
exactly one organization with one branch of it; R2 an ADMIN/STAFF account
without a membership (any state); R3 a membership whose user is missing or
not ADMIN/STAFF; R4 a membership outside the local organization; R5 an
orphan assignment; R6 an assignment whose organization or branch does not
match its membership or the installation; R7 a membership with no
assignment row to the local branch; R8 an active assignment under a revoked
membership; R9 a role column or CHECK name already present.

**Why one `ALTER TABLE` per column, no batch mode.** SQLite's `ALTER TABLE`
cannot add a standalone, table-level CHECK constraint to an existing table
(there is no `ADD CONSTRAINT`); Alembic does that by rebuilding the table
(batch mode), and rebuilding `organization_memberships` fails once
`branch_assignments` rows reference it (the app enables SQLite foreign keys
on every connection, migrations included). SQLite *can*, however, add a new
column together with a column-level CHECK in a plain `ALTER TABLE ... ADD
COLUMN ... CONSTRAINT ... CHECK (...)`, with no rebuild -- which is what
this migration does. On MySQL the column and its CHECK are one atomic
`ALTER TABLE ... ADD COLUMN ..., ADD CONSTRAINT ...`.

**Partial DDL.** Each `ALTER TABLE` commits on its own on both backends
(MySQL implicitly; SQLite because pysqlite opens no transaction for DDL),
while the backfill, its verification and the version stamp roll back
together. A failure after the first ALTER leaves state X
(`organization_role` only, all NULL, version `4f1d8b2c6a90`); a failure in
the backfill or its verification leaves state Y (both columns, all NULL,
same version). On SQLite both were recorded through the real Flask-Migrate
`env.py` (see Verification). R9 refuses a retry; the migration never drops
a column it finds. Recovery: `docs/DATABASE_SETUP_GUIDE.md` §11.1.

**Downgrade** removes the two columns and CHECKs -- one `ALTER TABLE` per
table, `DROP CHECK` + `DROP COLUMN` on MySQL, `DROP COLUMN` on SQLite
(the column-level CHECK goes with it) -- skipping a table already fully
downgraded so an interrupted downgrade can be re-run. It refuses, dropping
nothing, if a column and its CHECK disagree or an `owner`/`manager` value
exists. Memberships, assignments and lifecycle data are untouched;
re-upgrading recomputes identical roles.

## Verification

**CI — the verification of record.** Commit
`025ed55d2526e9fb898b5bf8c0712a04f4cb0b24`, CI run `43602384705`:
**SUCCESS**, all four jobs green, **0 failed** in every job.

| Job | Result |
| --- | --- |
| Tests (MySQL 8.0), full suite | **2983 passed, 30 skipped, 0 failed** (O3.2: 2899 / 30). The +84 is exactly the O3.3 test count and the skip count is unchanged, so **all 84 O3.3 tests executed on MySQL** |
| O3.3 membership-role guard | **84 passed, 0 skipped** (the guard requires exactly 84): the four MySQL-only tests -- exact-value CHECK enforcement with the atomic `DROP CHECK` + `DROP COLUMN` downgrade, migrated vs model-created CHECKs stored identically, a schema-wide leftover CHECK name, a column without its CHECK on downgrade -- and, on MySQL, the exact-value rejections (case, accent, trailing space), R1--R9 with orphan rows written under `FOREIGN_KEY_CHECKS=0`, the populated backfill, partial-failure states X and Y with their recovery and retry, downgrade with its refusals and retry, and the repair service calls on a migrated database |
| O2 organization-membership guard | **45 passed** |
| O1 installation-identity guard | **6 passed** |
| MySQL concurrency guard | **15 passed** |
| MySQL username-collation guard | **3 passed** |
| Tests (SQLite), full suite | **2951 passed, 62 skipped, 0 failed** (O3.2: 2871 / 58) |
| Tests (Redis rate limiter) | **passed** -- 23 Redis tests passed (guard requires exactly 23); in-memory limiter 60 and route 41 passed |
| Dependency audit (pip-audit) | **passed** |

The full-suite skips are expected and unrelated to O3.3's own coverage:
MySQL job 30, unchanged from O3.2 (23 Redis tests, 5 AI-model tests, 1 known
issue #32 migration test, 1 privilege-separation drill); SQLite job 62 =
O3.2's 58 plus the four MySQL-only O3.3 tests. The O3.3 guard is separate
and requires **zero** skips: it ran all 84 O3.3 tests on MySQL and every one
passed. The MySQL job took about 27 minutes against its 45-minute timeout.

**First CI run (commit `add6005`, run `43596369223`): failed on MySQL.**
SQLite, Redis and the dependency audit passed; `test-mysql` reported
`4 failed, 2965 passed, 30 skipped, 10 errors`, so its guard steps did not
run. All other O3.3 tests passed on MySQL -- R1--R9 (orphans written with
`FOREIGN_KEY_CHECKS=0` included), the populated backfill, states X and Y
with recovery and retry, downgrade and its refusals -- and every O1/O2 test
passed within the suite. Three causes, corrected in commit `025ed55` and
verified by CI run `43602384705` (above):

1. **The five repair tests errored at setup** (`Table ... organizations
   doesn't exist`): they used the shared `app` fixture (`create_all`), but
   on MySQL conftest also wipes the shared schema before each test of a
   "migration" module, and the wipe ran after `create_all`. They now build
   their database through the real migrations, on the module's scratch
   database.
2. **The leftover-CHECK-name test's own setup failed**: MySQL refuses a
   CHECK on an AUTO_INCREMENT column (3818). It now plants
   `CHECK (name <> '')`.
3. **MySQL accepted `'Admin'` and `'Staff'`**: the CHECKs were the generic
   `col IN (...)`, which MySQL evaluates with the column's case-insensitive
   collation. Approved fix (option B, exact canonical values only): the
   MySQL CHECKs compare bytes, `CAST(col AS BINARY) IN (...)`, while
   SQLite keeps `col IN (...)`; both reject case, accent and trailing-space
   variants. Tests now assert the same exact-value rules on both backends,
   plus a MySQL-only check that the migrated and model-created CHECKs are
   stored identically. O3.3 tests 75 -> 84; CI guard 84.

The local runs below are SQLite only; the MySQL evidence is the CI run of
record above.

**Local runs (Windows, Python 3.10.11, SQLite 3.40.1, `.venv_new`):**

| Run | Result |
| --- | --- |
| `tests/test_membership_roles.py` | **44 passed**: role enums defined once and re-exported; the fixed rule; roles written by `create_admin` (a pending admin), `invite_staff`, `seed_demo`, `add_member` / `assign_branch` for six account states; reinstating keeps roles; no path writes `owner` / `manager`; both CHECKs reject 14 bad values -- other roles, case variants (`Admin`, `ADMIN`, `Staff`, `STAFF`), accented and trailing-space variants, `''` -- and accept their exact values and NULL; the model and the migration emit the same CHECK text for SQLite and for MySQL (compiled offline, both dialects); the new consistency kinds; CLI output and exit 1; empty grant maps; stored roles change no permission or eligibility for any account state |
| `tests/test_membership_roles_migration.py` | **36 passed, 4 skipped** (the four MySQL-only tests): fresh; populated (13 workforce accounts in every state, every lifecycle variant, trading data) -- exact roles, ids and lifecycle identical, every other table and the ledger audit identical, no audit row, **no table rebuilt** (unchanged `sqlite_master` root pages), foreign keys valid, eligibility per the approved policy; R1--R9 each refused with ids and fix, nothing changed, through the real Flask-Migrate command as well as directly -- including orphans written with SQLite foreign keys off (missing user, missing organization, deleted membership, mismatched or missing branch); all problems reported at once; the documented service repairs with `actor`; the backfill verification catching wrong roles, changed rows and an orphan; one `ALTER TABLE` per table each way with nothing unrelated changed; downgrade/re-upgrade recomputing identical rows; downgrade refusing `owner`/`manager`; an interrupted downgrade completing on re-run |
| Partial DDL on SQLite, through `migrations/env.py` | **Recorded:** a failure at the second `ALTER TABLE` leaves state X (`organization_role` with its CHECK, `branch_role` absent, all NULL, version `4f1d8b2c6a90`); a failure in the backfill verification leaves state Y (both columns, all NULL, same version). In both, a retry is refused by R9 and drops nothing; restoring the pre-upgrade file copy returns the identical O2 schema and data; the retry then succeeds |
| Mutation checks (temporary edits to the migration file, restored and SHA-256-verified) | Each caught: staff backfill skipped (9 failures), R5 with an inner join (2), R7 ignoring revoked memberships (4), downgrade not skipping a finished table (1), R9 removed (4) |
| O3.1 baseline (both files, unchanged) | **856 passed** |
| O1 guard files / O2 guard files | 6 collected (4 passed, 2 MySQL-only skipped) / 45 collected (43 passed, 2 MySQL-only skipped) -- both guard counts unchanged |
| O3.3 guard on a SQLite-only run | `80 passed, 4 skipped` -- the guard's `^84 passed` fails, as intended |
| `tests/test_migrations.py` (chain, model/migration schema comparison, full round trip) | **4 passed** |
| Full suite, SQLite | **2956 passed, 57 skipped, 0 failed** (3013 tests; O3.2: 2876 / 53 -- +80 passed, +4 MySQL-only skips) |
| MySQL 8.0 (local) | **not run** -- no `TEST_DATABASE_URL` locally |
| `git diff --check` | clean |

## Known limitations

- **MySQL evidence comes from CI only** (run `43602384705`, MySQL 8.0);
  nothing has been run against a local MySQL server or a real installation.
- The MySQL CI job took about 27 minutes (O3.2: about 28) against its
  45-minute timeout.
- **The documented repairs were verified on the previous release (SQLite
  only).** In the final O3.3 review, the exact O3.2 commit `98ea31e` was
  extracted to an isolated directory (`git archive`; the working tree was not
  touched) and migrated a temporary SQLite database to its own head
  `4f1d8b2c6a90`. Using that release's actual O2 services and the guide's own
  import line (`docs/DATABASE_SETUP_GUIDE.md` §11.1), the R2, R7 (active), R7
  (revoked: reinstate, assign, revoke) and R8 repairs were applied with
  `actor=`: **all 24 recovery checks passed** -- the O3.3 pre-DDL checks
  refused exactly R2, R7, R7 and R8 beforehand and found nothing afterwards;
  every call returned the documented value; the session was clean before
  each call, and a no-op call was confirmed to discard an unrelated pending
  change (the transaction-ownership warning); the expected eight audit
  events were written in order, all naming the actor; the previous
  release's `check_consistency()` was clean. The repaired database then
  **upgraded successfully to O3.3** (`9a3e6c1d7b54`) with the O3.3 code:
  correct roles, revoked rows still revoked, lifecycle unchanged,
  `check_consistency()` clean. The O3.3 test suite separately exercises the
  same calls on the head schema. The previous-release run was SQLite
  only; on MySQL, CI run `43602384705` verified the partial-failure states
  and their recovery, and the same repair service calls on the O3.3 code
  against a migrated database, but not the previous release itself.
- **`flask organization members` is not a sufficient pre-check.** The same
  review found that the previous release's command reports OK for R6 (an
  assignment to a missing branch) and for R7 (a revoked membership with no
  assignment row), and crashes on R3 (a membership whose user row is
  missing; `check_consistency` reads the missing user -- the same code in
  O3.3). The guide (§11.1) treats it as a diagnostic only; the migration's
  R1--R9 checks are the authoritative gate.
- **The R7 revoked-membership repair** (reinstate, assign, revoke) replaces
  the membership's `revoked_at` / `revoked_by_id` with the repair's; the
  original revocation stays in the audit log only if it went through the
  service. Restoring a backup is the alternative.
- R1 and R3--R6 have no service fix; they need a verified backup restore.
- `check_consistency` does not look for orphan rows (an assignment whose
  membership is gone); the migration's R5 does.
- `tests/test_organization_migration.py` can no longer call the O2 services
  after its O2-only upgrade (the models map the new columns); it now checks
  O2's four consistency rules and writes its revocation in SQL.
- Stored roles grant nothing; enforcement is a later O3 milestone.

## Files changed

New: `migrations/versions/9a3e6c1d7b54_add_membership_roles.py`,
`tests/test_membership_roles.py`, `tests/test_membership_roles_migration.py`.
Changed: `app/models/organization.py`, `app/models/user.py` (comment),
`app/utils/permissions.py` (enums imported; docstrings),
`app/services/organization.py`, `app/cli.py`, `.github/workflows/ci.yml`,
`tests/test_organization_migration.py`, `tests/test_m5_migration.py`,
`docs/STATUS.md`, `docs/PROJECT_PROGRESS.md`, `docs/SECURITY.md`,
`docs/DATABASE_SETUP_GUIDE.md`. Correction commit `025ed55` (after the first
CI run): `app/models/organization.py`,
`migrations/versions/9a3e6c1d7b54_add_membership_roles.py`,
`tests/test_membership_roles.py`, `tests/test_membership_roles_migration.py`,
`.github/workflows/ci.yml`, `docs/STATUS.md`, `docs/PROJECT_PROGRESS.md`.
Documentation closure: `docs/STATUS.md`, `docs/PROJECT_PROGRESS.md`.

## Next

**O3.4 — the next step of the approved O3 implementation sequence.** Not
started; it waits for review and explicit approval. O3 as a whole is not
complete.

---

# O3.4 — Membership-aware Authorization Context

Implemented 2026-11-14 on top of `272da9b` (O3.3 closed); commit `616af27`,
whose first CI run (`43847697588`) failed two MySQL tests (see "First CI
run" below -- a transaction-ordering defect in the test, not in the
resolver); corrected in commit `13c0589`, pushed to `origin/main` and
verified by CI run `43855550400` (see Verification). **O3.4 is closed**
(2026-11-16). Adds a resolver that builds the `AuthContext` from the account's
real organization membership and branch assignment. **Context resolution
only**: nothing calls it yet, and no grant, decorator, route, service,
login, session or customer rule changed, so no one's access changed.

## Approved decisions

- **D1** a new resolver in `app/services/auth_context.py`;
  `auth_context_for_user()` and `current_auth_context()` stay as they are
  (membership-blind, as `tests/test_permissions.py` pins them). Which
  checks move onto the resolved context is a later, enforcement milestone.
- **D2** an eligible workforce account whose organization context cannot be
  trusted raises `WorkforceContextError` -- never a context, because any
  context for an eligible account still carries its global-role
  compatibility grants (a silent fallback), and never `None`, which would
  read as "signed out".
- **D3** customers and ineligible accounts get the existing global-only
  context, with no workforce lookup.
- **D4** no membership or assignment status fields on `AuthContext`: a
  resolved workforce context implies both are active.
- **D5** a stored `owner` role is rejected; owner designation is a later
  milestone.

## What this adds

| Part | What it is |
| --- | --- |
| `resolve_auth_context(user)` | The account's context from the current database state |
| `current_resolved_auth_context()` | The same for the signed-in user, through `get_current_user()` unchanged; `None` when that returns `None` |
| `WorkforceContextError` | Raised to fail closed; `code` names the reason, the message carries ids only |
| `local_organization_and_branch_ids()`, `workforce_context()` | The rules as pure functions over the two queries' rows (so states the database constraints prevent can be tested too) |

**Who is resolved.** Customers and ineligible accounts (inactive; STAFF with
`staff_approved = false`) keep `auth_context_for_user(user)`, which holds no
permission, and no query is made. An eligible ADMIN (active, whatever
`staff_approved` says) or eligible STAFF (active and approved) is resolved
in full.

**Queries (two per resolution, bounded).** Q1 reads the installation
identity's structure in one statement: the installation row joined to its
branch and organization, plus the counts of installation rows,
organizations and branches. Q2 reads every membership the account holds, in
any organization, left-joined to every assignment under it, so duplicates
and wrong organizations or branches are seen rather than filtered out. Both
select plain columns: no ORM object enters the session. The lookups use
existing keys (MySQL's foreign-key index on `organization_memberships.user_id`;
the `(membership_id, branch_id)` unique key). No index or migration added.

**A workforce context requires all of:** a valid identity (exactly one
installation row with id 1, one organization, one branch, correctly linked);
exactly one membership, in the local organization, `active`, with organization
role `admin` for ADMIN and none for STAFF; exactly one assignment, in the
membership's organization, to the local branch, `active`, with branch role
none for ADMIN and `staff` for STAFF. It then returns the `AuthContext` with
`organization_id`, `branch_id`, `organization_role` and `branch_role` set.
Permissions are unchanged by those fields: the role grant maps are empty.

**Fail-closed codes:** `missing_identity`, `invalid_identity`,
`missing_membership`, `ambiguous_membership`, `wrong_organization`,
`revoked_membership`, `unexpected_owner`, `role_mismatch`,
`missing_assignment`, `wrong_branch`, `ambiguous_assignment`,
`revoked_assignment`, `database_error`. Nothing is created, repaired,
reactivated or defaulted.

**Session and transaction safety.** The resolver reads through the
caller's session (consistent with the snapshot `get_current_user()` used)
inside `no_autoflush`, including the read of the account row itself: an
expired attribute is reloaded from the database, and that reload would
otherwise flush the caller's pending changes first. Testing found exactly
that case, and the fix covers it. It never writes, flushes, commits or
rolls back. It does not use `get_installation()`, which rolls the session
back on a database error. A database error becomes `WorkforceContextError`
(`database_error`) naming only the exception class, never the driver
message. A separate connection was rejected: under the tests' in-memory
SQLite (`StaticPool`) it would be the session's own connection, and
releasing it could roll back the caller's work.

**Trust boundary.** Organization, branch and roles come only from rows
found by the account id. Request parameters, bodies, headers and session
keys are never read, and the result is never cached or stored, so each call
reflects the current database state.

## Verification

**CI — the verification of record.** Commit
`13c0589262603b2ae66e03ca2bfae69a8531b6a5`, CI run `43855550400`
(https://github.com/ayushrijal83-ops/QuickJunction/actions/runs/43855550400):
**SUCCESS**, all four jobs green, **0 failed** in every job.

| Job | Result |
| --- | --- |
| Tests (MySQL 8.0), full suite | **3046 passed, 30 skipped, 0 failed** (O3.3: 2983 / 30). The +63 is exactly the O3.4 test count and the skip count is unchanged, so **all 63 O3.4 tests executed on MySQL** -- including the five integrity tests whose invalid rows are written under `FOREIGN_KEY_CHECKS=0` and the two foreign-key helper tests |
| O3.3 membership-role guard | **84 passed** |
| O2 organization-membership guard | **45 passed** |
| O1 installation-identity guard | **6 passed** |
| MySQL concurrency guard | **15 passed** |
| MySQL username-collation guard | **3 passed** |
| Tests (SQLite), full suite | **3014 passed, 62 skipped, 0 failed** (O3.3: 2951 / 62 -- +63 passed, no new skips) |
| Tests (Redis rate limiter) | **passed** -- 23 Redis tests passed (guard requires exactly 23); in-memory limiter 60 and route 41 passed |
| Dependency audit (pip-audit) | **passed** |

The full-suite skip counts are unchanged from O3.3 in both jobs (MySQL 30,
SQLite 62), so no O3.4 test was skipped on either backend. O3.4 adds no CI
guard; the full-suite counts are its evidence.

**First CI run (commit `616af27`, run `43847697588`): failed on MySQL.**
SQLite, Redis and the dependency audit passed; `test-mysql` reported
`2 failed, 3044 passed, 30 skipped`: both cases of
`test_a_membership_in_another_organization_fails_closed`
(`DID NOT RAISE WorkforceContextError`). **The defect was in the test, not
in the resolver.** The test read `user.id` inside the `_foreign_keys_off()`
body; the preceding commit had expired `user`, so that read reloaded it
through the session, opening a session transaction on a second pooled
connection *before* the helper's UPDATE. Under MySQL's REPEATABLE READ that
transaction's snapshot predated the committed UPDATE, and the resolver --
which reads through the caller's session by design (see "Session and
transaction safety") -- saw the original, valid organization. Under the
tests' in-memory SQLite (`StaticPool`) the session and the helper share one
connection, so the same ordering passed locally. The other three tests that
write with foreign keys off do not touch the session in the helper body and
passed on MySQL. Corrected in commit `13c0589` (`tests/test_auth_context.py`
only): the id is read before the helper (also in the raising-body helper
test), and the helper now asserts, after a successful body, that the body
opened no session transaction -- so the same mistake now fails on SQLite
too (checked locally against the unfixed test before the fix). The resolver
was not changed. Verified by CI run `43855550400` (above).

The local runs below are SQLite only; the MySQL evidence is the CI run of
record above.

**Local runs (Windows, Python 3.10.11, SQLite 3.40.1, `.venv_new`; the
focused and full-suite counts were re-verified locally on 2026-11-16 after
the foreign-key test-helper correction, and again after the
transaction-ordering correction in `13c0589`, with the same counts):**

| Run | Result |
| --- | --- |
| `tests/test_auth_context.py` | **63 passed, 0 skipped, 0 failed**: active ADMIN (approved and pending) and approved STAFF resolve with the local ids and their roles, holding exactly their compatibility grants; pending STAFF, inactive STAFF and ADMIN and customers keep the global-only context with **no query** (even with broken or customer membership rows present); missing, revoked (and reinstated), missing-assignment and revoked-assignment states fail closed for ADMIN and STAFF; stored `owner` rejected; six role mismatches (ADMIN without `admin`, ADMIN with `manager` / `staff`, STAFF with `admin`, STAFF with `manager` / none); membership in another organization, assignment to another branch or organization (written with foreign keys off); the foreign-key test helper turns checks back on on the same physical connection it turned them off on, after a successful body and after a body that writes and then raises (the write is rolled back, the exception reaches the caller, and an orphan insert is rejected afterwards); missing and invalid identity; pure-rule cases for ambiguous memberships and assignments, unexpected statuses and values, and every identity rule; a simulated database failure fails closed without the driver message, without flushing or rolling back the caller's work; resolution writes nothing and flushes nothing even when the account row must be reloaded; exactly two queries; query, body, header and session values cannot change the result and nothing is stored; a revocation between two requests is seen; the existing session gate still decides who is signed in; `auth_context_for_user()` / `current_auth_context()` and all grant maps unchanged |
| Mutation checks (temporary edits to the resolver, restored and SHA-256-verified) | Each caught: reading the account outside `no_autoflush` (2 failures), owner accepted (2), revoked assignment accepted (5), wrong branch accepted (3) |
| Mutation checks (temporary edits to the test helper, restored and SHA-256-verified) | Each caught by the raising-body test: no rollback before restoring checks (SQLite ignores the PRAGMA inside a transaction; the connection is invalidated and the test fails), the helper swallowing the body's exception (`DID NOT RAISE`); both re-checked after `13c0589`. The session guard added in `13c0589` failed both wrong-organization membership cases while their bodies still read `user.id` |
| O3.1 baseline (both files, unchanged) | **856 passed** |
| `tests/test_permissions.py` (O3.2, unchanged) | **548 passed** |
| O3.3 files (unchanged) | **80 passed, 4 skipped** (the four MySQL-only tests) |
| O2 files (unchanged) | **43 passed, 2 skipped** (the two MySQL-only tests) |
| Full suite, SQLite (local) | **3019 passed, 57 skipped, 0 failed** (O3.3: 2956 / 57 -- +63 passed, no new skips) |
| MySQL 8.0 (local) | **not run** -- no `TEST_DATABASE_URL` locally |
| `git diff --check` | clean |

## Known limitations

- **Nothing uses the resolver yet.** It reports the membership-aware
  context; no decision depends on it. Moving `current_auth_context()`,
  `@permission_required` or any check onto it, and deciding how a
  `WorkforceContextError` is answered (it is not translated into an HTTP
  response here), is a later milestone.
- One installation holds one organization and one branch (O1), so the
  resolver requires exactly that; a multi-branch model must revisit it.
- **MySQL evidence comes from CI only** (run `43855550400`, MySQL 8.0);
  nothing has been run against a local MySQL server or a real installation.
- The MySQL CI job took about 38.5 minutes (full suite about 33; O3.3:
  about 27 for the whole job) against its 45-minute timeout. The first
  O3.4 run's MySQL suite took about 18 minutes, so runner speed varies, but
  the headroom is narrowing and should be watched.

## Files changed

New: `app/services/auth_context.py`, `tests/test_auth_context.py`. Changed:
`docs/STATUS.md`, `docs/PROJECT_PROGRESS.md`. No existing code or test
changed; no migration. Correction commit `13c0589` (after the first CI run):
`tests/test_auth_context.py`. Documentation closure: `docs/STATUS.md`,
`docs/PROJECT_PROGRESS.md`.

## Next

**O3.5 — the next step of the approved O3 implementation sequence.** Not
started; it waits for review and explicit approval. O3 as a whole is not
complete.

---

# O3.5 — Workforce Permission Policy (defined and pinned, inert)

Implemented 2026-11-17 on top of `9631be6` (O3.4 closed); commit
`fa4249c` (`fa4249cc633c62ace97991ca43fada205d5a5fde`), pushed to
`origin/main` and verified by CI run `44011403083` (see Verification) --
all four jobs green on the first run. **O3.5 is closed** (2026-11-17).
Defines what each approved O3 membership role is *meant* to
hold, as an immutable, fully classified policy with recorded restrictions --
and **activates none of it**: no grant, evaluation function, decorator,
route, service, resolver, session or customer rule changed, so no one's
access changed.

## Approved decisions

The O3.5 investigation (2026-11-17) proposed the matrix; the product owner
approved the model, the milestone boundaries and the implementation plan,
and confirmed the five open points the same day:

- **Branch Manager** holds the Branch Staff set plus `tables.manage`,
  `payments.view`, `reports.view` and `inventory.adjust`; `discounts.apply`
  is capped at the existing staff cap. Denied: `refunds.create`,
  `organization.view`, `organization.owner.manage`,
  `organization.admins.manage`, `organization.members.manage`,
  `accounts.manage`, `menu.manage`, `inventory.manage`, `audit.view`,
  `branch.members.manage`, `branch.profile.manage`,
  `settings.pricing.manage`. (Branch Managers cannot refund, invite members
  or change the customer-facing branch profile; they manage physical tables;
  they cannot change the pricing settings, which hold the staff cap that
  limits them.)
- **Organization Admin** holds today's ADMIN set (24) plus
  `organization.view`; denied `organization.owner.manage`; 100 % discount
  maximum (today's ADMIN rule). Cannot act against the Owner; may manage
  other Admins only while the organization has no Owner -- approved in the
  O3.5 brief (2026-11-17); it was an open question in the investigation,
  not an earlier recorded decision.
- **Organization Owner** holds all 26, including `refunds.create` and the
  reserved `organization.owner.manage`; 100 % discount maximum. Owner
  designation and transfer remain CLI-only (O3.3 D4).
- **Branch Staff** holds exactly today's 10 STAFF compatibility
  permissions.
- **Scope:** branch roles hold only branch-scoped permissions; organization
  roles hold their organization-scoped permissions and every branch
  permission. No customer role.
- **Target-sensitive permissions** (`accounts.manage`,
  `organization.admins.manage`, `organization.members.manage`,
  `branch.members.manage`) are all covered by R1, R2 and R3.
- **R3 correction (2026-11-17, from the review of the first handoff).** R3
  first covered only `organization.admins.manage` and was attached to the
  Owner role, so once an Owner existed an Admin could still have reached an
  Admin target through `accounts.manage`, `organization.members.manage` or
  `branch.members.manage`. Corrected before any commit: R3 now covers all
  four, and states its actors and target as data -- Organization Admin is
  the affected actor, Organization Owner the permitted actor, Organization
  Admin the protected target, on the condition that an Owner exists.
- **The O3.4 resolver is unchanged:** a stored `owner` still fails with
  `unexpected_owner`, a stored `manager` with the existing `role_mismatch`
  (no new code).
- Earlier decisions preserved: ADMIN assignments keep a NULL `branch_role`
  (O3.3 D3); customers stay outside the workforce permission system.

## The matrix

✔ allowed · ✖ denied · † allowed, but the role's use of it is limited by
the restrictions named (below; not enforced)

| # | Permission | Scope | Owner | Org Admin | Branch Manager | Branch Staff |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `organization.view` | org | ✔ | ✔ | ✖ | ✖ |
| 2 | `organization.owner.manage` | org | ✔ † R4 | ✖ | ✖ | ✖ |
| 3 | `organization.admins.manage` | org | ✔ | ✔ † R1 R2 R3 | ✖ | ✖ |
| 4 | `organization.members.manage` | org | ✔ | ✔ † R1 R2 R3 | ✖ | ✖ |
| 5 | `menu.manage` | org | ✔ | ✔ | ✖ | ✖ |
| 6 | `inventory.manage` | org | ✔ | ✔ | ✖ | ✖ |
| 7 | `audit.view` | org | ✔ | ✔ | ✖ | ✖ |
| 8 | `accounts.manage` | org | ✔ | ✔ † R1 R2 R3 | ✖ | ✖ |
| 9 | `branch.members.manage` | branch | ✔ | ✔ † R1 R2 R3 | ✖ | ✖ |
| 10 | `branch.profile.manage` | branch | ✔ | ✔ | ✖ | ✖ |
| 11 | `tables.manage` | branch | ✔ | ✔ | ✔ | ✖ |
| 12 | `tables.operate` | branch | ✔ | ✔ | ✔ | ✔ |
| 13 | `orders.view` | branch | ✔ | ✔ | ✔ | ✔ |
| 14 | `orders.manage` | branch | ✔ | ✔ | ✔ | ✔ |
| 15 | `payments.record` | branch | ✔ | ✔ | ✔ | ✔ |
| 16 | `payments.view` | branch | ✔ | ✔ | ✔ | ✖ |
| 17 | `refunds.create` | branch | ✔ | ✔ | ✖ | ✖ |
| 18 | `discounts.apply` | branch | ✔ (100 %) | ✔ (100 %) | ✔ † R5 (staff cap) | ✔ (staff cap) |
| 19 | `settings.pricing.manage` | branch | ✔ | ✔ | ✖ | ✖ |
| 20 | `menu.view` | branch | ✔ | ✔ | ✔ | ✔ |
| 21 | `menu.availability` | branch | ✔ | ✔ | ✔ | ✔ |
| 22 | `inventory.view` | branch | ✔ | ✔ | ✔ | ✔ |
| 23 | `inventory.record` | branch | ✔ | ✔ | ✔ | ✔ |
| 24 | `inventory.adjust` | branch | ✔ | ✔ | ✔ | ✖ |
| 25 | `reservations.manage` | branch | ✔ | ✔ | ✔ | ✔ |
| 26 | `reports.view` | branch | ✔ | ✔ | ✔ | ✖ |
| | **allowed / denied** | | **26 / 0** | **25 / 1** | **14 / 12** | **10 / 16** |

Staff ⊂ Manager ⊂ Admin ⊂ Owner (strict). Against `COMPATIBILITY_GRANTS`:
Branch Staff = STAFF; Branch Manager = STAFF + 4 (a strict subset of ADMIN);
Organization Admin = ADMIN + `organization.view`; Owner = ADMIN +
`organization.view` + `organization.owner.manage`. No policy drops a
permission its global role holds today.

## Restrictions (recorded, **not enforced**)

A static grant cannot express these. Each is `PolicyRestriction` metadata
with `enforcement = NOT_ENFORCED`; nothing in the application applies them,
and an ADMIN still holds every target-sensitive permission unconditionally
(tested).

Each restriction states, as data and not only in prose:

- **affected actors** -- the roles whose use of the permissions is limited
  (they hold those permissions in the matrix; the rule says when that is
  not enough);
- **protected targets** -- the roles of the account being acted on;
- **permitted actors** -- the roles that keep the authority over those
  targets;
- **condition** -- the organization state the rule depends on (`always`,
  `no_owner_exists`, `owner_exists`);
- **effect** -- how those combine: `actor_denied`,
  `actor_allowed_only_while`, `exclusive_to_permitted_actors` (the three
  target-aware effects), `cli_only`, `discount_cap`.

"The four" below are the target-sensitive permissions: `accounts.manage`,
`organization.admins.manage`, `organization.members.manage`,
`branch.members.manage`.

| Code | Effect | Affected actor | Protected target | Permitted actor | Condition | Permissions |
| --- | --- | --- | --- | --- | --- | --- |
| R1 `admin_cannot_act_on_owner` | `actor_denied` | Organization Admin | Organization Owner | -- | always | the four |
| R2 `admins_manage_admins_only_without_owner` | `actor_allowed_only_while` | Organization Admin | Organization Admin | -- | no Owner exists | the four |
| R3 `only_owner_manages_admins_when_owner_exists` | `exclusive_to_permitted_actors` | Organization Admin | Organization Admin | Organization Owner | an Owner exists | the four |
| R4 `owner_designation_cli_only` | `cli_only` | Organization Owner | -- | -- | always | `organization.owner.manage` |
| R5 `manager_discount_cap_equals_staff_cap` | `discount_cap` | Branch Manager | -- | -- | always | `discounts.apply` |

In words:

- **R1** An Organization Admin may not manage, reset, deactivate, revoke,
  transfer, remove or otherwise act against the Organization Owner through
  any of the four.
- **R2** An Organization Admin may act on another Organization Admin
  through the four only while the organization has no Owner.
- **R3** Once the organization has an Owner, only the Organization Owner
  may manage Organization Admin targets through the four; an Organization
  Admin may not, through any of them. R2 and R3 are the two sides of one
  rule: same actor, same target, same four permissions, opposite
  conditions.
- **R4** `organization.owner.manage` is reserved Owner-only authority;
  designation and transfer are CLI-only, and holding the permission implies
  no web workflow.
- **R5** A Branch Manager's discounts are capped at the staff cap.

**A target-aware restriction must cover all four permissions.** One that
named fewer could be bypassed through the others -- the defect the R3
correction removed -- so such a restriction cannot be constructed
(`PolicyDefinitionError`), and the module would refuse to import.

Discount caps are also structured data on each policy (`DiscountCap`):
`ADMIN_MAXIMUM` (100 %) for Owner and Admin, `STAFF_CAP` for Manager and
Staff. A `discount_cap` restriction must concern `discounts.apply` only and
name roles whose policy carries `STAFF_CAP`.

## What this adds

| Part | What it is |
| --- | --- |
| `app/utils/role_matrix.py` | `RolePolicy` (frozen, slotted: explicit `allowed` and `denied` frozensets plus `discount_cap`; refuses non-`Permission` members, mutable sets, overlap and any unclassified permission); `PolicyRestriction` (frozen, slotted, keyword-only: `code`, `effect`, `permissions`, `affected_actors`, `protected_targets`, `permitted_actors`, `condition`, `rule`, `enforcement`; refuses empty or loosely typed fields, global or customer roles, any enforcement other than `NOT_ENFORCED`, and every ambiguous shape -- a target-aware restriction without a target or without all four target-sensitive permissions, an exclusive one without a permitted actor or with an actor both permitted and affected, permitted actors on any other effect, "allowed only while" with no real condition, a target or condition on a rule that is not target-aware); `RestrictionEffect`, `RestrictionCondition`, `TARGET_AWARE_EFFECTS`; `ORGANIZATION_ROLE_POLICY` (OWNER, ADMIN) and `BRANCH_ROLE_POLICY` (MANAGER, STAFF) as `MappingProxyType`; `POLICY_RESTRICTIONS` (tuple, R1--R5); `TARGET_SENSITIVE_PERMISSIONS`. Every role lists all 26 permissions in full, as literals. **Import-time validation** with explicit `raise PolicyDefinitionError` (not `assert`, so it holds under `python -O`): both maps cover exactly their role enums; every permission has a scope; no branch role is allowed an organization-scoped permission; restriction codes are unique; every affected and permitted actor is allowed the permissions its restriction names; a discount-cap restriction is consistent with the policies' caps; none is enforced. A 27th permission therefore fails the import until every role classifies it. Imports only from `app.utils.permissions`; nothing imports it |
| `tests/test_role_matrix.py` | See Verification |

Named `*_POLICY`, not `*_GRANTS`, to stay distinct from the runtime maps
that `permissions_for()` reads.

## Not in O3.5

Runtime authorization enforcement; any change to `COMPATIBILITY_GRANTS`,
`ORGANIZATION_ROLE_GRANTS` / `BRANCH_ROLE_GRANTS` (still empty),
`permissions_for()`, `has_permission()`, `require_permission()`,
`permission_required()`, `auth_context_for_user()`,
`current_auth_context()` or `app/services/auth_context.py`; route, service
or decorator changes; global user roles; Owner designation, transfer or
recovery; Manager assignment or recognition; target-aware checks (R1--R3)
and per-role discount-cap enforcement (R5); HTTP handling of
`WorkforceContextError`; workforce authorization shadow evaluation;
migrations; UI or CLI.

## Verification

**CI -- the verification of record.** Commit
`fa4249cc633c62ace97991ca43fada205d5a5fde`, CI run `44011403083`
(https://github.com/ayushrijal83-ops/QuickJunction/actions/runs/44011403083):
**SUCCESS**, all four jobs green, **0 failed** in every job. The first run
on the commit; no correction was needed.

| Job | Result |
| --- | --- |
| Tests (MySQL 8.0), full suite | **3314 passed, 30 skipped, 0 failed** (O3.4: 3046 / 30). The +268 is exactly the O3.5 test count and the skip count is unchanged, so **all 268 O3.5 tests executed on MySQL**. The suite took about 28 minutes and the whole job about 33, against its 45-minute timeout (O3.4: about 38.5 for the job) |
| O3.3 membership-role guard | **84 passed** |
| O2 organization-membership guard | **45 passed** |
| O1 installation-identity guard | **6 passed** |
| MySQL concurrency guard | **15 passed** |
| MySQL username-collation guard | **3 passed** |
| Tests (SQLite), full suite | **3282 passed, 62 skipped, 0 failed** (O3.4: 3014 / 62 -- +268 passed, no new skips) |
| Tests (Redis rate limiter) | **passed** -- 23 Redis tests passed (guard requires exactly 23); in-memory limiter 60 and route 41 passed |
| Dependency audit (pip-audit) | **passed** -- runtime audit (`requirements.txt`, blocking): **no known vulnerabilities** |

The full-suite skip counts are unchanged from O3.4 in both jobs (MySQL 30,
SQLite 62), so no O3.5 test was skipped on either backend. O3.5 adds no CI
guard; the full-suite counts are its evidence. CI's SQLite job skips 5 more
tests than a local run (62 against 57) because it has no git-ignored
`models/` directory; its passed count is 5 lower for the same reason.

**Optional AI-stack audit (report-only).** The same job's second step,
`pip-audit -r requirements-ai.txt`, reported **13 known vulnerabilities in
3 packages** -- `torch` 2.10.0 (2), `transformers` 4.57.1 (10) and
`accelerate` 1.14.0 (1) -- and exited with code 1. That step is
`continue-on-error: true` by design (`.github/workflows/ci.yml`), so the
job and the run succeeded. These are the same 13 advisories against the
same pins that `docs/STATUS.md` has recorded since M0 ("record, do not
upgrade"; the optional AI stack is not part of the pilot deployment and is
to be disabled by default in production). Nothing new appeared, O3.5
changed no dependency, and the advisories remain a known
security-hardening item, deferred to the revisit of the AI stack. The
blocking runtime audit found nothing.

The local runs below are SQLite only (Windows, Python 3.10.11, SQLite
3.40.1, `.venv_new`, 2026-11-17); the MySQL evidence is the CI run above.

| Run | Result |
| --- | --- |
| `tests/test_role_matrix.py` | **268 passed, 0 skipped, 0 failed** (about 2 s; no database; 121 before the R3 correction, 186 before the final correction pass): the catalog is still the reviewed 26; exact allowed and denied sets and counts for all four roles, against literal strings; every permission classified exactly once per role; strict hierarchy Staff ⊂ Manager ⊂ Admin ⊂ Owner; only `Permission` members anywhere; malformed policies (raw string, unknown identifier, mutable set, unclassified, overlap, loose cap) refused; the 8/18 scope split; branch roles never hold an organization-scoped permission, and organization roles hold all 18 branch permissions; each of the 12 Manager denials and the 4+1 Manager allowances; `organization.owner.manage` held by the Owner only; Owner holds all 26; **restrictions**: R1--R5 exactly, each checked field by field (effect, affected actors, permitted actors, protected targets, condition, permissions, `NOT_ENFORCED`); the effect and condition vocabularies; every actor holds the permissions its restriction names; R1, R2 and R3 each cover all four target-sensitive permissions and are the only target-aware restrictions; **R3**: each of the four permissions, the Admin as affected actor, the Owner as permitted actor, the Admin as protected target, the owner-exists condition, not attached to the Owner alone, and R2/R3 as the two sides of one rule; malformed restrictions (empty or loose fields, global or customer roles, mutable sets, raw permissions, enforced) and ambiguous shapes (no target, exclusive with nobody permitted, an actor both permitted and affected, permitted actors on a denial, "only while" with no condition, a target or condition on a CLI-only or cap rule) refused; a target-aware restriction missing any one of the four -- for each of the three target-aware effects -- or naming only one cannot be built; an ADMIN context (with or without the `admin` organization role) still holds all four target-sensitive permissions, and a context carrying the `owner` role gains nothing from R3; discount caps per role and R5 consistency; maps, policies, every restriction field and every set immutable, and R3 cannot be narrowed in place or by a copy; no customer role; compatibility-grant baseline and the intentional differences; no policy drops a permission its global role holds; **inertness** (below), including each of the 108 runtime context shapes checked individually against its exact expected permission set; import-time validation rejects an organization-scoped branch grant, a missing role, a restriction on an unheld permission, a target-aware actor that lacks the four, an inconsistent discount-cap restriction and duplicate codes; the O3.4 resolver still rejects stored `owner` (`unexpected_owner`; ADMIN, STAFF, owner + manager) and `manager` (`role_mismatch`; STAFF, ADMIN) and still accepts the O3.3 roles with only their compatibility grants |
| Existing authorization and membership tests, unchanged: O3.1 baseline (both files), `tests/test_permissions.py`, `tests/test_auth_context.py`, `tests/test_membership_roles.py`, `tests/test_membership_roles_migration.py`, `tests/test_organization.py` | **1586 passed, 5 skipped** (the MySQL-only O2/O3.3 tests), re-run after the final correction pass. The first four files on their own: **1467 passed** (856 + 548 + 63), run before the R3 correction |
| Full suite, SQLite, after the final correction pass | **3287 passed, 57 skipped, 0 failed** (O3.4: 3019 / 57 -- +268 passed, exactly the O3.5 test count; no new skips). Earlier rounds: 3140 / 57 (+121) before the R3 correction, 3205 / 57 (+186) after it |
| `git diff --check` | clean |

**Inertness evidence.**

- **Nothing imports the policy.** A test scans every `.py` file under
  `app/`, `scripts/`, `migrations/`, `run.py` and `config.py`. Only
  `role_matrix.py` names `role_matrix`, either as text or in an import.
- **Importing it changes nothing.** In a fresh interpreter (a subprocess,
  so earlier test imports cannot mask an effect), `create_app("testing")`
  runs and then *every* module under `app/` is imported, including ones
  nothing imports yet such as `app.services.auth_context`. The policy is
  still not loaded. A snapshot is then taken of `COMPATIBILITY_GRANTS`,
  both role grant maps, `PERMISSION_SCOPES` and `permissions_for()` over all
  108 role / organization-role / branch-role / active / approved
  combinations. That snapshot is identical before and after importing the
  policy.
- **Runtime answers are unchanged.** In-process, each of the same 108
  combinations is its own test case (`test_permissions_for_ignores_the_policy`,
  108 parametrized cases) and is checked against its exact expected
  permission set, written out from the approved eligibility rules rather
  than taken from `AuthContext.is_eligible`: an inactive account holds
  nothing; a customer holds nothing; an active STAFF account awaiting
  approval holds nothing (pending approval applies to STAFF only); an active
  ADMIN holds the ADMIN compatibility grants whatever `staff_approved` says;
  otherwise the global role's compatibility grants. No membership role
  changes the answer, and no context holds `organization.view` or
  `organization.owner.manage`. A STAFF context carrying `manager` holds none
  of the four Manager additions. Both runtime role grant maps are still
  empty. (Before the final correction pass this test had 27 cases, active
  and approved only; 18 of the 108 combinations -- active ADMIN and
  CUSTOMER accounts with `staff_approved` false -- were covered only by the
  fresh-interpreter before/after comparison, which shows that importing the
  policy changes nothing but not that the value itself is right.)
- **No protected file changed.** The SHA-256 of `app/utils/permissions.py`,
  `app/services/auth_context.py`, `app/utils/__init__.py`,
  `app/services/pricing.py`, `app/services/accounts.py`,
  `tests/test_permissions.py`, `tests/test_auth_context.py` and both O3.1
  baseline files is identical to `9631be6`. `git diff 9631be6` on tracked
  files outside `docs/` is empty.

**Mutation checks.** Each was a temporary edit applied by a scratch script
outside the repository, with the tests run and the file restored; the
restoration was verified by SHA-256. All 30 -- the 27 from the earlier
rounds and 3 added for the 108-case check -- were run after the final
correction pass, and every one was caught:

| Mutation | Caught by |
| --- | --- |
| Policy values written into runtime `ORGANIZATION_ROLE_GRANTS` (`permissions.py`) | 58 failed: new inertness tests and the existing O3.2/O3.4 empty-map, never-widen and resolved-grants tests |
| `app/services/auth_context.py` imports the policy | 2 failed (static scan and fresh-interpreter probe) |
| Manager gets `refunds.create` while still listed as denied | import refused: overlap |
| Manager's `refunds.create` moved from denied to allowed | 5 failed |
| Manager's `menu.manage` moved from denied to allowed | import refused: organization-scoped permission for a branch role |
| The same, with the import-time scope check disabled | 5 failed |
| `audit.view` removed from the Owner | import refused: unclassified |
| `organization.view` moved to the Admin's denied set | 2 failed |
| Manager discount cap raised to `ADMIN_MAXIMUM` | import refused: R5's actor does not carry the staff cap |
| An import-time check written as `assert` | 1 failed |
| R2 marked enforced (new enum member) | import refused |
| R1 drops `branch.members.manage` | import refused: must cover every target-sensitive permission |
| The same, with the all-four check disabled | 16 failed |
| **R3 narrowed to `organization.admins.manage` only (the original defect)** | import refused: must cover every target-sensitive permission |
| The same, with the all-four check disabled | 21 failed |
| R3 drops `accounts.manage` only, with the all-four check disabled | 19 failed |
| R3 attached to the Owner only (Owner as affected actor, nobody permitted) | 5 failed |
| R3's affected and permitted actors swapped (Owner limited, Admin permitted) | 5 failed |
| R3 protects the Owner target instead of Admin targets | 3 failed |
| R3's condition changed to `always` / to `no_owner_exists` | 3 failed each |
| R3 names no permitted actor | import refused |
| R3 permits the Admin as well as the Owner | import refused: an actor cannot be both permitted and affected |
| R3 marked enforced (new enum member) | import refused |
| R3's effect weakened to "allowed only while" | 3 failed |
| R3 removed | 13 failed |
| `PolicyRestriction` made mutable | 6 failed |
| Active ADMIN with `staff_approved` false made ineligible (`AuthContext.is_eligible`) | 9 failed: the 9 such cases of the 108-case test |
| Active STAFF with `staff_approved` false made eligible (`AuthContext.is_eligible`) | 9 failed: the 9 such cases |
| Active ADMIN with `staff_approved` false loses one permission (`refunds.create`) in `permissions_for()` | 9 failed |

The last three change only combinations that the earlier 27-case test did
not check by value; the fresh-interpreter probe would not notice them
either, because its before and after snapshots change together.

During the first round of checks, the "a production module imports the
policy" mutation was at first caught only by the static scan:
`create_app()` never loads `app.services.auth_context`, which nothing
imports yet. The fresh-interpreter probe was then extended to import every
module under `app/`. It now catches that mutation as well.

## Known limitations

- **Nothing reads the policy.** It is a reviewed specification with tests,
  not authorization.
- **Owner and Manager cannot be recognized.** The O3.4 resolver refuses a
  stored `owner` (`unexpected_owner`) and `manager` (`role_mismatch`), and
  nothing can assign either role.
- **Restrictions are prose plus structure.** R1--R3 depend on who the
  target is and whether an Owner exists; R5 is a numeric limit inside
  `pricing.apply_discount`, which today reads `users.role`. None can be
  expressed by a permission identifier.
- One installation holds one organization and one branch (O1), so
  organization roles' branch permissions are not yet scoped to particular
  branches.
- **Immutability is Python's ordinary kind, not a security boundary.**
  `RolePolicy` and `PolicyRestriction` are frozen, slotted dataclasses:
  ordinary attribute assignment raises `FrozenInstanceError`, and no new
  attribute can be added. `object.__setattr__` can still deliberately
  overwrite an existing field of a frozen dataclass -- the same is true of
  O3.2's `AuthContext` -- and module-level names (`ORGANIZATION_ROLE_POLICY`,
  `POLICY_RESTRICTIONS` and the rest) can be rebound, as the tests' own
  `monkeypatch` does. The nested collections and mappings (`frozenset`,
  `tuple`, `MappingProxyType`) are immutable through their normal
  interfaces. The policy is inert, so none of this affects access today; it
  guards against mistakes, not against code running in the same process.
  No custom immutability machinery was added, and `AuthContext` is
  unchanged.

## O3.6 dependencies and open architectural decisions

Not decided in O3.5; each needs product-owner approval in a later milestone:

1. Which `users.role` an Owner and a Branch Manager hold, and how the
   resolver's fixed expected roles (`_EXPECTED_ORGANIZATION_ROLE` /
   `_EXPECTED_BRANCH_ROLE`) change to admit them.
2. Whether membership-role grants **add to** the global-role compatibility
   grants (today's `permissions_for()` union) or **replace** them. Under the
   union, a Manager whose global role is ADMIN would regain
   `refunds.create`, contradicting the policy.
3. How R1--R3 are enforced (a target-aware check in the account and
   membership services) and how R5 is enforced (the cap chosen from the
   membership role, not `users.role`).
4. How a `WorkforceContextError` is answered over HTTP.
5. Whether a shadow evaluation (policy vs. compatibility, reported, not
   enforced) precedes enforcement.
6. Owner designation and transfer (CLI-only), and Manager assignment.
7. When the policy (or anything derived from it) starts deciding access,
   whether frozen dataclasses and module-level constants remain enough:
   `object.__setattr__` and rebinding a module-level name can both alter
   them in-process (see Known limitations). The trust model -- in-process
   code is trusted -- should be stated explicitly at that point, or a
   stronger representation chosen.

## Files changed

New: `app/utils/role_matrix.py`, `tests/test_role_matrix.py`. Changed:
`docs/PROJECT_PROGRESS.md`, `docs/STATUS.md`. No existing code or test
changed; no migration; no CI workflow change (no backend-specific test, so
no new guard). Documentation closure (after CI run `44011403083`):
`docs/STATUS.md`, `docs/PROJECT_PROGRESS.md`.

## Next

**O3.6 -- the next step of the approved O3 implementation sequence.** Its
shadow-mode part (AUTH-011) is implemented below; the rest of O3.6 is not
started. Its open decisions are listed above under "O3.6 dependencies and
open architectural decisions". O3 as a whole is not complete.

---

# O3.6 (part) -- Workforce Authorization Shadow Mode (AUTH-011, D-AUTH-05)

**Implemented, not approved and not committed.** Enforcement is **not**
enabled: `require_role` on `users.role` remains the only authoritative
authorization decision, and the runtime grant maps
(`ORGANIZATION_ROLE_GRANTS`, `BRANCH_ROLE_GRANTS`) are still empty.

## What this adds

`app/services/authz_shadow.py` evaluates the approved O3.5 policy
(`app/utils/role_matrix.py`) against the O3.4 membership resolver
(`app/services/auth_context.py`) for every workforce request, compares its
answer with the authoritative one, and records only a disagreement, as one
`authz_shadow_disagreement` audit row. Agreement is silent. The full
description -- integration point, how the answer is reached, what the row
holds, how to investigate one, failure handling, cost, and the conditions
that must hold before enforcement may be enabled -- is in
`docs/SECURITY.md` section 4.1.

**Integration point:** one call in `require_role`'s wrapper
(`_shadow_check`, `app/utils/authorization.py`), after the authoritative
answer is computed and never read by it. Every workforce route already
passes through that decorator, so no route, view, service or other
decorator changed. Only the 54 workforce `(method, rule)` pairs in
`ROUTE_PERMISSIONS` are shadowed; customer, public, shared-account and
anonymous requests are not evaluated at all.

**Membership-role grants are not unioned with compatibility grants**
(D-AUTH-02) inside this evaluation: a Branch Manager cannot reach
`refunds.create` or any other Admin-only permission through a global-role
fallback. Any context the resolver refuses is a fail-closed deny.

## Not in this work

R1-R3 target restrictions and the R5 discount cap stay
`Enforcement.NOT_ENFORCED` metadata: the target account id and the resolved
role's discount cap are *recorded* on each decision for the investigation
AUTH-012/AUTH-013 will need, and neither changes the shadow answer.
AUTH-006 is untouched, so the resolver still refuses a stored `owner`
(`unexpected_owner`) and `manager` (`role_mismatch`); in a request those
roles can therefore only appear as fail-closed denials, and the policy side
of both is covered by testing `decide()` with a context built directly.

## Verification

`tests/test_authz_shadow.py` (76 tests): the route map pinned against
`tests/test_permissions.py`; `decide()` for all five global roles and all
four membership roles; every resolver refusal code becoming a fail-closed
deny; membership, branch and target context from real rows; agreement
silent across the workforce route matrix; both disagreement directions
recorded without changing the response; status codes unchanged; no row but
the audit row written; a refund unaffected; evaluator and audit failures
invisible to the request; and the two-SELECT query cost.

Ten of those 76 are the security-review remediation (section "Security
review remediation" below): three proving a shadow stage that cannot even
be imported leaves an allow, a denial and a customer route exactly as they
were; five pinning HEAD normalization; one proving the audit payload's
`target_user_id` really is the id Flask parsed from the URL; and one
proving a disagreement on a state-changing route leaves that route's own
change, audit row and session intact.

Changed on purpose, each listed: `tests/test_role_matrix.py`'s two
inertness checks. The policy now has exactly one production reader
(the shadow evaluator, named explicitly in the test), and building the
application loads it. What still holds, and is the real guarantee that
enforcement is off, is that loading it changes no grant map, no scope and
no `permissions_for()` answer.

Full SQLite suite at this point: 3497 passed, 70 skipped, 1 xfailed, exit 0.
**SQLite only -- no MySQL run.**

## Files changed

New: `app/services/authz_shadow.py`, `tests/test_authz_shadow.py`. Changed:
`app/utils/authorization.py` (the `_shadow_check` adapter and one call in
`require_role`), `app/utils/role_matrix.py` (docstring: it has a reader
now), `tests/test_role_matrix.py` (the two inertness checks),
`docs/SECURITY.md`, `docs/PROJECT_PROGRESS.md`.

Security-review remediation touched the same set and nothing else:
`app/utils/authorization.py` (`_shadow_check`'s failure boundary now
encloses the import), `app/services/authz_shadow.py` (`permission_for()`
answers HEAD through GET), `tests/test_authz_shadow.py` (ten tests),
`docs/SECURITY.md` and `docs/PROJECT_PROGRESS.md`. No route, view, service,
model, migration or payment-ledger code changed; no enforcement switched
on.

`docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md` is **not** updated:
AUTH-011's status line still reads `APPROVED, NOT STARTED`, and changing a
requirement's recorded status there is a product-owner revision, not an
implementation step.

## Security review remediation

The O3.6 security review returned **APPROVED WITH CONDITIONS**. It confirmed
the authorization boundary intact -- the authoritative answer is computed
first, the shadow result is discarded, and the 54 shadowed `(method, rule)`
pairs are exactly the `staff`/`admin`-gated routes of the O3.1 baseline --
and raised one required defect plus small gaps. Fixed here, in scope order:

- **F1 (required).** The lazy import in `_shadow_check` sat *outside*
  `shadow_check`'s failure boundary. Neither `app/services/authz_shadow.py`
  nor the policy it reads is loaded when the application starts, so that
  import runs inside a live request -- and `app/utils/role_matrix.py`
  validates itself at import, raising `PolicyDefinitionError` for a
  permission no role classifies. Such a failure escaped the decorator and
  turned every role-gated route into a 500, workforce *and*
  `customer_required` (the import ran before the route-map lookup). The
  whole body of `_shadow_check` is now inside one `try/except Exception`
  that logs a warning with the account id and the traceback through the
  module's existing logger, and re-raises nothing. No audit row: this is an
  operator-facing application log, not the trail.
- **F2.** Flask adds HEAD to every GET rule and dispatches it to the same
  view through the same gate, but reports `request.method` as `"HEAD"`, so
  a HEAD request to a workforce route ran unshadowed. `permission_for()`
  now answers HEAD through the rule's GET entry. The map stays GET-keyed --
  one entry per route, no duplicated rows to drift apart -- and the audit
  row still names the method actually served, so HEAD traffic stays
  distinguishable from GET in the log.
- **F6.** The audit payload's `target_user_id` had no end-to-end test: every
  target test called `evaluate()` directly, and both disagreement tests used
  a route with no URL parameter. A test now forces a disagreement on
  `POST /admin/accounts/<int:user_id>/deactivate` through the real decorator
  and asserts the row carries the parsed id. Verified to fail when the
  extraction key is changed.
- **F7.** A disagreement commits before the view body runs, and no test
  combined that with a route that then writes. One now does, on the same
  deactivate route: the change lands, the route's own audit row commits
  exactly once, and the following requests still work.
- **F9.** This section's test count was wrong (it read 65; 66 were
  collected). Corrected, and it is now 76.

**Deferred by decision, not fixed here:** F3 (no deduplication of repeated
disagreement rows -- a persistent disagreement writes one row per request,
and the kitchen board refreshes every 30s), F4 (a shadow failure leaves no
audit trace, so an empty disagreement table cannot distinguish "the policy
agrees" from "the evaluator is broken"), and F5 (R1-R3 target restrictions
are recorded but not evaluated, so the disagreement log is not evidence
about them). F8 is a release constraint, not a code change: the
`authz_shadow_disagreement` value reaches the `ck_audit_logs_event_type`
CHECK constraint only through the S1 migration
`6c2d9e4f7a13_add_owner_slot_and_manager_roles.py`. **Shadow mode and that
migration are one release.** Deployed without it, every disagreement insert
fails the constraint -- caught, rolled back and logged, so fail-safe, but
the disagreement is lost silently.

Remediation test results (SQLite): `tests/test_authz_shadow.py` 76 passed,
exit 0. Authorization, permission, route-baseline and audit regressions
re-run alongside; see the run recorded with this change. The full suite was
not re-run for this narrowly scoped remediation, so the 3497-figure above
stands as recorded at implementation time and is not re-asserted here.

## Next

Review and approval. Then the remaining O3.6 requirements, in their
recorded dependency order -- AUTH-006 first, since nothing else can resolve
an Owner or a Manager without it (**implemented below**). Enforcement
(AUTH-008) comes only after the disagreement log has been reviewed.

---

# AUTH-006 -- Owner and Branch Manager context resolution (D-AUTH-01)

**Implemented, not approved and not committed.** Enforcement is **not**
enabled. This milestone makes the resolver *recognize* an Owner and a Branch
Manager; it grants them nothing.

## What this adds

`app/services/auth_context.py` resolved only ADMIN and STAFF; a stored
`owner` organization role was refused outright (`unexpected_owner`) and a
stored `manager` branch role as `role_mismatch`. It now resolves all four
workforce global roles, from database rows found by the account's id alone:

| `users.role` | organization role | branch role | scope             |
| ------------ | ----------------- | ----------- | ----------------- |
| `owner`      | `owner`           | none        | organization      |
| `admin`      | `admin`           | none        | organization      |
| `manager`    | none              | `manager`   | the assigned branch |
| `staff`      | none              | `staff`     | the assigned branch |

Owner and Admin authority is organization-scoped and carries no branch role;
Manager and Staff authority is held at the one branch the assignment names.
The surrounding rules are unchanged and still do the work: exactly one
`active` membership in the local organization, exactly one `active`
assignment to the local branch, and a fail-closed `WorkforceContextError`
for every other state. `users.role` is never a fallback -- a stored
membership role that contradicts it is refused in **both** directions.

`unexpected_owner` is **kept as its own code**, narrowed to a stored `owner`
role under a non-Owner global role (approved: it is the one state worth
naming on its own in an investigation).

**The same rule's write side moved with it**, because it exists twice:
`app/services/organization.py`'s `MEMBER_ROLES`, `organization_role_for`,
`branch_role_for` and `_role_issues`. Left behind, `enroll_new_account` would
have written rows the resolver immediately rejects, and
`check_membership_consistency` would have reported every legitimate Owner as
`unexpected_owner` and every Manager as `role_mismatch`. A test now compares
the read rule and the write rule directly, so neither can drift alone.

**No migration.** The membership and assignment role CHECKs have accepted
`owner` and `manager` since O3.3 (`9a3e6c1d7b54`), and S1
(`6c2d9e4f7a13`) already added both to the `users.role` CHECK and the
one-Owner-per-organization unique index. No payment-ledger dependency exists
and none was touched.

## Recognition is not authorization

**An Owner or Manager account resolves correctly and can use no restaurant
workflow.** Nothing downstream changed: `permissions_for()` still unions the
global-role compatibility grants and `COMPATIBILITY_GRANTS` is empty for both
new roles (AUTH-007); no route authorizes through the resolved context
(AUTH-008); no service re-checks it (AUTH-009); `WorkforceContextError` still
has no HTTP response of its own (AUTH-010); the R5 discount cap still reads
`users.role` (AUTH-013). Every route gate and every service role check lists
only STAFF and ADMIN, so both new roles are refused everywhere --
`app/services/pricing.py`'s discount path refuses them outright rather than
applying a cap. Fail-closed, and deliberate.

One consequence to expect: because the authoritative gate still reads
`users.role`, a resolved Owner or Manager is *denied* a workforce route the
O3.5 policy would allow, so shadow mode records a disagreement on essentially
every workforce route such an account touches. That is the D-AUTH-05 evidence
enforcement is to be decided from, not a defect.

There is still **no write path** that creates either role: Owner designation,
transfer and recovery are CLI-only (AUTH-014/015, D-AUTH-06), Manager
appointment is AUTH-016 (D-AUTH-07). The roles are reachable today only by
inserting rows directly, which is how the tests build them.

## Not in this work

AUTH-007, AUTH-008, AUTH-009, AUTH-010, AUTH-012 and AUTH-013 are untouched,
as approved. All 11 `test_gap_*` service-authorization findings in
`tests/test_authz_baseline_services.py` remain **open**: D-AUTH-11 assigns
them to AUTH-009, which is blocked by AUTH-007. Shadow mode stays
observational and the set of enforced routes is unchanged (there is none).

## Verification

`tests/test_auth_context.py` carries the approved 17-case acceptance matrix
(108 collected in the file, 108 passed). Cases 1-16 are determined by
D-AUTH-01, D-AUTH-07 and D-AUTH-10: the four roles resolving to their own
membership role; Owner organization-scoped; Manager held at its assigned
branch; an assignment to any other branch `wrong_branch`; customers excluded
without a workforce query; missing / revoked / ambiguous / foreign-organization
/ unassigned context failing closed for both new roles; an inactive Owner or
Manager ineligible rather than an error, and `staff_approved` not gating
either; 12 legacy-global-role-versus-membership-role conflicts failing closed;
and recognition granting nothing, with `refunds.create` denied to a Manager.

**Case 17 (target scope) is pinned as current behaviour, not specified.**
R1-R3 are AUTH-012 and D-AUTH-03 records its technical design as not
finalized, so no outcome was invented: the test asserts that the target id is
*recorded* on the decision and does not change the answer, whoever the target
is. It must be rewritten when AUTH-012 defines the rule.

Two scenarios are **not constructible** and are documented as such in the
tests rather than faked: a Manager assigned to branch X reaching branch Y
(one branch per installation is an O1 invariant the resolver enforces first,
so the rule is tested through an assignment naming a non-local branch), and
a genuine second organization or branch row (the identity check refuses it
before the rule under test is reached, so a non-existent id is used with
foreign-key checks off, the pattern the O3.4 tests already use).

Deliberately changed pinned tests, each listed: `tests/test_auth_context.py`
`WORKFORCE_ROLES` (now the four workforce roles, with both new roles asserted
to hold no compatibility grant) and `test_a_stored_owner_role_is_rejected`
(extended to MANAGER; still `unexpected_owner` for every non-Owner global
role). No test was weakened or removed. `tests/test_role_matrix.py`,
`tests/test_membership_roles.py` and `tests/test_authz_shadow.py` needed no
change: every `unexpected_owner` case they pin uses an ADMIN or STAFF global
role, which is still refused.

**SQLite only. MySQL is not verified and is not claimed.**

## Files changed

`app/services/auth_context.py` (`WORKFORCE_ROLES`, the two `_EXPECTED_*_ROLE`
maps, the narrowed `unexpected_owner` guard, docstring),
`app/services/organization.py` (`MEMBER_ROLES`, `organization_role_for`,
`branch_role_for`, `_role_issues`, two refusal messages),
`app/services/authz_shadow.py` (docstring only -- `decide()` already answered
both roles from the policy), `tests/test_auth_context.py` (the 17-case
matrix and the two re-pointed assertions), `docs/SECURITY.md` (new section
4.2), `docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md` (AUTH-006 status
and evidence), `docs/PROJECT_PROGRESS.md`. No route, view, model, migration,
payment-ledger or enforcement code changed.

## Next

Review and approval. AUTH-007 is implemented below. Then AUTH-010, then
AUTH-008 enforcement, which comes only after the disagreement log has been
reviewed.

---

# AUTH-007 -- Membership-based permission resolution (D-AUTH-02)

**Implemented, not approved and not committed.** Enforcement is **not**
enabled. This milestone changes what a permission answer is *computed from*;
it changes no response, because nothing computes one yet.

## The decision

> Membership-role grants **replace** compatibility grants; they are not
> unioned. No broader global-role fallback when membership resolution fails.
> A Manager must not regain Admin-only permissions such as `refunds.create`.
> -- D-AUTH-02, approved by the product owner 2026-11-17 (G1)

Two implementation decisions were approved with this plan on 2026-11-19:
**Option A** (the runtime grant maps mirror the approved O3.5 policy
explicitly rather than importing it) and the **D-AUTH-08 trust statement**
now recorded in `docs/SECURITY.md` §4.3.

## What this adds

`permissions_for()` (`app/utils/permissions.py`) used to return
`COMPATIBILITY_GRANTS[global_role]` unioned with two empty membership-role
maps. It now answers from the membership role alone:

| The context carries | The answer |
| --- | --- |
| an organization role (`owner`, `admin`) | that role's grant set, organization-wide |
| no organization role, a branch role (`manager`, `staff`) | that role's grant set, **with** the branch it is held at |
| a branch role but no branch | nothing |
| no membership role | nothing -- no fallback (D-AUTH-02) |
| a customer global role | nothing, whatever role is attached (D-AUTH-10) |
| inactive, or STAFF awaiting approval | nothing (D-AUTH-10) |

Exactly one role decides, the organization role first -- no union of the
two, no second chance for what the first policy denied. It is the same rule,
in the same order, as `app/services/authz_shadow.py`'s `_policy_for` /
`decide`, which was **not** touched: that module reads the policy directly,
and a test now checks the two agree for every role and every permission.

**The customer guard was added while writing the 180-case expectations.**
A customer is *eligible* (active, and `staff_approved` gates STAFF only), so
under a membership-role-only rule a context built by hand with a customer
global role and a membership role would have held that role's permissions --
where the old union held nothing, because `COMPATIBILITY_GRANTS[CUSTOMER]`
is empty. No such context can be resolved (CUSTOMER is not a workforce role
and may not hold a membership row), but D-AUTH-10 states that customers hold
no workforce permission and `decide()` already answers `not_workforce`
first, so the guard makes the guarantee structural instead of merely
unreachable, and keeps the two functions in step.

**The grant maps are a mirror, pinned in both directions.**
`ORGANIZATION_ROLE_GRANTS` / `BRANCH_ROLE_GRANTS` now hold the approved
policy's allowed sets, written out in full per role like the policy itself.
They are mirrored rather than imported because `app/utils/role_matrix.py`
imports `app/utils/permissions.py` -- the dependency cannot be reversed --
and because the policy validates itself at import and raises
`PolicyDefinitionError` on a definition it cannot accept, which must not
become an application-startup or authorization-path failure. Parity is
asserted per role **in both directions**, so neither side can gain or lose a
permission alone, and `_validate_grants()` raises `GrantDefinitionError` at
import for an incomplete map, a non-frozenset grant, or a branch role
carrying organization-scoped authority.

`COMPATIBILITY_GRANTS` stays as **reference evidence only** -- the O3.1
baseline per global role, which AUTH-008 needs in order to state route by
route what it changes. No decision reads it.

## Resolution is not enforcement

**Nothing reads any of this.** No route and no service calls
`permissions_for()`, `has_permission()` or `require_permission()`; every gate
is still `require_role` on `users.role`, as the O3.1 baseline pins. A new
test asserts that by AST over every production module, so the guarantee is
structural rather than a claim -- and it is what AUTH-008 will break
deliberately, route by route. `require_role`, `login_required`,
`customer_required`, session revocation, the 36 customer/public route pairs
and every service's own `actor.role` check are untouched. R1--R3 are still
`NOT_ENFORCED` metadata (AUTH-012) and the R5 cap still reads `users.role`
(AUTH-013).

The measured effect on a **resolved** context, which is the regression
statement for this milestone:

| Role | Before | After | Difference |
| --- | --- | --- | --- |
| Branch Staff | 10 | 10 | **none** -- the Branch Staff policy is exactly the staff compatibility grant |
| Organization Admin | 24 | 25 | `organization.view`; nothing removed |
| Owner | 0 | 26 | the whole set, from membership policy |
| Branch Manager | 0 | 14 | the whole set, still denied all 12 its policy denies |
| Customer | 0 | 0 | none |

`organization.view` is the only widening for a role that exists today, and
it is mapped to **no route and no service** (a test pins that, listing the
two files that so much as name it). It is flagged for the product owner, not
invented here.

One deliberate behaviour change with no user-visible effect: a
**membership-blind** context -- every context `auth_context_for_user()`
builds, by its own contract -- now holds nothing where it used to hold its
global role's grants. That is fail-closed and reaches no user, because the
one helper affected, `@permission_required`, guards no route. AUTH-008
re-points it at the resolver; until then its response parity with
`require_role` holds for every denied account class and is deliberately
suspended for the classes the legacy gate admits, which it now refuses with
the same `_forbidden()` 403.

## Not in this work

AUTH-008, AUTH-009, AUTH-010, AUTH-012, AUTH-013 and AUTH-018 are untouched.
All 11 `test_gap_*` service-authorization findings in
`tests/test_authz_baseline_services.py` remain **open** (D-AUTH-11 assigns
them to AUTH-009, which this milestone unblocks). Shadow mode stays
observational, its evaluator unmodified, and the set of enforced routes is
unchanged (there is none). No AUTH-006 or O3.6 work was redone: the resolver
is reused exactly as committed.

## Verification

`tests/test_permission_resolution.py` is new (305 tests) and carries:

- the **104-case acceptance matrix** -- 4 membership roles x 26 permissions,
  the MRDR's named criterion ("a test proving no role holds a permission its
  O3.5 policy denies"). Checked in both directions, so it cannot pass by
  granting nothing: every denied permission is refused *and* every allowed
  one is held. Stated again as four set equalities, and as the approved
  counts (Owner 26/0, Admin 25/1, Manager 14/12, Staff 10/16);
- bidirectional policy <-> runtime parity and completeness, per role, plus
  three `GrantDefinitionError` tests (incomplete map, organization-scoped
  branch grant, non-frozenset) and an AST check that the validator raises
  rather than asserts;
- the 45 context shapes for "replace, never union", the Manager-under-ADMIN
  conflict permission by permission, organization vs branch scope (18
  branch-scoped x 2 branch states, 8 organization-scoped x 2 branch roles),
  eligibility (16 cases) and the customer guard;
- the resolved path end to end: an enrolled account of each of the four
  roles resolving to exactly its policy set, and revoked / missing
  membership, missing assignment, an assignment to another branch, an
  inactive account and a customer all yielding no permission;
- unknown and raw identifiers denied to an **Owner** context, so the denial
  is the type check rather than an empty grant;
- enforcement-off: the AST check above, `POLICY_RESTRICTIONS` all
  `NOT_ENFORCED`, and shadow-mode agreement for every role and permission.

Deliberately re-pointed pinned tests, each with its before/after written in
the test itself and **no test deleted or weakened**:

- `tests/test_role_matrix.py`: the 180-case context matrix
  (`test_permissions_for_ignores_the_policy` ->
  `test_permissions_for_answers_from_the_policy`, now 180 exact sets drawn
  from the policy instead of 5 from the compatibility map);
  `test_runtime_role_grant_maps_are_still_empty` -> parity with the policy;
  the branch-manager test (held none of the manager additions -> holds
  exactly those four and none of the 12 denied, for three global roles); the
  R1--R3 metadata tests (split, so the membership-blind case is asserted
  separately); the resolver-side grant test (now asserts the measured
  Admin/Staff delta); and the policy-reader allowlist **split** into "may
  import" (nobody new) and "may mention" (`app/utils/permissions.py`, which
  must document the mirror and where its parity is pinned) -- the AST import
  check still covers every production module, including that one.
- `tests/test_permissions.py`: 13 re-points. The two gate-evidence tests now
  read `COMPATIBILITY_GRANTS` directly instead of through a context that no
  longer answers from it -- the same comparisons over the same data -- and a
  **new** companion asserts the same 54 workforce routes x 3 workforce
  account classes answer identically from a *resolved* membership context,
  which is what makes AUTH-008's migration safe for today's accounts.
- `tests/test_membership_roles.py` (2) and `tests/test_authz_shadow.py` (1).

The **fresh-interpreter policy-import inertness probe is unchanged and still
passes**: importing the policy still alters no grant map, no scope and no
`permissions_for` answer.

**SQLite only. MySQL is not verified and is not claimed.**

## Files changed

`app/utils/permissions.py` (the resolution rule, the two grant maps,
`GrantDefinitionError` / `_validate_grants`, docstrings),
`app/utils/role_matrix.py` (**docstring only** -- two passages AUTH-007
falsified; no policy data, validation or logic),
`tests/test_permission_resolution.py` (new), `tests/test_permissions.py`,
`tests/test_role_matrix.py`, `tests/test_membership_roles.py`,
`tests/test_authz_shadow.py`, `docs/SECURITY.md` (new section 4.3, including
the D-AUTH-08 trust statement),
`docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md` (AUTH-007, and AUTH-002's
union constraint recorded as resolved), `docs/PROJECT_PROGRESS.md`. No route,
view, service, decorator, model, migration or payment-ledger change; no
migration was needed.

## Next

Review and approval. Then, in dependency order: **AUTH-010** (the HTTP answer
for a broken workforce context, D-AUTH-04), then **AUTH-008** route
enforcement -- which needs the shadow disagreement log reviewed first
(D-AUTH-05) and must re-point `@permission_required` at the resolver -- and
then **AUTH-009**, whose 11 service findings this milestone unblocks.

---

# DC13 — D-POS-02: bill numbering and 58/80 mm receipt paper (2026-11-20)

The owner answered D-POS-02 in part. Only the approved work was built; the
unresolved part was left unresolved on purpose.

## Decided by the owner

1. **The order id is the bill number.** No separate invoice sequence, no
   gapless numbering at this stage.
2. **Both 58 mm and 80 mm** thermal rolls are supported.
3. **The legally required receipt fields are explicitly unresolved.**

## What changed

**Numbering needed no behaviour change** — the receipt already printed the
order id — so what it got was guards: the bill is labelled `Bill / order
#<id>`, and tests assert no second number is printed, that a reprint prints
the same number, and that **no table, column or sequence in the mapped
schema allocates an invoice number**. The declined option is asserted
absent rather than assumed absent.

**Paper width was the real work.** `app/services/receipt.py` (new) holds the
two layouts; `restaurant_profile.receipt_paper_width` (migration
`c3a9e5d17f64`, `NOT NULL`, server default `80mm`) holds the one this till
uses, set at `/admin/settings/restaurant`. The `@page` box is sized to each
roll's **printable** width (58 → 48 mm, 80 → 72 mm), not the paper width: a
thermal head cannot reach the edge of the roll, and the right-hand column of
a bill is every money value on it. The narrow roll is a smaller layout and
not a shorter bill — a parametrised test renders both widths and asserts the
same set of facts (every line, unit price, quantity, line total, note,
discount reason, ledger entry, settled total, balance) appears in each.

`?paper=58mm` / `?paper=80mm` previews the other roll, writes nothing
(asserted), and falls back to the configured width on anything
unrecognised — the same tolerance `coerce_page` applies.

**The statutory fields were left open**, and the receipt template says in
its own comment that no compliance claim is made. D-POS-02 is recorded as
**partly answered** and **remains the pilot blocker**.

## The migration risk worth naming

The new column carries a CHECK, so SQLite rebuilds the table — and
SQLAlchemy cannot reflect CHECK constraints, so a plain batch rebuild would
have silently dropped `ck_restaurant_profile_singleton`, the only thing
preventing a second restaurant row. The migration passes an explicit
`copy_from` definition, and the tests assert all three constraints exist
**and are still enforced** afterwards. A lost guard of that kind raises
nothing anywhere and would surface as a duplicate profile row in production.

## Not proven

**No physical printer has been tested.** POS-010 stays class E, and its
requirement is now specific: a real 58 mm and 80 mm thermal printer.

## Files changed

`app/models/enums.py` (`ReceiptPaperWidth`),
`app/models/restaurant_profile.py` (the column),
`app/services/receipt.py` (**new** — the two layouts),
`app/services/restaurant.py` (validation, the audited field set),
`app/routes/forms.py`, `app/routes/admin_settings.py`,
`app/routes/staff_orders.py` (the receipt route resolves the layout),
`app/templates/staff/receipt.html` (layout-driven stylesheet, the bill-number
label, the preview link), `app/templates/admin/restaurant.html`,
`migrations/versions/c3a9e5d17f64_add_receipt_paper_width.py` (**new**),
`tests/test_receipt_paper_width.py` (**new**, 46),
`tests/test_receipt_paper_width_migration.py` (**new**, 12), and the five
existing test files whose fixtures construct the restaurant profile form or
`RestaurantInput` (`test_m5_catalog.py`, `test_authz_baseline_routes.py`,
`test_authz_baseline_services.py`, `test_permissions.py`,
`test_service_authorization.py`). Documentation: the MRDR (POS-010, UX-008,
the D-POS-02 register row), `DECISIONS_PENDING.md`,
`VERIFICATION_CHECKLIST.md`, `RMS_FEATURE_INVENTORY.md`,
`RMS_DEVELOPMENT_COMPLETION_REPORT.md`, `PROJECT_COMPLETION_EXECUTION.md`,
`TECHNICAL_RISKS.md`, `MYSQL_VERIFICATION.md`, `DEPLOYMENT_AND_PILOT.md`,
`RELEASE_READINESS.md`, `PRODUCTION_READINESS.md`, `DATABASE.md`, `STATUS.md`.

## Evidence

`tests/test_receipt_paper_width.py` (47) and
`tests/test_receipt_paper_width_migration.py` (12), both new. Migration
chain: **26 revisions, linear, single base `abf997064564`, single head
`c3a9e5d17f64`**, no branch points; the revision was exercised upgrade →
downgrade → re-upgrade on a disposable SQLite file. Route count unchanged
at 92 — the width is a query parameter on the existing receipt route.

**Full suite: 5,146 passed, 95 skipped, 1 xfailed, 0 failed** (12m04s,
local SQLite). `tests/test_m5_migration.py`'s pinned migration head was
updated from `b7d1f4a9c382` to `c3a9e5d17f64`, which is what that guard
exists to force.

**SQLite only. MySQL is not verified and is not claimed.**

## Next

The owner's remaining D-POS-02 part: have the statutory receipt fields
confirmed by an appropriate Nepal tax authority or a qualified accountant.
Everything else in `docs/DECISIONS_PENDING.md` is unchanged.

---

# DC14 — MySQL 8.0 verification of the DC campaign (2026-11-21)

The project's largest standing risk, closed. Everything from DC1 onwards had
only ever run on SQLite.

**It was runnable all along.** The previous session concluded "blocked on
credentials" after checking for a MySQL service and for `mysql`/`mysqldump`
on `PATH`. Both checks were too narrow: a disposable `quick_junction_test`
database already existed with `ALL PRIVILEGES` granted to the application
account, and `find_mysql_binary` already falls back to the MySQL install
folder for the client binaries. No new credentials and no Docker were needed.

**MySQL 8.0.46, head `c3a9e5d17f64`, database `quick_junction_test`.** The
developer database was never written to; the safety gate that refuses any
target not named `*_test` fired correctly once during setup.

## What it found

**Nine genuine defects. Two were in product code and meant the campaign
could not be deployed on MySQL at all:** the S1 owner-slot migration refused
*every* MySQL database because MySQL escapes the quotes in
`information_schema` CHECK text (known issue #44), and the `ai_usage_events`
downgrade was impossible because it dropped an index backing a foreign key
(#45). Both had passed on SQLite indefinitely.

The rest: a DC13 CHECK that was case-insensitive on MySQL (#46); test-schema
leakage between modules, since `create_all()` does not update an existing
table (#47); four `@mysql_only` tests that could never have passed, because
`pytest.raises(Exception)` cannot catch `SystemExit` (#48); an Owner-slot
test that was demonstrating a CHECK rather than the slot it claimed to prove
(#49); a case-only ingredient-name collision (#50); and a two-admin race
that was flaky under load (#52).

**One finding stays open as a product question:** `ingredients.name`
uniqueness differs between the engines, so a SQLite installation holding both
`'Rice'` and `'rice'` cannot be migrated to MySQL (#51). Recorded as
**D-INV-02** with options and a recommendation, not decided.

## Evidence

**MySQL 8.0.46 full suite: 5,176 passed, 70 skipped, 1 xfailed, 0 failed.**
**SQLite full suite: 5,151 passed, 95 skipped, 1 xfailed, 0 failed.** Schema
matches the models after migrating (3); campaign migrations 76; ledger
concurrency under real row locks 53; backup and restore 48, with real
`mysqldump` round trips among them; all six CI guards at their exact pinned
counts — including a **new** guard for the campaign migrations, which had
none, which is why #44 and #45 survived this long.

## Files changed

`migrations/versions/6c2d9e4f7a13_add_owner_slot_and_manager_roles.py` and
`7d3e1f5a9c20_add_completion_campaign_audit_events.py` (unescape MySQL CHECK
text), `9b7c3e5d8f21_add_ai_usage_events.py` (drop the table, not its FK
index), `c3a9e5d17f64_add_receipt_paper_width.py` (dialect-aware exact-value
CHECK), `app/models/enums.py` (`exact_value_checks`, `exact_enum_column`),
`app/models/restaurant_profile.py`, `tests/conftest.py` (wipe the shared
MySQL schema after migration modules too), `scripts/verify_mysql.py` (wipe
between steps; the receipt migration added to the campaign set),
`.github/workflows/ci.yml` (the sixth guard), and the tests named above:
`test_owner_slot_migration.py`, `test_campaign_events_migration.py`,
`test_membership_roles_migration.py`, `test_mysql_concurrency.py`,
`test_inventory_reporting.py`, `test_receipt_paper_width.py`,
`test_receipt_paper_width_migration.py`.

## What this does not establish

Not CI (nothing is committed, so CI has never seen this work), not privilege
separation (one account held every privilege), not performance on MySQL (the
capacity probe only accepts SQLite), and nothing about a browser, device,
printer, live Gemini call, deployment or pilot.

## Next

Commit approval, so CI can run this; then the owner decisions, D-POS-02's
statutory fields first. Full detail in
`docs/PROJECT_COMPLETION_EXECUTION.md` (DC14).

---

---

# DC15 — the browser pass (2026-11-21)

The last verification gap that needed no hardware, no credentials and no
owner decision. DC14 recorded it as attempted and impossible: the Chrome
extension was not connected in that environment. It was connected in this
one, so the pass was run.

**Target:** Chrome, against a throwaway SQLite database in the session
scratchpad, migrated to head `c3a9e5d17f64` and seeded by
`scripts/seed_demo.py`, served by the Flask development server on
`127.0.0.1:5056`. The developer database was never touched and nothing was
committed.

**Viewport: 1265 x 575 CSS px** — the browser's own, and the only one
available. See "Not done" below.

## What was exercised

A real customer signed in, browsed the menu, added an item to the cart,
opened the cart, opened the checkout and **placed order #1**. Staff signed
in and worked the order queue, the kitchen board, the floor plan and the
order detail page. The **receipt was rendered at both paper widths**
(D-POS-02): the 58 mm layout is visibly narrower than the 80 mm one, the
bill number is the order id with no invoice sequence anywhere near it, and
every money value sits inside the printable box at both widths. An admin
opened sales, operations, inventory, payments, audit, menu, accounts,
organization, assistant and the restaurant profile — whose **receipt paper
width** control is the per-installation setting DC13 added — in **both** the
light and the dark theme.

**Zero console messages of any kind** across the entire pass: not one error,
not one warning, on any page, in either theme.

Two security behaviours were confirmed incidentally, in a real browser
rather than against a header string: `GET /logout` does **not** end a
session (it redirected to the account page with the session intact — logout
is POST-only), and the **anti-framing header is enforced**, which is how the
narrow-width probe below was discovered to be impossible.

## What it found

**One real defect — known issue #53 — and it is exactly the kind this pass
existed to find.** On `/admin/reports/operations`, nine KPI tiles were
rendering as **40 px slivers with their labels clipped**: `ORDERS PREPARED`
showed as `OR PRI`, and the four "Kitchen preparation" tiles overlapped each
other at the left edge of a 957 px container.

The cause is a genuine CSS interaction, not a typo. `.qj-kpi` carries
`container-type: inline-size` so that a long money value is sized against
its own tile rather than the viewport — a deliberate and good decision. But
inline-size containment also removes the element from intrinsic-width
calculation, so as a flex item the tile no longer asks for the width of its
contents and collapses to its padding. The stylesheet already knew this: a
comment two sections further down says so, and fixes it — for
`.qj-page-header .qj-kpi` and `.qj-kitchen-head .qj-kpi`. Any **other** flex
row of tiles was unprotected, and four of them existed.

**Why nothing caught it.** Every template rendered valid HTML. Every test
passed. The DC10 structural audit asks whether tables can overflow and
whether anything is pinned wider than a phone; a tile that collapses is
neither. `scripts/http_smoke.py` fetched the page and got HTTP 200 with the
right title, because the markup was never wrong. The defect existed only in
layout, and layout only exists in a browser.

## The fix

`.qj-kpi-row > .qj-kpi { min-width: 11rem; height: auto; }`, with the class
added to the four bare flex rows: `reports/operations.html` (two rows),
`admin/payments.html`, `admin/account_detail.html` and `ai/assistant.html`.
`admin/payments.html` also gained `flex-wrap`, which it lacked — two 11 rem
tiles side by side would otherwise have forced a 320 px screen to scroll.

A global `min-width` on `.qj-kpi` would have been the one-line version and
would have been **wrong**: tiles placed by `partials/_dashboard.html` get
their width from a grid column, and 11 rem inside a `col-6` overflows a
320 px screen — trading a collapsed tile for a sideways-scrolling page. The
comment in the stylesheet now says this, so the next person does not try it.

## The guard

`tests/test_responsive_and_empty_states.py::test_every_kpi_tile_sits_in_a_container_that_gives_it_a_width`
asserts every `.qj-kpi` sits in a container that gives it a width: a grid
column, or one of the three flex-row classes. It walks each template's
`div`/`a` nesting to find the real ancestors — a fixed lookback window was
tried first and **failed**, because the fourth tile of a row is further from
its container's opening tag than any window worth choosing. Verified by
mutation: removing `qj-kpi-row` from one row makes it fail, restoring it
makes it pass.

A second test keeps the flex-row minimum inside a 320 px screen less its
gutters, so the fix cannot later be widened into the defect it replaced.

## Also corrected

`docs/TECHNICAL_RISKS.md` rated risk 1 — MySQL unverified — **High and
pilot-blocking** in its summary table, while the section below it had been
rewritten by DC14 to say "closed 2026-11-21". The table was stale. Both now
say closed.

## Not done, and not claimed

**No page has been laid out at 390 px, 768 px or 1920 px.** Three routes to
a viewport other than the browser's own were tried, and all three failed:

1. `resize_window` reports success and changes nothing — `innerWidth` stays
   at 1280 through every attempt, including after leaving full screen. The
   screen here is 1280 x 800 CSS px, so 1920 px was out of reach regardless.
2. Rendering a page in a 390 px same-origin iframe: blocked by the
   application's own anti-framing header.
3. `window.open` with a 390 px feature string: blocked without a user
   gesture.

Recorded rather than skipped, with the exact procedure to close it in
`docs/TECHNICAL_RISKS.md` section 6. Nothing about devices, printers, a live
Gemini call, CI, deployment or a pilot is established by any of this.

## Files changed

`app/static/css/app.css` (the `.qj-kpi-row` rule, and the comment explaining
why it is not global), `app/templates/reports/operations.html`,
`app/templates/admin/payments.html`,
`app/templates/admin/account_detail.html`, `app/templates/ai/assistant.html`,
`tests/test_responsive_and_empty_states.py` (two guards and the
nesting walk), and the documentation: `docs/TECHNICAL_RISKS.md` (section 6
rewritten, risk 1 reconciled), `docs/STATUS.md`,
`docs/VERIFICATION_CHECKLIST.md` (CUST-019, KITCHEN-007, UX-012),
`docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md`,
`docs/RMS_FINAL_COMPLETION_REPORT.md`, `docs/PROPOSED_COMMITS.md` and this
file.

## Known issues

**#53 — closed the day it was found.** See `docs/STATUS.md` "Open known
issues".

## Next

Unchanged, and all of it is the owner's: commit approval, so CI can run any
of this; D-POS-02's statutory receipt fields, which block the pilot; D-INV-02;
the other 19 decisions; D-NFR-01; and a Gemini key and devices when a pilot
is scheduled.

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

## Documentation corrected at campaign close

Five statements in the authoritative documents had drifted out of true and
were reconciled during DC15–DC17. They are listed because a reader who
spots one later should know it was found rather than missed:

1. `docs/TECHNICAL_RISKS.md` rated risk 1 (MySQL unverified) **High and
   pilot-blocking** in its summary table while the section below it, which
   DC14 rewrote, said "closed 2026-11-21".
2. `docs/RELEASE_READINESS.md` still listed MySQL verification among the
   four kinds of missing evidence.
3. NFR-001 in the register carried a "**Current evidence:** none. Capacity
   has never been measured" bullet directly above two measurement sections.
4. `docs/PRODUCTION_READINESS.md` C6 said the staff queue, customer
   history and payments/audit views were **unpaginated** — they have been
   paginated since DC3/DC5, and the last of them since DC12. C2 said
   registered-user capacity was NOT STARTED / UNKNOWN.
5. `docs/STATUS.md`'s "Next planned milestone" named **O3.6 as not
   started**, when its shadow-mode part shipped in `e472ef0` and AUTH-006
   in `af7105d`.

`docs/RMS_DEVELOPMENT_COMPLETION_REPORT.md` was additionally given a
superseded-by banner naming exactly which of its statements DC13–DC17 have
overtaken, rather than being edited in place — it is the record of a
position that was true on 2026-11-20.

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
