# TAVORA — Current Status

**This is the authoritative statement of the current state.** It describes the
code that exists today. Milestone history lives in `docs/PROJECT_PROGRESS.md`
(historical log, not a status page).

> **TAVORA v0.9.0 is an audited prototype baseline. It is NOT approved
> for production deployment.** The go-live gate is
> [`docs/PRODUCTION_READINESS.md`](PRODUCTION_READINESS.md); almost every
> production item there is NOT STARTED.

---

## Baseline record (verified 2026-10-03)

| Item | Value | How it was verified |
| --- | --- | --- |
| Release | **v0.9.0** (annotated tag on the audited commit) | `git tag` |
| Baseline commit | `201f55ae7b4c2b2b20e5fd140387baa6f99bd102` (`201f55a`) | `git rev-parse` |
| Migration head | **`f3a6d9b2e8c5`** — 11 linear revisions, single head | Alembic `ScriptDirectory.get_heads()` |
| Python (production CI baseline) | **3.11** (CI rehearsed in `python:3.11-slim`, 3.11.17) | CI workflow + container run |
| Python (local dev machine) | 3.10.11 | `.venv` |
| Supported Python range | 3.10–3.11 only: `numpy==1.24.3` has no wheels for 3.12+ | `requirements.txt` |
| Tests collected | **725** | pytest |
| SQLite, full repository (`models/` present, Python 3.10) | **718 passed, 7 skipped, 0 failed** — the 7 skips are the MySQL-only concurrency tests | local run |
| SQLite, clean checkout (no `models/`, Python 3.11) — what CI sees | **713 passed, 12 skipped, 0 failed** — 7 MySQL-only + 5 that need the git-ignored `models/` | `python:3.11-slim` container |
| MySQL 8.0 (disposable container), full repository | **724 passed, 1 skipped, 0 failed** — the skip is known issue #32 (full downgrade to base) | local run against `mysql:8.0` (8.0.46) |
| MySQL 8.0, clean checkout (Python 3.11) — what CI sees | **719 passed, 6 skipped, 0 failed** — #32 + 5 `models/` tests | container run |
| MySQL concurrency tests | **7 of 7 executed and passed** (not skipped) | `pytest tests/test_mysql_concurrency.py -v` |
| Runtime dependency audit | `pip-audit -r requirements.txt`: **no known vulnerabilities** | pip-audit 2.10.1 |
| AI-stack dependency audit | `requirements-ai.txt`: **13 known advisories** in torch, transformers, accelerate — see below | pip-audit 2.10.1 |
| Branch protection on `main` | **Not verified / not configured by tooling** — see `docs/RELEASE_PROCESS.md` | no `gh` CLI or API access available |

### Why the 7 MySQL tests skip by default

`tests/test_mysql_concurrency.py` has an autouse fixture that skips unless the
engine dialect is `mysql`. The default test database is in-memory SQLite, which
cannot reproduce InnoDB row locks or concurrent connections, so the races are
only meaningful on MySQL. They run when `TEST_DATABASE_URL` points at a
disposable `*_test` MySQL database (`tests/conftest.py` refuses any other name).
CI's `test-mysql` job does exactly that and then fails if any of the seven is
skipped.

### Dependency audit

Runtime (`requirements.txt`, resolved with its unpinned transitive packages):
clean.

Optional AI stack (`requirements-ai.txt`, **not** required to run the web
application; the explanation feature degrades to "unavailable" without it):

| Package | Pinned | Advisories | Fixed in | Upgrade available without breakage? |
| --- | --- | --- | --- | --- |
| torch | 2.10.0 | PYSEC-2025-194 (CVE-2025-3000, `torch.jit.script`), PYSEC-2026-139 (CVE-2026-4538, pt2 loading) | 2.13.0 / none listed | Not evaluated in M0 |
| transformers | 4.57.1 | 10 entries (7 unique CVEs: CVE-2025-14929, CVE-2025-14930, CVE-2026-1839, CVE-2026-4372, CVE-2026-5241, CVE-2026-9856, CVE-2026-80047) — deserialization/remote-code paths in model/checkpoint loading, `Trainer` RNG-state loading, a path traversal | 5.x (5.0.0 – 5.10.0); some have no fix listed | **No, not as a simple bump**: `requirements-ai.txt` documents that `peft==0.17.1` cannot import from transformers 5.x |
| accelerate | 1.14.0 | PYSEC-2026-3804 (CVE-2026-69112, checkpoint path traversal) | none listed | — |

Exposure in this application: the model and adapter are loaded from a local,
operator-controlled directory with `local_files_only=True` and the Hugging Face
offline flags set; no request input names a path or a model. The advisories are
mostly about loading **untrusted** checkpoints. That reduces, but does not
remove, the risk. **Decision for M0: record, do not upgrade.** The AI stack is
to be disabled by default in production (Phase 1), and the stack is revisited
as a whole (torch + transformers + peft together) before it is ever enabled for
a client. CI reports these advisories without failing.

### Dependency state (M0)

- `requirements.txt` and `requirements-ai.txt` pin direct dependencies with `==`.
- **Transitive dependencies are not pinned** (Werkzeug, Jinja2, WTForms,
  itsdangerous, …), so two installs on different days can differ. A
  hash-locked file is a Phase 4 task. No dependency was changed in M0.
- MySQL 8.0 (the tested server line) reached end of life in April 2026. MySQL
  8.4 LTS has **not** been tested.

---

## Unreleased changes since v0.9.0

| Item | Value |
| --- | --- |
| M1 — production admin bootstrap | `flask create-admin` (`app/cli.py`, `app/services/auth.create_admin`), 14 tests in `tests/test_create_admin.py` |
| Migration head | **`a7c2e9d4b1f3`** (12 linear revisions) — adds `admin_created` to the audit-event CHECK |
| Tests collected | **739** |
| SQLite | **732 passed, 7 skipped, 0 failed** (7 = MySQL-only concurrency tests) |
| MySQL 8.0 (disposable container) | **738 passed, 1 skipped, 0 failed** (skip = known issue #32); all 7 concurrency tests executed and passed |
| Dependencies | unchanged since v0.9.0 |
| M2 — Phase 1A security hardening | `ProxyFix` behind `TRUSTED_PROXY_COUNT` (default 0); customer checkout CUSTOMER-only, takeaway/online only, no table; reservation cap (`RESERVATION_ACTIVE_LIMIT`, default 2) under a row lock; business change + audit row in one transaction; `/account/me|staff|admin` removed; Argon2 rehash on login; failed-login audit stores a keyed identifier, not the username; `LLM_ENABLED` defaults to false. Details: `docs/SECURITY.md` §18 |
| Migration head after M2 | **`a7c2e9d4b1f3`** — unchanged (M2 needs no schema change) |
| Tests collected after M2 | **812** (72 new in `tests/test_m2_security.py`, 1 new MySQL race) |
| SQLite after M2 | **804 passed, 8 skipped, 0 failed** (8 = MySQL-only concurrency tests) |
| MySQL 8.0.46 after M2 (disposable container) | **811 passed, 1 skipped, 0 failed** (skip = known issue #32) |
| MySQL concurrency after M2 | **8 of 8 executed and passed** (stable over 5 consecutive runs) |
| M3 — staff order entry | `/staff/orders/new` (STAFF/ADMIN): dine-in or takeaway over the existing `checkout()`; seatable tables only (AVAILABLE/RESERVED, no open order), checked on a `FOR UPDATE`-locked row; server-side prices and 1–20 quantities; `order_created` audit in the same transaction. Details: `docs/SECURITY.md` §19 |
| Migration head after M3 | **`a7c2e9d4b1f3`** — unchanged (M3 needs no schema change) |
| Tests collected after M3 | **861** (48 new in `tests/test_m3_staff_orders.py`, 1 new MySQL race) |
| SQLite after M3 | **852 passed, 9 skipped, 0 failed** (9 = MySQL-only concurrency tests) |
| MySQL 8.0.46 after M3 (disposable container) | **860 passed, 1 skipped, 0 failed** (skip = known issue #32) |
| MySQL concurrency after M3 | **9 of 9 executed and passed** (stable over 5 consecutive runs) |
| M4 — account security & staff onboarding | password change (`/account/password`); admin account management (`/admin/accounts`: list, deactivate/activate, reset codes, staff invitations); one-time codes redeemed at `/account/setup`; public `/register/staff` removed; revocation via `session_version`; last-active-admin protection. Details: `docs/SECURITY.md` §20 |
| Migration head after M4 | **`e8b4d2a6c913`** (13 linear revisions) — adds `account_tokens` and 8 audit events |
| Tests collected after M4 | **922** (59 new in `tests/test_m4_account_security.py`, 2 new MySQL races) |
| SQLite after M4 | **911 passed, 11 skipped, 0 failed** (11 = MySQL-only concurrency tests) |
| MySQL 8.0.46 after M4 (local `quickjunction_test`) | **921 passed, 1 skipped, 0 failed** (skip = known issue #32) |
| MySQL concurrency after M4 | **11 of 11 executed and passed** (stable over 5 consecutive runs) |
| M5 — menu & restaurant foundation | single-row restaurant profile (`/admin/settings/restaurant`, audited) shown in the customer shell; category/item display order; Nepali names/descriptions with an English/नेपाली menu switcher and a vendored Devanagari font; staff sold-out control (`/staff/menu`); one public-menu rule (`public_menu_query`). Details: `docs/SECURITY.md` §21 |
| Migration head after M5 | **`c2d5f8a1b3e6`** (15 linear revisions) — `restaurant_profile`, `sort_order` columns, two translation tables, `restaurant_profile_changed` audit event |
| Tests collected after M5 | **1032** (108 in `tests/test_m5_catalog.py`, 1 in `tests/test_m5_migration.py`, 1 new MySQL race) |
| SQLite after M5 | **1020 passed, 12 skipped, 0 failed** (12 = MySQL-only concurrency tests) |
| MySQL 8.0.46 after M5 (local `quickjunction_test`) | **1031 passed, 1 skipped, 0 failed** (skip = known issue #32) |
| MySQL concurrency after M5 | **12 of 12 executed and passed**, stable over 5 consecutive runs |
| Dependencies after M5 | unchanged (the Devanagari font is a vendored static file, OFL-1.1) |
| Dependency audit (M2 re-run) | runtime: no known vulnerabilities; AI stack: same 13 advisories, accepted for the disabled-by-default optional model (`docs/SECURITY.md` §18.9) |
| Locale fix + M6.1 — customer design system | Fixed the unselected language-switcher button (dark on dark over hero photos) and a leak where a Nepali choice carried into the staff/admin console; then the Obsidian + Champagne customer design system: three-shell `base.html` (site/neutral/operations), mobile-first nav with a phone bottom bar, redesigned home/menu/dish pages. Presentation only: no route, model, migration, authorization, CSRF, availability, order or security-policy change. Details: `docs/PROJECT_PROGRESS.md` "M6.1 — Customer Design System Foundation" |
| Migration head after locale fix + M6.1 | **`c2d5f8a1b3e6`** — unchanged (presentation-only, no schema change) |
| SQLite after locale fix + M6.1 | **1071 passed, 12 skipped, 0 failed** (12 = MySQL-only concurrency tests) |
| MySQL 8.0.46 after locale fix + M6.1 (`quickjunction_test`) | **1082 passed, 1 skipped, 0 failed** (skip = known issue #32); all 12 concurrency tests executed and passed |
| M6.2 — responsive customer order layouts | Checkout's "Place order" button rebranded from the operations green to the customer brand colour; the three preference pages' headings standardized to the `qj-page-header`/`qj-eyebrow` pattern already used elsewhere; cart, checkout and order-history pages now render a second, mobile-only `.qj-panel` card layout (`d-md-none`) alongside the unchanged desktop `<table>` (`d-none d-md-block`), sharing the same forms, fields and CSRF tokens; the cart and checkout totals panels now use the existing `.qj-summary`/`.qj-summary__total` component instead of ad hoc markup. Presentation only: no route, model, migration, authorization, CSRF, pricing or order-logic change. Commits: `6357098`, `2e549022a0c43985f2719fb46d88a119b0e0c6a9` |
| Migration head after M6.2 | **`c2d5f8a1b3e6`** — unchanged (presentation-only, no schema change) |
| Tests collected after M6.2 | **1104** (11 new in `tests/test_m6_2_responsive.py`) |
| SQLite after M6.2 | **1092 passed, 12 skipped, 0 failed** — verified 2026-11-01 |
| MySQL after M6.2 | **not run.** The 12 MySQL-only concurrency tests have not been re-verified against a real MySQL instance since M6.2 landed; their last confirmed pass was at the locale fix + M6.1 state above |
| M7.4 — inventory concurrency fix (closes known issue #35) | Commit `67bbb74`, 2026-11-02; not recorded in this table when it shipped. `deduct_for_order` now locks every needed ingredient (`SELECT ... FOR UPDATE`, ascending id order) at order completion and refuses the whole `→ COMPLETED` transition if stock is short, instead of letting a served order drive stock negative. Checkout's `shortages()` check is unchanged and explicitly advisory-only. Details: `docs/PROJECT_PROGRESS.md` "M7.4 — Inventory Concurrency Fix" |
| Migration head after M7.4 | unchanged (no schema change — the fix is locking + control flow only) |
| Tests after M7.4 | `tests/test_inventory.py::test_completion_refused_when_stock_is_insufficient` (replaces a test asserting the old behavior) + new MySQL-only race `tests/test_mysql_concurrency.py::test_two_orders_racing_to_complete_cannot_oversell_a_scarce_ingredient`; CI's concurrency guard count moved 12 → 13 at this commit (now 15, see M7.5.4.7 below) |
| M7.5.4 — payment-ledger legacy-data reconciliation utility | Builds on the M7.5.1 payment ledger foundation, M7.5.2 ledger-backed payment/refund service, and M7.5.3 live route cutover (all shipped since this table's M6.2 entry above, undocumented here until now). `scripts/reconcile_payment_ledger.py`: a standalone, dry-run-by-default, `--apply --confirm "RECONCILE <n>"`-gated operator tool that backfills a ledger entry for any order paid through the legacy route after the M7.5.1 migration ran but before the M7.5.3 cutover deployed (see `app/services/payment_ledger.py`'s "Cross-path note"). One order per transaction, lock-then-reverify, never an unconditional settlement overwrite; an inconsistent record is reported for manual review, never guessed at. Details: `docs/PRODUCTION_READINESS.md` P7 |
| Tests collected after M7.5.4 (**interim checkpoint, superseded by M7.5.4.7 below -- not the current total**) | **1279** (13 new in `tests/test_payment_ledger_reconciliation.py`, 1 new MySQL race in `tests/test_mysql_concurrency.py`) |
| SQLite after M7.5.4 | **1258 passed, 21 skipped, 0 failed** |
| MySQL after M7.5.4 | **not run against a real installation.** The script and its tests have been exercised locally against SQLite only, plus one opt-in test/race written for `TEST_DATABASE_URL` MySQL but not executed in this session (no local MySQL available) -- **no production reconciliation has been performed** |
| M7.5.4.7 — retire legacy payment writers | `app/services/payments.py` (the legacy `record_payment`/`refund_payment`, unreachable from any live route since M7.5.3) is **deleted outright**, closing the post-commit race a legacy refund could otherwise win after reconciliation already committed. `app/services/payment_ledger.py` is now the *only* code that can write a payment or refund, in production or in tests. The legacy `payments` table, its model, and `scripts/reconcile_payment_ledger.py` are unchanged -- historical rows remain readable and reconcilable exactly as before. Tests that exercised the retired functions' own business rules (double-payment/refund-bound/stale-refund concurrency) were removed as redundant with the equivalent, already-existing `test_payment_ledger_service.py` coverage for the ledger-backed path; tests that used the legacy functions only as fixtures to build a "legacy-paid, pre-ledger order" (the UI reconciliation guard, the reconciliation script's own tests, the M7.5.4.4 stale-read regression) were rewritten against a new `make_legacy_payment`/`refund_legacy_payment` test fixture in `tests/conftest.py` that inserts the same row shape directly. Details: `docs/PROJECT_PROGRESS.md` "M7.5.4.7". |
| Tests collected after M7.5.4.7 | **1269** (11 legacy-writer-specific tests removed from `tests/test_payments.py`; 2 redundant legacy-writer concurrency tests removed from `tests/test_mysql_concurrency.py`, now 15) |
| SQLite after M7.5.4.7 | **1249 passed, 20 skipped, 0 failed** |
| MySQL after M7.5.4.7 | **not run against a real installation** (same as M7.5.4 -- no local MySQL server available this session); **no production reconciliation has been performed** |
| M7.5.4.9 — payment-ledger integrity audit (standing, read-only) | Commit `d425b72`, 2026-11-07; not recorded in this table when it shipped. `scripts/audit_payment_ledger.py` -- a **permanent** operator/CI health check (not a one-time migration tool like M7.5.4): checks the ledger's internal consistency and its agreement with `Order.amount_settled` and the legacy `payments` table; never writes anything. Exit codes: 0 clean, 1 finding or malformed/disallowed target, 2 no database URL given. Details: `docs/PROJECT_PROGRESS.md` "M7.5.4.9" |
| Tests collected after M7.5.4.9 | **+24** (`tests/test_payment_ledger_audit.py`) |
| M7.5.5.1 — real-schema backup → restore → payment-ledger-audit drill | Commits `c048e8f` (added, 2026-11-08), `3b9cd36` (reverted same day -- MySQL CI job hung reproducibly on 2 consecutive runs, ~38 min with no output before the 45-min timeout), `3fb5c7d` (re-added with the metadata-lock issue fixed, 2026-11-08). Proves the *actual* schema (orders/payments/payment_ledger_entries, real FKs and CHECKs) round-trips through a real `mysqldump`/restore cycle and still passes the M7.5.4.9 audit afterward -- closing the one gap `test_live_backup_and_restore_drill`'s single custom table never covered. Details: `docs/PROJECT_PROGRESS.md` "M7.5.5.1" |
| Tests collected after M7.5.5.1 | **1314** (+1 MySQL-only, `tests/test_payment_ledger_backup_restore_drill.py`) |
| SQLite at this checkpoint (commit `3fb5c7d`) | **1286 passed, 28 skipped, 0 failed** -- CI run `42489009615`, confirmed SUCCESS via `gh run view` |
| MySQL 8.0 at this checkpoint | **1307 passed, 7 skipped, 0 failed** -- same CI run; concurrency guard **15 passed** (not skipped) |
| S1 — shared rate limiting | **S1-A** (commit `60195ae`): Redis sliding-window limiter, per-process fallback, `REDIS_URL` required in production; CI green on SQLite, MySQL 8.0, `redis:7.4` and the dependency audit. **S1-B** (commit `9ca483b`, verified and closed): the limiter on login, password change, registration, account setup, checkout, reservations and AI explanation; login and password change moved to atomic reserve-then-resolve; login refuses usernames outside `USERNAME_PATTERN` (MySQL accent-variant bypass). Details: `docs/SECURITY.md` §22, `docs/PROJECT_PROGRESS.md` "S1-B" |
| Tests after S1-B | +41 `tests/test_ratelimit_routes.py`, +9 `tests/test_ratelimit_redis.py` (now 23; CI guard updated to 23), +12 `tests/test_login_username_pattern.py`, +3 MySQL-only `tests/test_mysql_username_collation.py` (new CI guard: all 3 must pass) |
| SQLite after S1-B (local, Windows, Python 3.10) | **1404 passed, 49 skipped, 0 failed** (including the pre-CI corrections) — skips are the 23 Redis tests (no `TEST_REDIS_URL`) and 26 MySQL-only tests, 3 of them the new username-collation tests |
| S1-B CI verification | CI run `43231240136` on commit `9ca483bba7256434ab1e6a3201ce83be3ac96a3f` — **SUCCESS**, all four jobs green, 0 failed anywhere |
| Redis 7.4 after S1-B (CI `test-redis`) | **23 passed, 0 skipped** against a real `redis:7.4` service (guard requires exactly 23); the same job's in-memory limiter (60) and route (41) tests also passed |
| MySQL 8.0 after S1-B (CI `test-mysql`) | **1423 passed, 30 skipped, 0 failed**; concurrency guard **15 passed**; username-collation guard **3 passed** (B1 proven on MySQL's own collation). Expected skips, not failures: 23 Redis tests (no Redis service in this job), 5 AI-model tests (`models/` is git-ignored), 1 known issue #32 migration test, 1 privilege-separation drill (needs `QJ_MYSQL_ADMIN_PASSWORD`, not provided in CI) |
| SQLite after S1-B (CI `test-sqlite`) | **1399 passed, 54 skipped, 0 failed**. Expected skips, not failures: 23 Redis tests, 26 MySQL-only tests (incl. the 3 collation and 15 concurrency tests, which run in the MySQL job), 5 AI-model tests. The local count (1404 / 49) differs only by those 5 model tests, which run where `models/` exists |
| Dependency audit after S1-B | **passed** (`pip-audit`, blocking for `requirements.txt`) |
| O1 — local organization & branch identity | **Implemented and CI-verified** (commit `44e63c2`, CI run `43347276196`, all four jobs green). Three additive tables -- `organizations`, `branches`, `installation` (singleton, id = 1) -- in `app/models/installation.py`; migration **`4c7e2a9f1b38`** creates them and inserts exactly one Organization, one Branch and one Installation, named after `restaurant_profile.name`, with locally generated UUIDs and NULL `hq_id`s. Read-only `get_installation()` (`app/services/installation.py`) and `flask installation show`. No operational table, route, role or authorization changed. Details: `docs/PROJECT_PROGRESS.md` "O1" |
| Migration head after O1 | **`4c7e2a9f1b38`** (revises `e39e6dffcb5d`) |
| Tests after O1 | +27: `tests/test_installation.py` (21, all backends), `tests/test_installation_migration.py` (5, one MySQL-only), `tests/test_installation_backup_restore.py` (1, MySQL-only); new CI guard in `test-mysql`: exactly 6 O1 tests must pass, none skipped |
| SQLite after O1 (local, Windows, Python 3.10) | **1429 passed, 51 skipped, 0 failed** (S1-B baseline 1404 / 49: +25 passed, +2 MySQL-only skips) |
| O1 CI verification | CI run `43347276196` on commit `44e63c2205dbadea2a08983db40fd4ba76076014` -- **SUCCESS**, all four jobs green, 0 failed anywhere |
| MySQL 8.0 after O1 (CI `test-mysql`) | **1450 passed, 30 skipped, 0 failed** (S1-B: 1423 / 30 -- +27 passed, no new skips: all 27 O1 tests executed on MySQL). O1 guard **6 passed, 0 skipped**; concurrency guard **15 passed**; username-collation guard **3 passed**. The 30 skips are unchanged from S1-B: 23 Redis tests, 5 AI-model tests, 1 known issue #32 migration test, 1 privilege-separation drill |
| SQLite after O1 (CI `test-sqlite`) | **1424 passed, 56 skipped, 0 failed** (S1-B: 1399 / 54 -- +25 passed, +2 skips: the two MySQL-only O1 tests) |
| Redis and dependency audit after O1 | Redis job passed (23 Redis tests passed, guard requires exactly 23; in-memory limiter 60 and route 41 passed); `pip-audit` passed |
| MySQL 8.0 locally | not run -- no `TEST_DATABASE_URL` on the development machine; the CI job above is the MySQL evidence |
| O2 — organization membership & branch assignment | **Implemented and CI-verified** (commit `080fd5b`, CI run `43356441796`, all four jobs green). Two additive tables, `organization_memberships` and `branch_assignments` (`app/models/organization.py`), each row `active` or `revoked`, plus a unique index on O1's `branches (id, organization_id)` (no table rebuild). Composite foreign keys make a cross-organization assignment impossible at the database level. Migration **`4f1d8b2c6a90`** gives every existing ADMIN and STAFF account -- including inactive, pending and invited staff -- one active membership and one active assignment to the local branch; customers get neither; no account field changes and no owner is chosen; it refuses (changing nothing) unless the database holds exactly one organization and one branch. `create_admin()`, `invite_staff()` and `scripts/seed_demo.py` now enroll new staff/admin accounts in the same transaction. Service `app/services/organization.py` (add/assign/revoke/reinstate, all audited atomically) and read-only `flask organization members`. **Membership grants no access**: sign-in and every permission check are unchanged and still read only `users.role`, `is_active`, `staff_approved`. No UI or write command. Details: `docs/PROJECT_PROGRESS.md` "O2" |
| Migration head after O2 | **`4f1d8b2c6a90`** (revises `4c7e2a9f1b38`) |
| Tests after O2 | +45: `tests/test_organization.py` (40, one MySQL-only), `tests/test_organization_migration.py` (5, one MySQL-only); new CI guard in `test-mysql`: exactly 45 O2 tests must pass, none skipped. Existing tests adjusted: `tests/test_foundation.py` (+2 tables), `tests/test_m5_migration.py` (head), `tests/test_installation_migration.py` (pinned to O1's revision), and the opt-in `installation_identity` fixture added to the account-creation tests in `test_create_admin.py`, `test_m4_account_security.py`, `test_demo_flow.py`, `test_ratelimit_routes.py` |
| SQLite after O2 (local, Windows, Python 3.10) | **1472 passed, 53 skipped, 0 failed** (O1 baseline 1429 / 51: +43 passed, +2 MySQL-only skips) |
| O2 CI verification | CI run `43356441796` on commit `080fd5b7b6b3cef7a4744cd9c57a4f87719cbd2b` -- **SUCCESS**, all four jobs green, 0 failed anywhere |
| MySQL 8.0 after O2 (CI `test-mysql`) | **1495 passed, 30 skipped, 0 failed** (O1: 1450 / 30 -- +45 passed, no new skips: all 45 O2 tests executed on MySQL, including the migration, populated backfill, refusal, downgrade/re-upgrade and database-constraint tests). O2 guard **45 passed, 0 skipped**; O1 guard **6 passed**; concurrency guard **15 passed**; username-collation guard **3 passed**. The 30 skips are unchanged: 23 Redis tests, 5 AI-model tests, 1 known issue #32 migration test, 1 privilege-separation drill |
| SQLite after O2 (CI `test-sqlite`) | **1467 passed, 58 skipped, 0 failed** (O1: 1424 / 56 -- +43 passed, +2 skips: the two MySQL-only O2 tests) |
| Redis and dependency audit after O2 | Redis job passed (23 Redis tests passed, guard requires exactly 23; in-memory limiter 60 and route 41 passed); `pip-audit` passed |
| MySQL 8.0 locally after O2 | not run -- no `TEST_DATABASE_URL` on the development machine; the CI job above is the MySQL evidence |
| O3.1 — authorization regression baseline (test-only) | **Implemented and CI-verified** (commit `7252adb`, CI run `43434000168`, all four jobs green). The first step of O3 (organization and branch permissions). It pins the **current** authorization behaviour before permission-based checks replace the global-role checks: every one of the 91 served (URL rule, method) pairs against eight account classes (anonymous, customer, staff, admin, inactive staff, inactive admin, pending staff, and an admin with `staff_approved` false), using valid data; sign-in by account class; customer ownership of orders and reservations; and the sensitive service functions called directly. Services that have no authorization check of their own are pinned as `test_gap_*` findings that assert the call *succeeds*; a later O3 milestone that adds the check must change the matching test on purpose. **No production code, model, migration, template, configuration or authorization behaviour changed**, and O3 permission enforcement has **not** started. Details: `docs/PROJECT_PROGRESS.md` "O3.1" |
| Migration head after O3.1 | **`4f1d8b2c6a90`** -- unchanged (test-only) |
| Tests after O3.1 | +856: `tests/test_authz_baseline_routes.py` (809), `tests/test_authz_baseline_services.py` (47), and the helper `tests/authz_baseline_world.py` (not a test module). None is backend-specific, so all 856 run on SQLite and MySQL. No new CI guard; no existing test changed |
| SQLite after O3.1 (local, Windows, Python 3.10) | **2328 passed, 53 skipped, 0 failed** (O2 baseline 1472 / 53: +856 passed, no new skips) |
| O3.1 CI verification | CI run `43434000168` on commit `7252adbd7dcdfcd7b291cf1a6bfeae6c14139de0` -- **SUCCESS**, all four jobs green, 0 failed anywhere |
| MySQL 8.0 after O3.1 (CI `test-mysql`) | **2351 passed, 30 skipped, 0 failed** (O2: 1495 / 30 -- +856 passed, no new skips). O2 guard **45 passed**; O1 guard **6 passed**; concurrency guard **15 passed**; username-collation guard **3 passed**. The 30 skips are unchanged. The job took about 27 minutes (O2: about 18) against its 45-minute timeout |
| SQLite after O3.1 (CI `test-sqlite`) | **2323 passed, 58 skipped, 0 failed** (O2: 1467 / 58 -- +856 passed, no new skips) |
| Redis and dependency audit after O3.1 | Redis job passed (23 Redis tests passed, guard requires exactly 23; in-memory limiter 60 and route 41 passed); `pip-audit` passed |
| MySQL 8.0 locally after O3.1 | not run -- no `TEST_DATABASE_URL` on the development machine; the CI job above is the MySQL evidence |
| Pending STAFF and ADMIN eligibility | **Resolved (approved 2026-11-14).** `staff_approved` applies to STAFF only. Active STAFF with `staff_approved = false` (pending) are not eligible for workforce access until approved; approved active STAFF are eligible subject to permissions and membership. ADMIN eligibility does not depend on `staff_approved`: an active ADMIN is eligible even when it is false, as `flask create-admin` creates every admin. Inactive STAFF and ADMIN are always blocked. Customers remain outside organization membership and workforce permissions. **The O3 migration does not refuse pending, inactive or invited workforce accounts**: it backfills their roles and leaves eligibility and lifecycle state unchanged; it refuses only inconsistent organization data (for example a staff or admin account without a membership, or a membership without a branch assignment row). This supersedes the earlier wording that the O3 migration refuses pending workforce accounts. It matches the existing behaviour (`AuthContext.is_eligible`, `get_current_user`); no account changes |
| O3.2 — permission foundation | **Implemented and CI-verified** (commit `f477f1a`, CI run `43450199986`, all four jobs green). New module `app/utils/permissions.py`: a catalog of **26** unique permission identifiers (`Permission`, each tagged organization- or branch-scoped); an immutable `AuthContext` built from the `User` row (never stored in the session, nothing taken from request data); evaluation helpers (`has_permission` / `permissions_for`); and reusable helpers -- `require_permission` (services; raises `PermissionDenied`) and `@permission_required` (routes; the same 401/302/403 responses as `require_role`). **Compatibility grants** state what each global role holds today: STAFF 10 permissions, ADMIN those 10 plus 14 more, CUSTOMER none; `organization.view` and `organization.owner.manage` are granted to nobody. Organization and branch role types (owner/admin, manager/staff) exist, but their grant maps are **empty**, so they grant nothing. `settings.pricing.manage` (the tax rate and staff discount cap at `/admin/settings`) is **branch-scoped**, because the `pricing_settings` row is local to each branch's database. **Nothing uses the module yet**: no route or service has been moved onto it, so authorization behaviour is unchanged. No membership enforcement, schema change, migration or production behaviour change. Details: `docs/PROJECT_PROGRESS.md` "O3.2" |
| Migration head after O3.2 | **`4f1d8b2c6a90`** -- unchanged |
| Tests after O3.2 | +548: `tests/test_permissions.py` (catalog, context, grants, denial cases, helpers, and compatibility with the O3.1 route gates and today's service role checks). None is backend-specific. No new CI guard; no existing test changed |
| SQLite after O3.2 (local, Windows, Python 3.10) | **2876 passed, 53 skipped, 0 failed** (O3.1: 2328 / 53 -- +548 passed, no new skips) |
| O3.2 CI verification | CI run `43450199986` on commit `f477f1abf2b9673d90503273e8750e79f4e2a729` -- **SUCCESS**, all four jobs green, 0 failed anywhere |
| MySQL 8.0 after O3.2 (CI `test-mysql`) | **2899 passed, 30 skipped, 0 failed** (O3.1: 2351 / 30 -- +548 passed, no new skips). O2 guard **45 passed**; O1 guard **6 passed**; concurrency guard **15 passed**; username-collation guard **3 passed**. The job took about 28 minutes against its 45-minute timeout |
| SQLite after O3.2 (CI `test-sqlite`) | **2871 passed, 58 skipped, 0 failed** (O3.1: 2323 / 58 -- +548 passed, no new skips) |
| Redis and dependency audit after O3.2 | Redis job passed (23 Redis tests passed, guard requires exactly 23; in-memory limiter 60 and route 41 passed); `pip-audit` passed |
| MySQL 8.0 locally after O3.2 | not run -- no `TEST_DATABASE_URL` on the development machine; the CI job above is the MySQL evidence |
| Pending ADMIN after O3.2 | **Resolved** -- see "Pending STAFF and ADMIN eligibility" above. O3.2's eligibility rule (`staff_approved` decides eligibility for STAFF only; an active ADMIN with it false keeps the full ADMIN grants, pinned by a test) is the approved policy |
| O3.3 — membership roles (storage and backfill) | **Implemented and CI-verified; closed** (commits `add6005` and correction `025ed55`; CI run `43602384705`, all four jobs green). The first run, `43596369223` on `add6005`, failed on MySQL; its three causes and their corrections are recorded in `docs/PROJECT_PROGRESS.md` "O3.3", "First CI run". Two nullable columns, each with a named CHECK that accepts only the exact lowercase values (or NULL): `organization_memberships.organization_role` (`owner` / `admin`, `ck_organization_memberships_organization_role`) and `branch_assignments.branch_role` (`manager` / `staff`, `ck_branch_assignments_branch_role`). The CHECK text is dialect-specific: `col IN (...)` on SQLite (byte-exact by default) and `CAST(col AS BINARY) IN (...)` on MySQL, whose collations are case- and accent-insensitive; the model and the migration emit the same text per dialect. Migration **`9a3e6c1d7b54`** validates the O2 data before any DDL (R1--R9: identity, every admin/staff account has a membership, every membership belongs to an existing admin/staff account in the local organization, no orphan or mismatched assignment, every membership -- any status, either role -- has an assignment row to the local branch, no active assignment under a revoked membership, no leftover role column or CHECK), reporting every problem at once and changing nothing on refusal; then adds each column with one `ALTER TABLE` (no table rebuild) and backfills by a fixed rule: ADMIN memberships `admin` with NULL branch roles, STAFF assignments `staff` with a NULL organization role -- on rows of every status, pending, inactive and invited accounts included. UPDATEs only: no row inserted, deleted or reactivated, no lifecycle value or audit row written, no owner or manager. Enrollment and the O2 services write the same roles; `check_consistency` and `flask organization members` report them. **Stored roles grant nothing**: the role grant maps stay empty and no route, service, eligibility or permission check changed. Recovery: `docs/DATABASE_SETUP_GUIDE.md` §11.1. Details: `docs/PROJECT_PROGRESS.md` "O3.3" |
| Migration head after O3.3 | **`9a3e6c1d7b54`** (revises `4f1d8b2c6a90`) |
| Tests after O3.3 | +84: `tests/test_membership_roles.py` (44) and `tests/test_membership_roles_migration.py` (40, four MySQL-only). New CI guard: exactly **84 passed** on MySQL. Deliberately changed: `tests/test_organization_migration.py` (pinned to O2's revision; its post-upgrade checks moved to SQL; still 5 tests, O2 guard still 45) and `tests/test_m5_migration.py` (head) |
| SQLite after O3.3 (local, Windows, Python 3.10) | **2956 passed, 57 skipped, 0 failed** (O3.2: 2876 / 53 -- +80 passed, +4 MySQL-only skips). Partial-DDL states X and Y recorded on SQLite through the real `migrations/env.py` |
| O3.3 CI verification | CI run `43602384705` on commit `025ed55d2526e9fb898b5bf8c0712a04f4cb0b24` -- **SUCCESS**, all four jobs green, 0 failed anywhere. (The earlier run `43596369223` on `add6005` failed on MySQL -- 4 failed, 2965 passed, 30 skipped, 10 errors; corrected in `025ed55`.) |
| MySQL 8.0 after O3.3 (CI `test-mysql`) | **2983 passed, 30 skipped, 0 failed** (O3.2: 2899 / 30 -- +84 passed, no new skips). O3.3 guard **84 passed, 0 skipped**; O2 guard **45 passed**; O1 guard **6 passed**; concurrency guard **15 passed**; username-collation guard **3 passed**. The 30 full-suite skips are the expected ones, unchanged from O3.2 (23 Redis, 5 AI-model, known issue #32, the privilege-separation drill); the O3.3 guard itself requires and had zero skips. The job took about 27 minutes against its 45-minute timeout |
| SQLite after O3.3 (CI `test-sqlite`) | **2951 passed, 62 skipped, 0 failed** (O3.2: 2871 / 58 -- +80 passed, +4 skips: the four MySQL-only O3.3 tests) |
| Redis and dependency audit after O3.3 | Redis job passed (23 Redis tests passed, guard requires exactly 23; in-memory limiter 60 and route 41 passed); `pip-audit` passed |
| MySQL 8.0 locally after O3.3 | not run -- no `TEST_DATABASE_URL` on the development machine; the CI job above is the MySQL evidence |
| O3.4 — membership-aware authorization context | **Implemented and CI-verified; closed** (commit `616af27` and test correction `13c0589`; CI run `43855550400`, all four jobs green). The first run, `43847697588` on `616af27`, failed two MySQL tests because of a transaction-ordering defect in the test, not in the resolver; recorded in `docs/PROJECT_PROGRESS.md` "O3.4", "First CI run". New `app/services/auth_context.py`: `resolve_auth_context(user)` and `current_resolved_auth_context()` build the `AuthContext` from the database as it is -- the local organization and branch (O1), the account's membership and branch assignment and their stored roles (O2, O3.3) -- and fill in `organization_id`, `branch_id`, `organization_role` and `branch_role`. Customers and ineligible accounts (inactive; STAFF awaiting approval) keep the existing global-only context, with no workforce lookup. An eligible workforce account (active ADMIN whatever `staff_approved` says; active approved STAFF) needs exactly one active membership in the local organization with the role its account implies (`admin` / none; `owner` rejected) and exactly one active assignment to the local branch (none / `staff`); anything else -- missing, revoked, wrong organization or branch, mismatched role, ambiguous rows, invalid installation identity, unreadable data -- **fails closed** with `WorkforceContextError` (no silent fallback to global-role grants). Read-only: two column-only queries through the caller's session inside `no_autoflush`; never flushes, writes, commits or rolls back; never stored in `g` or the session; nothing from the request is trusted. **Nothing uses it yet**: `auth_context_for_user()` / `current_auth_context()`, `COMPATIBILITY_GRANTS`, `permissions_for()`, `has_permission()`, the empty role grant maps, every decorator, route, service and session rule are unchanged, so no access changes. No migration. Details: `docs/PROJECT_PROGRESS.md` "O3.4" |
| Migration head after O3.4 | **`9a3e6c1d7b54`** -- unchanged (no migration) |
| Tests after O3.4 | +63: `tests/test_auth_context.py` (none backend-specific, so all run on SQLite and MySQL). No new CI guard; no existing test changed |
| SQLite after O3.4 (local, Windows, Python 3.10; verified locally, not CI) | **3019 passed, 57 skipped, 0 failed** (O3.3: 2956 / 57 -- +63 passed, no new skips); `tests/test_auth_context.py` alone **63 passed** |
| O3.4 CI verification | CI run `43855550400` on commit `13c0589262603b2ae66e03ca2bfae69a8531b6a5` -- **SUCCESS**, all four jobs green, 0 failed anywhere (https://github.com/ayushrijal83-ops/QuickJunction/actions/runs/43855550400). (The earlier run `43847697588` on `616af27` failed on MySQL -- 2 failed, 3044 passed, 30 skipped: the wrong-organization membership test read `user.id` inside the foreign-key helper, opening a session transaction whose REPEATABLE READ snapshot predated the helper's UPDATE; corrected in the test in `13c0589`, resolver unchanged.) |
| MySQL 8.0 after O3.4 (CI `test-mysql`) | **3046 passed, 30 skipped, 0 failed** (O3.3: 2983 / 30 -- +63 passed, no new skips, so all 63 O3.4 tests ran on MySQL). O3.3 guard **84 passed**; O2 guard **45 passed**; O1 guard **6 passed**; concurrency guard **15 passed**; username-collation guard **3 passed**. The job took about 38.5 minutes against its 45-minute timeout (O3.3: about 27) |
| SQLite after O3.4 (CI `test-sqlite`) | **3014 passed, 62 skipped, 0 failed** (O3.3: 2951 / 62 -- +63 passed, no new skips) |
| Redis and dependency audit after O3.4 | Redis job passed (23 Redis tests passed, guard requires exactly 23; in-memory limiter 60 and route 41 passed); `pip-audit` passed |
| MySQL 8.0 locally after O3.4 | not run -- no `TEST_DATABASE_URL` on the development machine; the CI job above is the MySQL evidence |
| O3.5 — workforce permission policy (defined and pinned, inert) | **Implemented and CI-verified; closed** (commit `fa4249c`; CI run `44011403083`, all four jobs green on the first run). New `app/utils/role_matrix.py` defines the approved policy for the four membership roles as immutable data. `ORGANIZATION_ROLE_POLICY` (Owner, Admin) and `BRANCH_ROLE_POLICY` (Manager, Staff) each list all 26 permissions as allowed or denied, in full: **Owner 26 / 0, Organization Admin 25 / 1** (today's ADMIN set plus `organization.view`; denied `organization.owner.manage`), **Branch Manager 14 / 12** (the STAFF set plus `tables.manage`, `payments.view`, `reports.view`, `inventory.adjust`; denied refunds, invites, the branch profile, pricing settings and every organization-scoped permission), **Branch Staff 10 / 16** (exactly today's STAFF set). Branch roles hold only branch-scoped permissions. Discount caps: 100 % for Owner and Admin, the staff cap for Manager and Staff. Restrictions a permission cannot express are recorded as metadata marked **not enforced**: R1 an Admin cannot act on the Owner; R2 an Admin may act on another Admin only while no Owner exists; R3 once an Owner exists, only the Owner may manage Admin targets and an Admin may not (R1--R3 each cover all four target-sensitive permissions -- `accounts.manage`, `organization.admins.manage`, `organization.members.manage`, `branch.members.manage` -- so none can be bypassed through another); R4 Owner designation and transfer are CLI-only; R5 the Manager discount cap equals the staff cap. Each restriction names its affected actors, protected targets, permitted actors, condition and effect as data (R3: affected actor Organization Admin, permitted actor Organization Owner, protected target Organization Admin, condition "an Owner exists"). Validated at import with explicit exceptions. **Inert**: nothing imports it; `COMPATIBILITY_GRANTS`, the (still empty) runtime role grant maps, `permissions_for()`, `has_permission()`, the helpers and decorators, `auth_context_for_user()` / `current_auth_context()`, the O3.4 resolver (still refusing stored `owner` and `manager`), routes and services are unchanged, so no access changes. No migration. Details: `docs/PROJECT_PROGRESS.md` "O3.5" |
| Migration head after O3.5 | **`9a3e6c1d7b54`** -- unchanged (no migration) |
| Tests after O3.5 | +268: `tests/test_role_matrix.py` (no database, none backend-specific; includes all 108 runtime context shapes, each checked against its exact expected permission set). No new CI guard; no existing test changed |
| SQLite after O3.5 (local, Windows, Python 3.10; verified locally, not CI) | **3287 passed, 57 skipped, 0 failed** (O3.4: 3019 / 57 -- +268 passed, no new skips); `tests/test_role_matrix.py` alone **268 passed**; all 30 mutation checks caught (run after the final correction pass) |
| O3.5 CI verification | CI run `44011403083` on commit `fa4249cc633c62ace97991ca43fada205d5a5fde` -- **SUCCESS**, all four jobs green, 0 failed anywhere (https://github.com/ayushrijal83-ops/QuickJunction/actions/runs/44011403083) |
| MySQL 8.0 after O3.5 (CI `test-mysql`) | **3314 passed, 30 skipped, 0 failed** (O3.4: 3046 / 30 -- +268 passed, no new skips, so all 268 O3.5 tests ran on MySQL). O3.3 guard **84 passed**; O2 guard **45 passed**; O1 guard **6 passed**; concurrency guard **15 passed**; username-collation guard **3 passed**. The job took about 33 minutes against its 45-minute timeout (O3.4: about 38.5) |
| SQLite after O3.5 (CI `test-sqlite`) | **3282 passed, 62 skipped, 0 failed** (O3.4: 3014 / 62 -- +268 passed, no new skips) |
| Redis and dependency audit after O3.5 | Redis job passed (23 Redis tests passed, guard requires exactly 23; in-memory limiter 60 and route 41 passed). Runtime `pip-audit` (blocking): no known vulnerabilities. Optional AI-stack audit (report-only, `continue-on-error`): the same 13 known advisories in torch 2.10.0, transformers 4.57.1 and accelerate 1.14.0 recorded above since M0 -- nothing new; the step exits 1 by design and the job succeeded; deferred to the AI-stack revisit |
| MySQL 8.0 locally after O3.5 | not run -- no `TEST_DATABASE_URL` on the development machine; the CI job above is the MySQL evidence |
| **DC14 — MySQL 8.0 verification of the whole DC campaign (2026-11-21)** | **Run, and now passing end to end.** This closes the project's largest standing risk: everything from DC1 onwards had only ever run on SQLite. Target: **MySQL 8.0.46** on the local server, disposable database `quick_junction_test`, migration head **`c3a9e5d17f64`**. The developer database `quick_junction` was never touched -- `scripts/verify_mysql.py` refuses any target whose name does not end in `_test` or whose name matches `DATABASE_URL`'s |
| DC14 — full suite on MySQL 8.0.46 | **5176 passed, 70 skipped, 1 xfailed, 0 failed** (1 h 06 m). The 70 skips are SQLite-only cases and known issue #32, each with a stated reason (`-rs`) |
| DC14 — MySQL verification steps | Schema matches the models after migrating **3 passed**; campaign migration tests **76 passed, 22 skipped, 1 xfailed**; payment-ledger concurrency **53 passed**; backup and restore drills **48 passed** — including real `mysqldump` → restore round trips (the O1 installation-identity drill and the payment-ledger drill, which find the binary in the MySQL install folder since it is not on `PATH`); the rest of that file patches the subprocess and checks command construction |
| DC14 — CI guards on MySQL | All six at their exact pinned counts: concurrency **15**, username collation **3**, O1 **6**, O2 **45**, O3.3 **84**, and the **new** campaign-migration guard **76 passed / 22 skipped / 1 xfailed** |
| DC14 — what the MySQL run found | **Nine genuine defects, two of them in product code.** The S1 owner-slot migration refused *every* MySQL database (known issue #44) and the `ai_usage_events` downgrade was impossible on MySQL (#45) -- so the campaign was undeployable on the production engine. Also found: a new CHECK that was case-insensitive on MySQL (#46), test-schema leakage between modules (#47), four `@mysql_only` tests that could never have passed (#48), a test that proved a CHECK instead of the Owner slot (#49), a case-only ingredient-name collision (#50), and a flaky two-admin race (#52). One finding stays **open** as a product question: ingredient-name uniqueness differs by engine (#51, **D-INV-02**) |
| DC14 — full suite on SQLite | **5151 passed, 95 skipped, 1 xfailed, 0 failed** (10 m 32 s), Python 3.10, `.venv_new` |
| DC14 — real-HTTP pass over a running server | **55 checks, all passed** (`scripts/http_smoke.py`, new), server log clean — no 5xx, no traceback. Covers what the test suite cannot, since it never opens a socket: headers as actually sent, a real sign-in with CSRF and cookies, 38 pages across four roles, static files from disk, guarded pages redirecting anonymous clients, and the receipt at both paper widths over HTTP |
| DC14 — browser rendering | **Not done then.** The Chrome extension was not connected in that environment; attempted and recorded rather than skipped. **Done in DC15** — see the rows below |
| **DC15 — the browser pass (2026-11-21)** | **Done.** Chrome, against a throwaway SQLite database seeded by `scripts/seed_demo.py`, at the browser's own viewport of **1265 x 575 CSS px**. A customer signed in, browsed the menu, added an item, checked out and placed order #1; staff worked the queue, the kitchen board, the floor plan and the order page; the receipt rendered at **both** paper widths; an admin opened sales, operations, inventory, payments, audit, menu, accounts, organization, assistant and the restaurant profile, the console viewed in **both** themes. **Zero console messages of any kind** across the whole pass |
| DC15 — what the browser found | **One real defect, invisible to every test: known issue #53.** Nine KPI tiles on `/admin/reports/operations` were rendering as **40 px slivers with their labels clipped** (`ORDERS PREPARED` as `OR PRI`), and the same latent fault sat in `/admin/payments`, the account detail page and the assistant page. `.qj-kpi` carries `container-type: inline-size` so a money value is sized against its tile; that containment also takes the tile out of intrinsic-width calculation, so in a bare flex row it collapses to its padding. The stylesheet already had the cure, scoped to two page regions only. **Fixed** with `.qj-kpi-row` and **guarded** by a template-nesting sweep |
| DC15 — narrow widths | **Not done, and not claimed.** No page has been laid out at 390 px or 768 px, and 1920 px could not be tested either: the screen here is 1280 x 800 CSS px. Three routes to a narrow viewport were tried and all three failed -- `resize_window` reports success and changes nothing; a 390 px same-origin iframe is blocked by **the application's own anti-framing header** (which is itself a small piece of browser evidence that the header works); `window.open` with a size is blocked without a user gesture. Procedure to close it: `docs/TECHNICAL_RISKS.md` section 6 |
| **DC15–DC17 — regression at campaign close** | **Full suite on SQLite: 5,175 passed, 95 skipped, 1 xfailed, 0 failed**, exit 0, on the final tree. 5,271 collected = DC14's 5,151 passed + the **24 tests these three milestones added** (2 responsive guards, 20 capacity-probe safety, 2 migration deprecation guards) + the unchanged 95 skips and 1 xfail. Every skip still carries a stated reason under `-rs`. **The MySQL suite was not re-run** after DC14; what *was* re-run on MySQL is the full 26-revision migration chain (DC17) and the capacity probe (DC16). `scripts/http_smoke.py` re-run against the restarted server: **52 checks, all passed** (three fewer than DC14's 55 -- the receipt checks need a seeded order, and this database was freshly seeded; the receipt was then rendered at both widths in the browser instead) |
| **DC16 — capacity measured on the production engine (2026-11-21)** | **Done.** `scripts/capacity_probe.py` refused any target but SQLite until now, so NFR-001's evidence came entirely from an engine the product does not run on. It now also accepts a MySQL database whose name ends in `_test` -- the rule `tests/conftest.py` and `scripts/verify_mysql.py` already enforce, plus a refusal of whatever `DATABASE_URL` points at -- and both runs exist at 1,000 customers / 10,000 orders / 365 days, medians of 5, same machine, same seed |
| DC16 — the result | **The two engines agree to within about 1 %.** Twelve-month sales report **193.80 ms on SQLite, 195.66 ms on MySQL 8.0.46**; staff queue page 50 **4.42 / 4.12 ms**; every other query single-digit or low-double-digit milliseconds. This **confirms DC12's correction of its own analysis** -- the report's remaining cost is the ~35,000 `Totals.add` calls in Python, not the database, since two different databases do not land within 2 ms of each other by accident. It also retires the assumption that SQLite figures stood in for MySQL ones: they did, and that is now measured. Full table in `docs/TECHNICAL_RISKS.md` section 2 |
| DC16 — what the MySQL run found | **Two defects in the probe itself.** It did not drop a shared `*_test` schema before `create_all()`, so a run would have measured its predecessor's schema (known issue #47's trap, in a new place). And **it printed the database password** in its first line of output -- invisible on SQLite, whose URL has no credentials, and not invisible on MySQL, in a script whose entire output exists to be pasted into a report. Both fixed; the first redaction attempt leaked the tail of a password containing `@`, which is in the tests |
| DC16 — the guard | `tests/test_capacity_probe_safety.py`, **20 tests**, new. The probe drops every table in its target: the gate was safe by being nearly closed, and widening it without a test would not have been. Five accepted shapes, six refused, the `DATABASE_URL` collision, drop-before-create, the engine named in the output, and no password in any printed URL. None of them opens a connection |
| DC16 — still not a capacity claim | **D-NFR-01 is undecided**, so there is no target to compare any of this against and **NFR-001 is not met or unmet**. Both runs are single-threaded, no HTTP, no rendering, no concurrency, on a development machine |
| **DC17 — known issue #13, the deprecated migration engine (2026-11-21)** | **Closed, and the issue as written was half wrong.** `migrations/env.py` would not have broken on Flask-SQLAlchemy 3.2 -- the template's own fallback catches the `AttributeError`. What was true: the **deprecated path ran on every migration** on the pinned 3.1.1. Fixed by preferring `db.engine`; re-verified clean under `-W error::DeprecationWarning` on **both engines**, including the full 26-revision chain from empty on MySQL 8.0.46. Two guards in `tests/test_migrations.py`, both mutation-checked |
| **UI-1 — product-wide interface redesign (2026-11-21)** | **Done.** A new design system, `app/static/css/qj-ui.css` (~1,950 lines), loaded **last** in all three shells so it is the authority for tokens and components while `app.css` and `site.css` keep their layout. Four palettes (operations light/dark, customer dark/light), a 16-variant button system with Bootstrap's names mapped onto it, and the four approved treatments each in a defined role: premium minimalism as the base, **glass** for floating chrome (topbar, nav, modals, dropdowns, toasts), **clay** for high-intent controls and empty states, **neumorphic** for segmented controls. All 71 templates accounted for in `docs/UI_REDESIGN_TEMPLATE_INVENTORY.md`: 67 transformed by the system alone, 4 by markup as well |
| UI-1 — the POS was rebuilt | `staff/order_new.html` went from a three-column table with a number box per row to a card grid grouped by category with a sticky order panel, a segmented order-type control and a touch-sized create key. **The server contract is unchanged** -- the same `qty_<id>` inputs, `source` radios, `table_id` select and `action=review|create` submits, asserted by a test against the template |
| UI-1 — the customer site gained a light theme | It was dark-only by the M6.1 decision, with no switcher and `theme.js` deliberately not loaded. It now **opens dark**, keeping the approved Obsidian + Champagne identity, and carries a full light token set plus the switcher. `tests/test_m6_design.py` was updated to the new contract -- a **stronger** assertion than the one it replaced, plus two new tests |
| UI-1 — what the browser found | **Six defects, every one of which rendered as valid HTML and passed every test.** Tiling select chevrons; **every customer hero losing its scrim** (`--qj-scrim` is an RGB triplet to `site.css`, and had been redefined as a complete `rgba()`); the customer light theme resolving to nothing (selectors anchored on `body`, but the attribute is on `<html>`); hero type following `--qj-ink` into the light theme; a toast stretched to full height; and **the entire floor-plan section being dead code** because it was written `.qj-table-card` when the markup says `.qj-tablecard`. All fixed; the last produced a reusable dead-selector sweep |
| UI-1 — regression | **Full suite on SQLite: 5,237 passed, 95 skipped, 1 xfailed, 0 failed**, exit 0. 5,344 collected against 5,271 before the redesign -- **+73**, which is 71 design-system guards plus 2 new customer-theme tests, and nothing else moved. (The run covered 5,333 of them; the remaining 11 were added after it started and pass -- that module runs 71/71.) `scripts/http_smoke.py` **55/55** |
| UI-1 — verification | 20+ pages in Chrome across four roles, **both themes in both shells**, **zero console messages**, no horizontal overflow. Two orders placed end to end through the redesigned UI -- **#1 via the POS** (Rs. 1,047.51, dine-in, T03, after validation correctly refused a dine-in with no table) and **#2 via customer checkout** (Rs. 394.37). `scripts/http_smoke.py` **55/55**. 57 new guard tests in `tests/test_design_system.py` |
| UI-1 — not verified | **No layout seen at 390, 768, 1024, 1440 or 1920 px.** The responsive CSS is written and asserted; the rendering is not verified. The window will not resize here (screen is 1280 px), a 390 px iframe is refused by **the application's own anti-framing header** (not bypassed), and sized popups are blocked. Procedure in `docs/UI_REDESIGN_PROGRESS.md` §5. No screen-reader or axe-style audit either |

---

## What exists today (verified against the code)

**Stack:** Flask 3.1 app factory, SQLAlchemy 2.0, Alembic via Flask-Migrate,
MySQL 8 (SQLite in tests), Jinja + vendored Bootstrap 5.3.3 (no CDN), Argon2id,
Flask-WTF CSRF, scikit-learn TF-IDF recommender, optional local Qwen3-0.6B +
LoRA **v4** explanations.

**Size (counted in the working tree, 2026-11-20 — the DC campaign is
uncommitted, so these exceed committed HEAD `af7105d`):** 24 blueprints ·
92 routes · 21 model modules / 26 tables · 31 service modules ·
71 templates · 63 audit event types · 26 migrations · 7 order statuses ·
4 order sources · 5 global roles (owner, admin, manager, staff, customer) ·
27 permissions (9 organization-scoped, 18 branch-scoped).

**Features present and covered by tests:** registration and login (three
sign-in portals), server-side session revocation, password change, staff
onboarding by admin invitation, admin account management with
reset codes and deactivation (M4), restaurant profile, English/Nepali menu content and staff sold-out control (M5), administrator creation via `flask create-admin` (CLI only), public menu with category filter and an in-page (client-side) dish
filter, session cart, checkout with server-side pricing and tax, order history
and customer cancellation, staff order workflow (atomic status transitions),
kitchen board, tables, reservations (fixed slots), payments and admin refunds,
staff/admin discounts, inventory (stock ledger, recipes, sale deduction), sales
reports, admin payments and audit views, preferences, deterministic
recommendations, role dashboards, security headers (CSP, anti-framing,
no-store), audit log, responsive mobile card layouts for cart/checkout/order
history alongside the unchanged desktop tables (M6.2).

**Local AI:** default adapter is
`models/qwen3-0.6b-quickjunction-lora-v4` (`config.py`), behind a deterministic
preference-safety guard. Weights (~1.3 GB) are git-ignored and must be copied
separately. Since M2 the LLM is **disabled by default in every environment**;
`LLM_ENABLED=true` opts in.

## What does NOT exist (do not assume it does)

*Reviewed 2026-11-20 (INT-005). Items this campaign delivered have been
removed from this list; each is recorded against its requirement in
`docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md`.*

**Operations and deployment.** Production deployment configuration (WSGI
service, reverse proxy, TLS, systemd, Docker) · a deployed Redis server for
the shared rate limiter (the code exists since S1-A/S1-B; no installation
has one) · scheduled (unattended) backups, backup-failure alerting,
off-machine backup copies, backup key escrow and a disaster-recovery
runbook (the backup and restore *scripts* exist since M7.2) ·
upgrade/rollback tooling · a version endpoint · load testing or any
measured capacity figure.

**Communication.** Email of any kind · SMS · customer notifications ·
admin notifications · a customer-facing self-service password reset (an
administrator resets a password; the one-time code flow exists since M4).

**Money.** An online payment gateway · split bills, visit or table tabs,
and customer-level balances (FIN-006 and D-FIN-02/D-FIN-05 are **not
approved**; the approved design is per-order, D-FIN-01) · ingredient costs
or any valuation of stock (D-INV-01 undecided) · cost estimates for AI
usage in money (AI-008; D-AI-03 undecided) · configurable currency
(D-CFG-01 undecided).

**Multi-branch and cloud.** HQ registration or activation · any cloud
service · branch synchronization · an organization portal · multi-branch
staff management · licence enforcement. O1 adds only a *local*
organization/branch/installation identity; `hq_id` columns exist but
nothing sets them, and ORG-004 shows that identity read-only. Shared
organization-level customer identity (ORG-006) and shared menu templates
(ORG-007) are **blocked on D-ORG-02/D-ORG-03** and deliberately unbuilt.

**Interface and configuration.** A Nepali-translated interface and a
per-account language preference (D-CUST-02 undecided; a session-level
switcher exists since M5) · a guided first-run onboarding experience in the
web UI (D-CFG-04 undecided; the setup scripts are the current path) ·
configurable menu display settings (D-CFG-02) and the wider set of
admin-editable operational settings (D-CFG-03) · item-level kitchen status ·
an audible or hardware kitchen alert (D-KIT-02 undecided; the visual alert
exists since DC4) · a till or thermal printer driver (the browser's print
dialog is the mechanism).

**AI.** A **verified live Google Gemini call.** The provider module,
Owner/Admin gating, the monthly allowance and pause, restaurant-scoped
instructions, local usage metering and the offline state all exist since
DC8 and are tested against a stubbed transport — but **no request has ever
been made to the real service**, because no API key exists in any
environment used so far. Nothing in this repository should be read as
evidence that the integration works against Google.

**Excluded by decision, not pending.** Loyalty schemes · delivery fleet
management · procurement · payroll · accounting integrations · a customer
chatbot · the HQ platform.

**No capacity claim is made.** Concurrent-user capacity and order throughput
are UNKNOWN until Phase 5 measures them.

## Open known issues (current)

Numbering follows `docs/PROJECT_PROGRESS.md` "Known issues".

| # | Issue |
| --- | --- |
| ~~3~~ | ~~Anonymous cart discarded on login~~ — **closed in DC2** (CUST-010): `app/utils/cart.py::merge_carts` keeps the larger quantity per item and re-bounds the result; called from `login_user`. Tests: `tests/test_customer_experience.py` |
| 4 | Checkout idempotency relies on cart clearing, no idempotency key |
| 5 | ~~Login rate limiter is in-process only~~ — addressed in code by S1-A (shared Redis limiter, commit `60195ae`) and S1-B (seven routes on it, commit `9ca483b`, CI run `43231240136` green including real `redis:7.4` and MySQL 8.0). Remaining: no Redis deployed anywhere; degraded mode during a Redis outage is per-worker (`docs/SECURITY.md` §22.6). Set `TRUSTED_PROXY_COUNT` behind a proxy |
| ~~8~~ | ~~No audit-log retention job~~ — **closed 2026-11-20.** `flask audit retention` (`app/services/audit_retention.py`): a **dry run by default**, a 90-day floor however it is asked for, security events kept longer than operational ones (derived from the event names, so a new security event is covered automatically), batched deletion to avoid a long lock, a ceiling that refuses an oversized run rather than grinding, and **the deletion itself audited** so the gap in the log explains itself. Deliberately **not** reachable from any route and **not** scheduled — it runs when an operator runs it, which a test asserts by grep. No archive step: a backup is the only way back, and the CLI says so. Tests: `tests/test_audit_retention.py` (43) |
| ~~12 / 39~~ | ~~Unpaginated staff queue, customer history, admin payments/audit (200-row cap)~~ — **closed in DC3 (POS-014) and DC5 (ADMIN-017)**: one paging contract in `app/utils/paging.py` now covers the staff queue, the customer's own history, `/admin/payments` and `/admin/audit`, each with filters that survive paging and a clamped page size. The unbounded `list_orders_for_staff` is gone from every page. Tests: `tests/test_pos_workflow.py`, `tests/test_admin_operations.py` |
| ~~12 / 39 (b)~~ | ~~Customer order history was still unpaginated~~ — **closed in DC12.** The paged helper `list_orders_for_user_page` was built for this page in POS-014/NFR-001, but `orders.history` was never switched to it and kept calling the unbounded `list_orders_for_user` — whose own docstring reserves that function for internally-capped reads. A long-standing customer's history rendered every order they had ever placed. Tests: `tests/test_orders.py` (4) |
| ~~—~~ | ~~`?page=` overflow returned HTTP 500 on every paged list~~ — **found and closed in DC12.** `coerce_page` promised in its docstring that it never raises, but returned any integer the query string held; `paged` multiplied it into an OFFSET, so `?page=99999999999999999999` overflowed the database driver (`OverflowError`) and 500'd `/admin/audit`, `/admin/payments`, the inventory detail page, the staff queue and the customer's history — from a URL anyone can type. Now clamped to `MAX_PAGE = 1_000_000`; a page that far out is empty regardless. The existing "never raises" parametrisation had not covered the case. Tests: `tests/test_admin_operations.py` (2) |
| ~~—~~ | ~~Twelve-month sales report at 778 ms~~ — **addressed in DC12.** `_rows()` replaced three correlated scalar subqueries (~30,000 executions per report) with one grouped aggregate over `payment_ledger_entries`; `totals_for` 247 ms → 91 ms at 10,000 orders. Equivalence proven row-by-row on a disposable 10,000-order database before the change shipped. Two corrections to the original finding: 778 ms included cold query-compilation (warm it was ~250 ms), and the subqueries were a cause but not the main one — the day/source/hour breakdown calls `Totals.add` ~35,000 times, and that is deliberately left in Python. See `docs/TECHNICAL_RISKS.md` §8 |
| ~~53~~ | ~~KPI tiles collapse to a 40 px sliver in a flex row~~ -- **found in the DC15 browser pass and closed the same day.** `.qj-kpi` carries `container-type: inline-size` so a money value is sized against its own tile; that containment also removes the tile from intrinsic-width calculation, so a tile in a bare flex row shrinks to its padding and clips its label. It hit nine tiles on `/admin/reports/operations` and sat latent in `/admin/payments`, `admin/account_detail.html` and `ai/assistant.html`. The stylesheet already carried the cure for `.qj-page-header` and `.qj-kitchen-head`; DC15 generalised it as `.qj-kpi-row`. **Every template rendered valid HTML and every test passed throughout** -- the defect existed only in layout, which is why the structural audit could not see it. Guarded by `tests/test_responsive_and_empty_states.py::test_every_kpi_tile_sits_in_a_container_that_gives_it_a_width`, which walks each template's div nesting rather than a text window, plus a second test keeping the tile minimum inside a 320 px screen |
| ~~13~~ | ~~`migrations/env.py` uses deprecated `get_engine()`~~ -- **closed in DC17 (2026-11-21), and the issue as written was half wrong.** It would **not** have broken on Flask-SQLAlchemy 3.2: the template's fallback catches the `AttributeError` the removal raises. What was true is that the **deprecated path ran on every migration** on the pinned 3.1.1, emitting `DeprecationWarning: 'get_engine' is deprecated` each time -- confirmed by running the chain under `-W error::DeprecationWarning`, not by reading the code. Fixed by trying `db.engine` first and keeping `get_engine()` as the fallback for Flask-SQLAlchemy<3 and Alchemical. Re-verified clean under `-W error` on **both engines**: upgrade, downgrade and re-upgrade on SQLite, and the full 26-revision chain from empty on MySQL 8.0.46. Guarded by two tests in `tests/test_migrations.py` (one behavioural, one on the ordering), both mutation-checked. **Flask-SQLAlchemy 3.2 itself is still not installed and not tested**; the pin is unchanged at 3.1.1 |
| 14–18 | Recommendation-engine limits (re-vectorised per request, cold start, coarse matching) |
| 20a, 21–24, 27 | Local-LLM limits: synchronous CPU generation of several seconds, one model copy per worker |
| 26a | Logout revokes every session of the account |
| 28 | No production deployment configuration — **prepared, not executed.** *2026-12-19:* the restaurant install path now exists as `TAVORA-Setup.exe` (Windows service, LAN HTTPS, scheduled backups; `docs/guides/`), built but not yet run on a clean PC; see `docs/PILOT_COMPLETION_TRACKER.md`. `docs/DEPLOYMENT_AND_PILOT.md` (2026-11-20) carries the service, proxy, TLS and probe requirements, the MySQL verification that must come first, a pilot checklist and a smoke test. Nothing in it has been run: no server provisioned, no TLS obtained, no Redis deployed, no restaurant installed |
| 29 | Test fixture keeps one app context per test (identity can leak between simulated users) |
| ~~32~~ | ~~Full downgrade to base fails on MySQL (pre-M10 revisions)~~ -- **closed 2026-12-19.** `abf997064564`, `8d5ba0171efe`, `d8f3bfd0e2a9` and the new `d5f1a8c3e297` dropped foreign-key-backed indexes before their tables (MySQL 1553); each now drops the table alone. `tests/test_migrations.py::test_downgrade_and_reupgrade_are_reversible` is no longer skipped on MySQL and passed on 8.0.46 |
| ~~35~~ | ~~Stock checked not reserved~~ — **closed in M7.4** (2026-11-02, commit `67bbb74`): completion now locks and refuses under shortage; see `docs/PROJECT_PROGRESS.md` "M7.4" |
| 36 | No ingredient costs (unrelated to #35; separate, still-open valuation gap) |
| ~~37~~ | ~~No order notes~~ — **closed in DC3** (POS-006): `orders.notes` and `order_items.notes` (migration `8e4f2a6b1d37`), bounded, escaped and audited, shown on the staff order page, the kitchen ticket (KITCHEN-005) and the receipt. Tests: `tests/test_pos_workflow.py`, `tests/test_kitchen_display.py` |
| — | *2026-12-19: proven live* -- `test_live_privilege_separation_drill` ran and passed on a disposable MySQL 8.0.46 (its cleanup had an unqualified `DROP TABLE`, fixed). Point (a) below still stands. Original entry: Database privilege separation is implemented but not yet proven live (was: "Runtime DB account also holds DDL privileges", 2026-10-03 audit). M7.3 (commit `9160305`): `scripts/db_setup.py setup` creates a DML-only runtime account (`qj_user`: `SELECT, INSERT, UPDATE, DELETE`) and a separate `qj_migrator` account for migrations, used through `MIGRATION_DATABASE_URL` (`migrations/env.py`). Still open: (a) an installation created before M7.3 keeps its DDL grants until an operator runs the opt-in `db_setup.py narrow-runtime` — it is never run automatically; (b) the live drill `tests/test_privilege_separation.py::test_live_privilege_separation_drill` has not been executed against a real server — it was skipped in CI run `42489009615` because it needs `QJ_MYSQL_ADMIN_PASSWORD`; the separation is proven by mocked tests only. `docs/PRODUCTION_READINESS.md` S10 stays IN PROGRESS. Customer dine-in and the reservation cap were closed in M2; public `/register/staff` was removed in M4 |
| ~~—~~ | ~~No "add items to an open order"~~ — **closed in DC3** (POS-005): staff add, remove and re-quantify lines on an order in PENDING, CONFIRMED or PREPARING, re-priced server-side from the order's own snapshotted tax rate. Refused once a payment or a discount exists; the last line cannot be removed; the kitchen ticket is flagged "Items changed". One open order per seated table is unchanged, and split bills remain out of scope (FIN-006, not approved). Tests: `tests/test_pos_workflow.py` |
| — | AI-stack dependency advisories (above): 13, unchanged; re-confirmed by the report-only audit step in CI run `44011403083` (2026-11-17). Runtime audit clean |
| — | ~~No partial/split payment ledger or outstanding-balance workflow~~ — **corrected 2026-11-20 (INT-005, DOC-04).** Per-order **partial payments have existed since M7.5.2/M7.5.3**: `record_ledger_payment` accumulates entries in `payment_ledger_entries` and `orders.amount_settled` projects them, so an order can be part-paid and its balance read from every interface. The legacy `payments` table, whose unique `order_id` is what the original claim described, is legacy-only and no longer written. Outstanding-balance reporting arrived with **FIN-005** (completed orders that still owe money, and the total owed) and the badge wording with **FIN-008**; corrections and adjustments with **FIN-004**. What remains undecided is **scope, not capability**: visit or table tabs and split bills (FIN-006, D-FIN-02 — **not approved**) and customer-level balances (D-FIN-05). The approved design is per-order (D-FIN-01). Tests: `tests/test_payment_ledger.py`, `tests/test_order_balances.py`, `tests/test_ledger_corrections.py`, `tests/test_cross_role_consistency.py` |
| — | *2026-12-19: largely addressed* -- `scripts/scheduled_backup.py` + the installer's daily task, off-machine copy with checksum check, dashboard and HQ alerts, recovery runbook `docs/guides/BACKUP_AND_RECOVERY.md`; still no drill on a real installation. Original entry: Backups are not yet operational, although the tooling exists (was: "No automated backup/restore tooling exists", 2026-11-01 audit). M7.2 (commit `75ab4b8`) delivered `scripts/backup_database.py` (`mysqldump --single-transaction`, atomic write, SHA-256 checksum, Fernet encryption by default, count-based retention) and `scripts/restore_database.py` (checksum verification, refuses a non-empty target, post-restore row-count check). `tests/test_backup_restore.py::test_live_backup_and_restore_drill` and the M7.5.5.1 real-schema drill both ran, not skipped, on MySQL 8.0 in CI run `42489009615`. Still open: nothing runs a backup unattended (the `schtasks`/cron commands are documented in `docs/DATABASE_SETUP_GUIDE.md` §19 but not registered anywhere); no success/failure alerting; no off-machine copy; no key escrow; no disaster-recovery runbook; no drill against a real installation, because none exists yet. `docs/PRODUCTION_READINESS.md` P1–P6. The same 2026-11-01 audit re-confirmed the in-process-only rate limiter (#5), which is still open; its inventory check-then-deduct race (#35) was closed by M7.4 (commit `67bbb74`) — see above |

---

## Next planned milestone

**None in RMS v1. The scope is frozen** (`docs/RMS_FINAL_COMPLETION_REPORT.md`
§8, `docs/HQ_HANDOFF.md`). What remains is the owner's: commit approval, the
33 open decisions, and the hardware and credentials for the class-D and
class-E requirements. HQ is the next project and must not be built in this
codebase.

**The O3 paragraph below is the state of the authorization sequence, not a
plan for more work.** It is kept because O3 is genuinely unfinished —
enforcement (AUTH-008) is deliberately not enabled — and whoever resumes it
needs to know where it stopped.

**O3.6 — partly done, and awaiting review rather than "not started".** Its
shadow-mode part (AUTH-011) shipped in commit `e472ef0` and AUTH-006 in
`af7105d`; the remaining O3.6 requirements have not been started, and
**enforcement comes only after the disagreement log has been reviewed**.
It waits for review and explicit approval. Its open decisions (the
global role of an Owner or Manager, whether role grants add to or replace
the compatibility grants, enforcing R1--R3 and R5, HTTP handling of
`WorkforceContextError`, shadow evaluation, and whether frozen dataclasses
remain enough once the policy decides access) are listed in
`docs/PROJECT_PROGRESS.md` "O3.5". O3 replaces the global-role checks with
organization and branch permissions in steps. O3.1 (the regression
baseline), O3.2 (the permission foundation), O3.3 (the membership roles,
stored and backfilled without enforcement), O3.4 (the membership-aware
authorization context, resolved without being used for any decision) and
O3.5 (the workforce permission policy, defined and pinned but inert) are
done and CI-verified; O3 as a whole is not. O3.1 is the
baseline later steps must
keep green, changing a pinned test only on purpose. The pending STAFF and
ADMIN eligibility policy is settled (see above).

The M7 and S1 paragraphs below are the earlier plan, kept as written. Their
code has shipped, and their remaining gaps are operational.

**M7 — Production Reliability Foundation.** Addressed the highest-severity
gaps found in the 2026-11-01 project health audit, in this order: (1)
automated database backup and a tested restore procedure — **tooling
delivered, M7.2** (backup/restore scripts and a CI-run restore drill;
unattended scheduling, alerting and off-machine copies are still open);
(2) separate the database runtime account (DML only) from a migration-only
account (DDL) — **implemented, M7.3** (the live privilege drill has not
been run and pre-M7.3 installations need the opt-in `narrow-runtime`);
(3) close the inventory stock-reservation race between the shortage check
and `deduct_for_order()` — **done, M7.4** (2026-11-02, commit `67bbb74`;
closes known issue #35 above). The code for (1)–(3) has shipped; the
remaining gaps for (1) and (2) are operational and are listed in the
known-issues table above. This paragraph described all of M7 as "not
started" until the 2026-11-10 documentation reconciliation.

**(4) replace the in-process rate limiter (S1) with a shared-store
implementation** — done in code and CI-verified. S1-A (commit `60195ae`,
CI green including `redis:7.4`) built the Redis-backed limiter; S1-B (commit
`9ca483b`, CI run `43231240136` green on SQLite, MySQL 8.0, `redis:7.4` and
the dependency audit) integrates it into login, registration, account setup,
password change, checkout, reservations and AI explanation
(`docs/SECURITY.md` §22.9). What remains is operational: no Redis server is
deployed anywhere yet. See "S1 — shared rate limiting" in the
unreleased-changes table.

---

## UI completion mission — 2026-11-22

**The UI redesign is frozen.** Evidence:
`docs/UI_REDESIGN_FINAL_REPORT.md` Appendix A. What remains for the
project as a whole, prioritised and traced to its source document:
**`docs/RMS_FINAL_REMAINING_WORK.md`**.

> **The open-decision count was wrong, and is now corrected to 27.**
> `docs/DECISIONS_PENDING.md` contains **27** decision sections — 1 + 6 +
> **20** — but its introductory table said Group 3 held 14, and the
> resulting 21 had been copied here and into
> `docs/RMS_FINAL_COMPLETION_REPORT.md`. The root cause was structural:
> the register had **no `# Group 2` heading**, so its six "confirm what is
> built" decisions sat under "Group 1 — Blocks the pilot".
>
> Fixed on 2026-11-22 by adding the heading and correcting the
> arithmetic. **No decision was answered, added, removed or moved between
> groups**, and Group 1 still holds exactly one pilot blocker —
> D-POS-02's statutory receipt fields. `tests/test_decision_register.py`
> now counts the register mechanically and fails if any document quotes a
> figure that disagrees with it.

**Nothing was committed, pushed or deployed. No dependency was added. No
production data was touched.** HEAD is still `af7105d` on `main`, 0
staged, 212 changed paths in the working tree (127 modified, 85
untracked).

### What this changes in the status above

| Claim | Now |
| --- | --- |
| Responsive rendering unverified at 390/768/1024/1440/1920 | **Verified.** 49 pages × 5 widths × 2 themes = 490 combinations, **0 layout defects**, plus screenshots at every width |
| No accessibility audit | **Automated audit clean**: 49 pages × 2 themes = 98 audits, 0 findings. A screen-reader pass is still not done and is not claimed |
| MySQL re-run after the UI changes | **Done, all steps passed.** MySQL **8.0.46**, disposable `quick_junction_test`, migration head `c3a9e5d17f64`: **5,284 passed · 70 skipped · 1 xfailed · 0 failed**, plus the five CI guards at their exact counts with none skipped. `docs/MYSQL_VERIFICATION.md` |
| Full suite green | **It was not.** A regression introduced by the redesign — and introduced *after* its last green run — failed **121 tests**. Fixed; the suite is **5,259 passed · 95 skipped · 1 xfailed · 0 failed** (5,355 collected), exit 0, re-run after the last edit |

### New known issue, found and closed the same day

| # | Issue |
| --- | --- |
| ~~54~~ | ~~Every route rendering one of 14 templates returned HTTP 500 whenever CSRF was disabled~~ — **found and closed 2026-11-22.** The redesign replaced `{{ form.csrf_token }}` with `{{ form.csrf_token(id=False) }}` in 14 templates, to stop a duplicate `id="csrf_token"`. Correct intent; but under `WTF_CSRF_ENABLED = False` — which is how the **entire test suite** runs — `FlaskForm` never creates the field, so the name is Jinja's `Undefined`. *Printing* Undefined yields an empty string; ***calling*** it raises `UndefinedError`. 121 tests failed across 22 modules, and the previous mission's "full suite green" was recorded before that edit, so it was true when written and stale by the time it was read. Every call is now guarded (`{{ f.csrf_token(id=False) if f.csrf_token }}`), and the same pass extended `id=False` to the repeated forms that were *still* emitting duplicate ids — 17 on the customer menu alone, which `label[for]` and `aria-labelledby` resolve to the first match, making it an accessibility defect rather than only an HTML-validity one. Guarded by `tests/test_markup_integrity.py`: one source sweep for an unguarded call, so a template added later is covered without anyone remembering, and one that renders 8 real pages and counts ids in the output, which is the only way to catch a duplicate produced by a loop |

### Known issue added, since closed (#55)

| # | Issue |
| --- | --- |
| ~~55~~ | **CLOSED 2026-11-23 (UI state only; `review=True` on the `CheckoutError` re-render, regression tests in `tests/test_m3_staff_orders.py`; see `docs/RMS_FINAL_REMAINING_WORK.md` §3.7). Original entry kept below.** **POS loses its "Create order" button after a recoverable error.** When `place_staff_order` raises `CheckoutError` — most commonly a dine-in order with no table — `app/routes/staff_orders.py` re-renders with `review=False`, so `view` is falsy and the template's `{% if view %}` hides the submit. The quantities survive; the button does not, and the cashier must press "Review totals" again. **Pre-dates the redesign** — the gating is byte-identical at `HEAD` — and the fix is one word (`review=True` on that branch), but it is a behaviour change on the money path, so it is the owner's and the POS owner's call, not a UI mission's. `docs/RMS_FINAL_REMAINING_WORK.md` §3.7 |

### Twelve UI defects found and fixed

Listed in full, with cause and fix, in `docs/UI_REDESIGN_FINAL_REPORT.md`
§A1. Summarised: two overflow defects (nav account chip, sidebar log-out),
six contrast failures (menu-card chips and the dashboard "View order"
button both **invisible** in the customer light theme; sidebar group
labels; the operations light muted ink; `.text-bg-*` badges in the dark
palettes; the kitchen "late" chip), two touch-target fixes, duplicate
element ids, and the receipt's missing focus ring and mis-announced
layout tables.

**No test was weakened.** One guard test failed on a *comment* quoting a
forbidden token; the comment was reworded and the test left as it was.


> **2026-11-23.** Two procedures were added, neither performed: `docs/PRIVILEGE_DRILL_PROCEDURE.md` (S10 stays IN PROGRESS) and `docs/HARDWARE_VERIFICATION_PROCEDURE.md` (all hardware items pending). Full SQLite suite re-run: 5,341 passed · 95 skipped · 1 xfailed · 0 failed. MySQL not re-run. Details: `docs/RMS_FINAL_REMAINING_WORK.md`.
