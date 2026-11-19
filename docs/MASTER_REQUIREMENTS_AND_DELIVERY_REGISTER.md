# Quick Junction — Master Requirements & Delivery Register (MRDR)

> **Document version: v1.0.4 (2026-11-17)** — **MRDR v1.0** (approved by
> the product owner) with a controlled correction (v1.0.1), the recording of
> the nine G1 decisions the product owner approved on 2026-11-17 (v1.0.2), the
> synchronization of the affected DC1 requirement statuses with those
> decisions (v1.0.3), and AUTH-011's description aligned with D-AUTH-05
> (v1.0.4). No revision changes a requirement ID, dependency, milestone
> assignment, gate composition, acceptance criterion or scope; only v1.0.3
> changes statuses (see *Document history* below). It changes no code and
> supersedes no other document (see §A).

**Document history**

| Version | Change | Approval |
| --- | --- | --- |
| v1.0 | The register after review, the final correction pass (CR-01 – CR-07) and the DC1/DC2 decision-gate fix. SHA-256 of the approved file: `ff29161336e92bbb3d438911bdb0dfb474533bf2a28dc1d4eaee0c44f020ee8c` | Approved by the product owner |
| v1.0.1 | Controlled correction of the AUTH-018 / D-ORG-01 dependency record: D-ORG-01's *Affects* column no longer lists AUTH-018, and the AUTH-018 entry states that D-ORG-01 governs ORG-005 (DC9) and does not gate AUTH-018 or DC1. No requirement ID, status, dependency, milestone assignment, gate or acceptance criterion changed. SHA-256: `eed537040bf8f38a6b448146c7490f6c8dd74b84aa2823ac7bad7749e9b75cd3` | Not separately approved |
| v1.0.2 | Records the nine G1 decisions (D-AUTH-01 – D-AUTH-07, D-AUTH-09, D-AUTH-11) as approved by the product owner on 2026-11-17 in §G.1 and the §G classification table, and marks gate G1 resolved in §F. D-AUTH-03 is recorded as an approved enforcement direction; its precise technical design remains subject to DC1 planning. D-AUTH-08 stays an open, non-blocking technical decision. No requirement ID, status, dependency, milestone assignment, gate composition or acceptance criterion changed. SHA-256: `9aa833c0691a10079f948ecf2eef5407af6afff291f06a8a61466940b275edb2` | Decisions approved by the product owner 2026-11-17; this recording not separately approved |
| v1.0.3 | Synchronizes DC1 requirement statuses with the approved G1 decisions, as instructed by the product owner: AUTH-006, AUTH-007, AUTH-010, AUTH-011 and AUTH-015 `NOT DECIDED` → `APPROVED, NOT STARTED`. AUTH-008, AUTH-009, AUTH-012, AUTH-014, AUTH-016 and ADMIN-006 stay `BLOCKED`, with blocker wording reconciled to their genuine implementation prerequisites (resolved decisions named as resolved; D-AUTH-03's technical design still to be approved with the DC1 implementation plan). AUTH-019 stays `NOT DECIDED` (D-AUTH-08 open, non-blocking). Status counts updated. No requirement ID, dependency, milestone assignment, gate composition, acceptance criterion or scope changed; nothing is implemented. SHA-256: `f197231c344a3b5ec200f5150c2bceeaaf8c95101ac2c19747cb5b51c85a3dfa` | Status changes instructed by the product owner; this revision not separately approved |
| v1.0.4 | Documentation consistency correction, as instructed by the product owner: AUTH-011's *Behaviour* no longer describes shadow evaluation as optional; it states, per approved D-AUTH-05, that shadow evaluation must run before enforcement, existing authorization remains authoritative, shadow decisions never grant or deny a request, and disagreements are recorded and reviewed before enforcement. No requirement ID, status, dependency, milestone assignment, gate composition, acceptance criterion or scope changed. (A file cannot record its own hash; the Mega Prompt pins v1.0.4's SHA-256.) | Correction instructed by the product owner; this revision not separately approved |

Contents: [A. Purpose and authority](#a-purpose-and-authority) ·
[B. Checkpoint and evidence basis](#b-checkpoint-and-evidence-basis) ·
[C. Scope boundary](#c-scope-boundary) ·
[D. Master feature register](#d-master-feature-register) ·
[E. Existing implementation inventory](#e-existing-implementation-inventory) ·
[F. Remaining development milestones](#f-remaining-development-milestones) ·
[G. Decision register](#g-decision-register) ·
[H. Documentation conflict register](#h-documentation-conflict-register) ·
[I. Deferred work register](#i-deferred-work-register) ·
[J. Development completion definition](#j-development-completion-definition) ·
[K. Progress reporting rules](#k-progress-reporting-rules) ·
[Appendix: status counts](#appendix-status-counts)

---

## A. Purpose and authority

This register is the **single source of truth for the remaining
restaurant-product development campaign**: what the approved Quick Junction
Feature Inventory v1.0 requires, what already exists (with evidence), what is
still to be built, in what order, and which decisions must be made first. A
future implementation agent should be able to take any entry here and build
it without guessing — or, where that is impossible, find the named decision
or blocker that stops it.

It does **not** replace:

| Document | Remains authoritative for |
| --- | --- |
| `docs/STATUS.md` | The current implementation status of the code |
| `docs/PROJECT_PROGRESS.md` | Milestone history (what was done, when, with what evidence) |
| `docs/PRODUCTION_READINESS.md` | The later go-live checklist (deployment, operations, capacity, pilot) |

Where this register and one of those documents disagree, the conflict is
recorded in §H rather than silently resolved. This register was written from
the repository as inspected on 2026-11-17 (§B); it must be updated as
milestones close (§K).

**Rules applied throughout**

- A database table, a model, a policy definition or a test file is not a
  completed user workflow.
- No product decision is invented. Unresolved rules are `NOT DECIDED` and
  listed in §G.

**Evidence levels.** These are different things and are named separately
wherever evidence is cited:

| Level | Meaning | What it does **not** establish |
| --- | --- | --- |
| **E1** | The implementation exists (named source paths, routes, models) | That it works |
| **E2** | A relevant test exists (named test function) | That the test covers the acceptance criteria — a test name is not proof |
| **E3** | The test body was inspected for this register and shown to exercise the stated acceptance criteria | That it passes |
| **E4** | The test executed and passed in CI on a specific commit (not skipped) | Real-world behaviour |
| **E5** | An end-to-end workflow across roles was exercised (here: Flask test client through real HTTP routes) | Browser, device or network behaviour |
| **E6** | Verified on a real installation | — (no installation exists; nothing in this register is E6) |

**What `VERIFIED COMPLETE` means in this register:** E1 + E2 + E4, where the
named tests directly state the acceptance behaviour, and **E3 where marked**.
E4 for every entry is CI run `44052109851` on commit
`a5172608a21e0f168348c3fcdc1e042ef5c8eb15` (HEAD; all four jobs green). Every
test cited as `VERIFIED COMPLETE` evidence executed in at least one job of that
run: the per-job skip lists (from the run's `-rs` summary) were checked against
the citations (§B.4). E3 was performed only for the entries that say so; the
other `VERIFIED COMPLETE` entries rest on precisely named tests (E2) that
passed (E4), and a future milestone that depends on one of them should read
its test body first. A green CI run is not E6.

---

## B. Checkpoint and evidence basis

### B.1 Repository state at inspection

| Item | Value |
| --- | --- |
| Inspection date | 2026-11-17 |
| Branch | `main` |
| Local HEAD | `a5172608a21e0f168348c3fcdc1e042ef5c8eb15` (`docs: close O3.5 workforce permission policy`) |
| `origin/main` | `a5172608a21e0f168348c3fcdc1e042ef5c8eb15` (fetched during inspection) |
| Matches expected checkpoint | **Yes** |
| Tracked changes before this register | None (working tree clean) |
| Untracked | `.agents/product-marketing.md` — unrelated user work, not read for requirements, not modified |
| Migration head | `9a3e6c1d7b54` (single head, 19 revisions — read from `migrations/versions` with Alembic's `ScriptDirectory`) |

### B.2 CI evidence

| Commit | What | CI run | Result |
| --- | --- | --- | --- |
| `a517260` | O3.5 documentation closure (HEAD) | [`44052109851`](https://github.com/ayushrijal83-ops/QuickJunction/actions/runs/44052109851) | **success**, 4/4 jobs. MySQL 8.0: 3314 passed, 30 skipped; SQLite: 3282 passed, 62 skipped (read from the run log) |
| `fa4249c` | O3.5 implementation | [`44011403083`](https://github.com/ayushrijal83-ops/QuickJunction/actions/runs/44011403083) | success, 4/4 jobs; same totals; MySQL guards 84/45/6/15/3; Redis 23/60/41; runtime audit clean |
| `13c0589` | O3.4 | `43855550400` | success |
| `025ed55` | O3.3 | `43602384705` | success |
| `f477f1a` | O3.2 | `43450199986` | success |
| `7252adb` | O3.1 | `43434000168` | success |
| `080fd5b` | O2 | `43356441796` | success |
| `44e63c2` | O1 | `43347276196` | success |
| `9ca483b` | S1-B (shared rate limiter on routes) | `43231240136` | success |

Earlier milestone CI evidence (M1–M7.5) is recorded in
`docs/PROJECT_PROGRESS.md`; the tests those milestones added are all still in
the suite that passed in `44052109851`.

### B.3 What was inspected

- **Documents:** `README.md`, `HANDOFF.md`, `CHANGELOG.md`, `docs/STATUS.md`,
  `docs/PROJECT_PROGRESS.md` (O3.x sections and known-issue tables),
  `docs/PRODUCTION_READINESS.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE.md`,
  `docs/SECURITY.md` (AI and account sections), `docs/AI.md`,
  `docs/DATABASE_SETUP_GUIDE.md` (migration references),
  `docs/PHASE3_PRODUCT_IMPROVEMENTS.md`, `docs/TECHNICAL_HANDOFF.md` and
  `docs/MYSQL_SETUP_HANDOFF.md` (migration-head references only).
- **Code:** every file name in `app/routes/`, `app/services/`, `app/models/`,
  `app/utils/`, `app/templates/`, `migrations/versions/`, `scripts/`,
  `.github/workflows/`; the served URL map (71 rules, read from the app's
  `url_map`); targeted reading of `app/models/order.py`,
  `app/models/payment_ledger.py`, `app/models/payment.py`,
  `app/models/enums.py`, `app/models/restaurant_profile.py`,
  `app/models/pricing_settings.py`, `app/services/orders.py`,
  `app/services/payment_ledger.py`, `app/services/sales.py`,
  `app/services/reservations.py`, `app/services/accounts.py`,
  `app/services/auth_context.py`, `app/utils/permissions.py`,
  `app/utils/role_matrix.py`, `app/utils/locale.py`,
  `app/utils/formatting.py`, `app/routes/admin_views.py`,
  `app/routes/forms.py`, `app/cli.py`, `config.py` (LLM settings),
  `app/templates/kitchen/board.html`, `app/templates/menu/index.html`,
  `app/templates/orders/detail.html`, `app/templates/staff/order_detail.html`,
  `app/templates/partials/_payment_badge.html`.
- **Tests:** file names and test-function names of all 67 `tests/test_*.py`
  files; targeted reading of `tests/test_llm.py::test_13…` and the O3.1
  `test_gap_*` findings.

### B.4 Limitations

- **No tests were run** for this register (by instruction). Evidence levels
  are defined in §A; test bodies were inspected (E3) only where an entry says
  so.
- **Skipped in CI** (from the `-rs` summary of run `44052109851`):
  - *SQLite job, 62:* `test_ratelimit_redis.py` 23 (run in the Redis job),
    `test_mysql_concurrency.py` 15, `test_membership_roles_migration.py` 4,
    `test_mysql_username_collation.py` 3 (all MySQL-only, run in the MySQL
    job), `test_dataset_v3.py` 2, `test_dataset_v4.py` 2, `test_dataset_v2.py` 1
    (need the git-ignored `models/` adapters), `test_payment_ledger_audit.py` 2,
    `test_payment_ledger_migration.py` 2, and one each in
    `test_backup_restore.py`, `test_installation_backup_restore.py`,
    `test_installation_migration.py`, `test_organization.py`,
    `test_organization_migration.py`, `test_payment_ledger_backup_restore_drill.py`,
    `test_payment_ledger_reconciliation.py`, `test_privilege_separation.py`.
  - *MySQL job, 30:* `test_ratelimit_redis.py` 23 (Redis job), the 5
    `test_dataset_v2/v3/v4` adapter tests ("not present in this checkout
    (models/ is git-ignored)"), `test_migrations.py` 1 (known issue #32),
    `test_privilege_separation.py` 1 (needs `QJ_MYSQL_ADMIN_PASSWORD`).
  - `tests/test_llm.py` is **not** skipped in either job; it runs without the
    model weights. Inference with the real Qwen weights is exercised only by
    the adapter tests above, which **never run in CI**.
- **No real installation exists** (`docs/PRODUCTION_READINESS.md` §6), so
  nothing here is production-verified.
- `.agents/product-marketing.md` was deliberately not used as a source.

---

## C. Scope boundary

### C.1 Included — this development campaign

The restaurant application, local-first: each branch installation runs
independently; core operations work without internet; local MySQL is the
operational database; devices connect over the local network; AI is optional
and may need internet; no LLM is required on every restaurant server. In-scope
areas (§D sections): workforce authorization (O3.6) · customer application ·
staff and POS · kitchen · restaurant administration · financial completion ·
inventory completion · hybrid AI · applicable local organization/branch
functionality · configuration and usability · product integration and
closure · the non-functional capacity requirement NFR-001 (recorded here,
validated in the later performance phase, §I.3).

### C.2 Deferred — future product scope (not cancelled, not in this campaign)

Separate Quick Junction HQ platform (backend, frontend, database,
authentication) · HQ organization registration and approval · HQ-mediated
branch approval · central licensing and subscription platform · subscription
payment verification and renewals · HQ-controlled license expiry/enforcement ·
organization-wide multi-branch owner portal · branch-to-HQ synchronization ·
HQ release and update distribution · centralized support/maintenance platform
· subscription-linked AI allowances and AI usage purchases.

(Existing `hq_id` columns from O1 stay unused; nothing in this campaign sets
them.)

### C.3 Excluded unless separately approved

Loyalty points · delivery fleet management · supplier procurement · payroll ·
accounting integrations · customer-facing AI chatbot. (See D-SCOPE-01 for the
unused `delivery` order source already in the schema.)

### C.4 Later phases (not development-campaign work)

Comprehensive QA and bug fixing, security hardening, performance/capacity,
deployment and operations, backup/DR operationalization, release management
and the real-world pilot — all in §I. They are not counted as restaurant
features and do not block declaring this campaign complete (§J).

---

## D. Master feature register

### D.0 How to read an entry

Each entry gives: **Status** (exactly one of `VERIFIED COMPLETE`,
`IMPLEMENTED, NOT VERIFIED`, `PARTIALLY IMPLEMENTED`,
`APPROVED, NOT STARTED`, `NOT DECIDED`, `BLOCKED`) · **Behaviour** (what the
user sees) · **Implementation** (paths) · **Verification** (tests; CI per §A) ·
**Acceptance** · **Depends on** · **Milestone** (§F) · **Open / constraints**.

For `VERIFIED COMPLETE` entries the acceptance line states what is already
met; a future milestone must keep those tests green and change them only on
purpose. Each such entry also carries an **Evidence** line using the levels in
§A.

**Milestone ownership.** Every entry has exactly one primary implementation
milestone (`DC1`–`DC11`), or `done`, or an explicit reason it has none (only
NFR-001, whose validation belongs to the later performance phase). A decision
may be resolved at an earlier gate than the milestone that implements the
entry; that does not move the entry. No entry is an implementation task in two
milestones.

---

### D.1 AUTH — Workforce authorization (O3.6 and its foundations)

The O3.1–O3.5 foundations are complete and verified. **None of them is used
for runtime authorization today:** every route still gates on
`users.role` through `require_role` / `login_required` / `customer_required`
(`app/utils/authorization.py`), as the O3.1 baseline pins.

#### AUTH-001 — Global-role authentication, sessions and portals
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** Customers, staff and admins sign in at `/login` and
  `/login/staff|admin`; each role reaches only its own portal; logout revokes
  every session of the account; deactivation and revoked staff approval end
  the session on the next request; CSRF on every state change.
- **Implementation:** `app/routes/auth.py`, `app/services/auth.py`,
  `app/utils/authorization.py` (`get_current_user`, `require_role`),
  `app/utils/security.py` (Argon2id), `users.session_version`
  (migration `2d9f3b20045f`).
- **Verification:** `tests/test_auth.py` (29 tests, e.g.
  `test_19_session_cookie_security_flags_are_correct`),
  `tests/test_session_revocation.py` (18), `tests/test_staff_approval.py`
  (`test_10b_each_role_signs_in_to_its_own_portal`, …),
  `tests/test_authz_baseline_routes.py` (O3.1: every served URL rule and
  method × 8 account classes; the URL map has 71 rules / 90 rule-method pairs
  at HEAD).
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Depends on:** — . **Milestone:** done.
- **Open / constraints:** must keep working unchanged while AUTH-008
  migrates gates to permissions.

#### AUTH-002 — Permission catalog and evaluation helpers (O3.2)
- **Status:** `VERIFIED COMPLETE` (foundation only — not used by routes)
- **Behaviour:** none user-visible. 26 permission identifiers
  (8 organization-scoped, 18 branch-scoped), immutable `AuthContext`,
  `permissions_for()`, `has_permission()`, `require_permission()`,
  `@permission_required`, and `COMPATIBILITY_GRANTS` (STAFF 10, ADMIN 24,
  CUSTOMER 0) mirroring today's role checks.
- **Implementation:** `app/utils/permissions.py` (commit `f477f1a`).
- **Verification:** `tests/test_permissions.py` (548 cases incl. the
  54-route compatibility mapping); CI `43450199986`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met for the foundation. **Milestone:** done.
- **Open / constraints:** `permissions_for()` adds membership-role grants to
  compatibility grants (a union). See D-AUTH-02 before activating role grants.

#### AUTH-003 — Membership role storage and backfill (O3.3)
- **Status:** `VERIFIED COMPLETE` (storage only — grants nothing)
- **Behaviour:** none user-visible. `organization_memberships.organization_role`
  (`owner`/`admin`) and `branch_assignments.branch_role` (`manager`/`staff`),
  exact-value CHECKs on SQLite and MySQL; backfilled ADMIN→`admin` with NULL
  branch role, STAFF→`staff`.
- **Implementation:** `app/models/organization.py`, migration
  `9a3e6c1d7b54`, `app/services/organization.py`
  (`organization_role_for`, `branch_role_for`). Commits `add6005`, `025ed55`.
- **Verification:** `tests/test_membership_roles.py`,
  `tests/test_membership_roles_migration.py` (84 incl. MySQL guard);
  CI `43602384705`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.
- **Open / constraints:** `owner` and `manager` are allowed by the CHECK but
  nothing writes them.

#### AUTH-004 — Membership-aware authorization context resolver (O3.4)
- **Status:** `VERIFIED COMPLETE` (resolver only — not called by any route)
- **Behaviour:** none user-visible. `resolve_auth_context(user)` /
  `current_resolved_auth_context()` build the context from the installation
  identity and the account's membership and assignment; customers and
  ineligible accounts keep the global-only context; any untrusted workforce
  state fails closed with `WorkforceContextError` (codes incl.
  `unexpected_owner`, `role_mismatch`).
- **Implementation:** `app/services/auth_context.py` (commits `616af27`,
  `13c0589`).
- **Verification:** `tests/test_auth_context.py` (63); CI `43855550400`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met for resolution. **Milestone:** done.
- **Open / constraints:** still rejects a stored `owner` and `manager`;
  `_EXPECTED_ORGANIZATION_ROLE` / `_EXPECTED_BRANCH_ROLE` fix ADMIN→`admin`,
  STAFF→`staff` (D-AUTH-01). `WorkforceContextError` has no HTTP mapping
  (D-AUTH-04).

#### AUTH-005 — Workforce permission policy (O3.5)
- **Status:** `VERIFIED COMPLETE` (definition only — inert)
- **Behaviour:** none user-visible. Owner 26/0, Organization Admin 25/1
  (denied `organization.owner.manage`), Branch Manager 14/12, Branch Staff
  10/16; branch roles hold only branch-scoped permissions; discount caps
  ADMIN_MAXIMUM (Owner, Admin) / STAFF_CAP (Manager, Staff). Restrictions as
  `NOT_ENFORCED` metadata: R1 Admin cannot act against the Owner; R2 Admin may
  act on another Admin only while no Owner exists; R3 once an Owner exists only
  the Owner manages Admin targets; R1–R3 each cover `accounts.manage`,
  `organization.admins.manage`, `organization.members.manage`,
  `branch.members.manage`; R4 Owner designation/transfer CLI-only; R5 Manager
  discount cap = staff cap.
- **Implementation:** `app/utils/role_matrix.py` (commit `fa4249c`); nothing
  in `app/` imports it.
- **Verification:** `tests/test_role_matrix.py` (268, incl. 108 exact-value
  context cases and a fresh-interpreter inertness probe); CI `44011403083`.
- **Evidence:** E1 · E2 · E3 (the `tests/test_role_matrix.py` bodies were reviewed line by line in the O3.5 review rounds) · E4 (CI `44052109851` @ `a517260`; also `44011403083` @ `fa4249c`).
- **Acceptance:** met for the definition. **Milestone:** done.
- **Open / constraints:** immutability is ordinary frozen-dataclass
  immutability, not a security boundary (D-AUTH-08).

#### AUTH-006 — Global-role representation of Owner and Branch Manager
- **Status:** `IMPLEMENTED, NOT COMMITTED` — resolver recognition complete; awaiting product-owner review. SQLite only; **MySQL not verified.**
- **Behaviour:** an Owner and a Branch Manager can sign in and are recognized
  as such.
- **Implementation:** `users.role` accepts all five values (`owner`, `admin`,
  `manager`, `staff`, `customer`) since S1 (`app/models/user.py`, migration
  `6c2d9e4f7a13`). The resolver now recognizes all four workforce roles:
  `app/services/auth_context.py` — `WORKFORCE_ROLES` and the two
  `_EXPECTED_*_ROLE` maps (OWNER → organization role `owner`, no branch role;
  MANAGER → no organization role, branch role `manager`); the
  `unexpected_owner` refusal is narrowed to a stored `owner` role under a
  **non-Owner** global role. The same rule's write side moved with it:
  `app/services/organization.py` — `MEMBER_ROLES`, `organization_role_for`,
  `branch_role_for`, `_role_issues`. **No migration was needed** — the
  membership and assignment role CHECKs have accepted `owner` and `manager`
  since O3.3 (`9a3e6c1d7b54`).
- **Verification:** `tests/test_auth_context.py` — the 17-case acceptance
  matrix (108 collected in the file; 108 passed). Cases 1–16 are determined by
  D-AUTH-01/D-AUTH-07/D-AUTH-10; **case 17 (target scope) is pinned as
  current behaviour, not specified** — R1–R3 are AUTH-012 and D-AUTH-03's
  technical design is explicitly not finalized, so no outcome was invented.
  Regressions: `test_authz_shadow.py`, `test_membership_roles.py`,
  `test_permissions.py`, `test_role_matrix.py`, the two membership/owner-slot
  migration suites, `test_installation.py`, the O3.1 route and service
  baselines, `test_m4_account_security.py`, `test_create_admin.py`.
- **Acceptance (D-AUTH-01):** met — the resolver's expected-role rules
  recognize Owner and Manager; the membership policy remains authoritative for
  permissions; inconsistent and unknown workforce states fail closed (12
  conflict combinations pinned in case 15).
- **Depends on:** D-AUTH-01. **Milestone:** DC1 (decision gate G1).
- **Open / constraints:** **recognition is not authorization.** An Owner or
  Manager account resolves correctly and can still use no restaurant
  workflow: `permissions_for()` still unions the global-role compatibility
  grants and `COMPATIBILITY_GRANTS` is empty for both new roles (AUTH-007);
  no route authorizes through the resolved context (AUTH-008); no service
  re-checks it (AUTH-009); the R5 cap still reads `users.role`
  (`app/services/pricing.py`, AUTH-013). Every route gate
  (`require_role`) and every service check lists only STAFF and ADMIN, so
  both new roles are refused everywhere — fail-closed, and the reason the
  shadow evaluator records a disagreement on every workforce route such an
  account touches (expected D-AUTH-05 evidence, not a defect). There is still
  no write path that creates an Owner or Manager: designation and transfer are
  CLI-only (AUTH-014/015, D-AUTH-06) and Manager appointment is AUTH-016
  (D-AUTH-07); the roles are reachable today only by direct database rows.
  D-AUTH-02's requirement that a Manager never inherit ADMIN compatibility
  grants is pinned by case 16 (`refunds.create` denied, and not held at
  runtime either).

#### AUTH-007 — How membership-role grants combine with compatibility grants
- **Status:** `APPROVED, NOT STARTED` (D-AUTH-02 approved by the product owner 2026-11-17; not implemented)
- **Behaviour:** none directly; determines every runtime authorization answer.
- **Implementation:** current code unions them (`permissions_for()`), with
  empty role-grant maps.
- **Acceptance:** to be defined by D-AUTH-02; must include a test proving no
  role holds a permission its O3.5 policy denies.
- **Depends on:** D-AUTH-02. **Milestone:** DC1 (G1).

#### AUTH-008 — Runtime permission enforcement on routes
- **Status:** `BLOCKED` — by AUTH-006, AUTH-007, AUTH-010, AUTH-011 (implementation prerequisites; D-AUTH-01, D-AUTH-02, D-AUTH-04 and D-AUTH-05 were approved 2026-11-17)
- **Behaviour:** every workforce route authorizes through the resolved,
  membership-aware context and the approved policy instead of `users.role`;
  access for today's ADMIN and STAFF stays as the O3.1 baseline records except
  where the approved policy deliberately differs.
- **Implementation:** helpers exist (`@permission_required`,
  `require_permission`) but no route uses them; resolver exists but nothing
  calls it.
- **Verification (to build):** O3.1 baseline tests updated on purpose,
  route by route, with each intended change listed; permission-denial tests per
  role; `WorkforceContextError` response tests.
- **Route counts at the recorded checkpoint (`a517260`):**
  - **90** = all served (URL rule, method) pairs in the application (71 URL
    rules), counted from the app's `url_map`. This is **not** the number of
    routes needing workforce enforcement.
  - **54** = the workforce subset: every `/staff/*` and `/admin/*` pair, as
    mapped one-to-one to a permission in `ROUTE_PERMISSION`
    (`tests/test_permissions.py`). All 54 are still served at the checkpoint.
  - **36** = the remaining customer, public and shared-account pairs (`/`,
    `/menu…`, `/cart…`, `/checkout`, `/orders…`, `/reservations…`,
    `/preferences`, `/recommendations…`, `/account/…`, `/login…`, `/logout`,
    `/register`, `/locale`, `/health`). Customers authorize by ownership, not
    permissions.
- **Acceptance:** each of the 54 workforce pairs — plus any workforce pair
  added before DC1 closes — is enforced through its mapped permission; for
  each, the allowed roles equal the O3.5 policy for that permission; the 36
  customer/public/shared pairs keep their current behaviour exactly (O3.1
  baseline unchanged for them); no route reads a role, branch or organization
  from request data.
- **Depends on:** AUTH-006, AUTH-007, AUTH-010, AUTH-011.
- **Milestone:** DC1.

#### AUTH-009 — Service-level authorization for the O3.1 gap findings
- **Status:** `BLOCKED` — by AUTH-007 (implementation prerequisite; D-AUTH-02 and D-AUTH-11 were approved 2026-11-17)
- **Behaviour:** services refuse unauthorized actors even when a route is
  bypassed.
- **Implementation:** none; O3.1 pins 11 gaps as `test_gap_*` in
  `tests/test_authz_baseline_services.py`:
  `record_ledger_payment` / `refund_ledger_payment` / pricing-settings update /
  inventory purchase / order status transition / core `checkout` have no actor
  role check; some services take no actor; an admin can issue a reset code for
  or deactivate another admin; account services check role but not that the
  actor is active; staff approval has no service function.
- **Acceptance:** each gap either closed (its `test_gap_*` test replaced on
  purpose by a refusal test) or explicitly accepted by the product owner.
- **Depends on:** AUTH-007, D-AUTH-11. **Milestone:** DC1.

#### AUTH-010 — HTTP handling of `WorkforceContextError`
- **Status:** `APPROVED, NOT STARTED` (D-AUTH-04 approved by the product owner 2026-11-17; not implemented)
- **Behaviour:** what a workforce user sees when their organization context
  is missing, revoked or inconsistent (today the error is never raised in a
  request because nothing calls the resolver).
- **Depends on:** D-AUTH-04. **Milestone:** DC1.

#### AUTH-011 — Shadow evaluation before enforcement
- **Status:** `APPROVED, NOT STARTED` (D-AUTH-05 approved by the product owner 2026-11-17: shadow evaluation selected; not implemented)
- **Behaviour:** none user-visible. Shadow evaluation **must** run before
  enforcement (D-AUTH-05): it computes policy-based decisions alongside
  today's checks while the existing authorization remains authoritative;
  shadow decisions never grant or deny a request; disagreements are recorded
  securely and reviewed (and unexpected ones resolved) before enforcement.
- **Depends on:** D-AUTH-05. **Milestone:** DC1.

#### AUTH-012 — Target-aware enforcement of R1–R3
- **Status:** `BLOCKED` — by AUTH-006 (no Owner can exist), AUTH-008, and the D-AUTH-03 technical design (to be approved with the DC1 implementation plan); D-AUTH-03's enforcement direction and D-AUTH-09 were approved 2026-11-17
- **Behaviour:** an Admin cannot reset, deactivate, revoke or otherwise act
  on the Owner; Admins manage other Admins only while no Owner exists; once an
  Owner exists only the Owner manages Admin targets — through all four
  target-sensitive permissions.
- **Implementation:** metadata only (`POLICY_RESTRICTIONS` in
  `app/utils/role_matrix.py`); `app/services/accounts.py` today protects only
  the last active admin and self-deactivation.
- **Acceptance:** refusal tests for every (actor, target, permission,
  owner-exists) combination in R1–R3; the four permissions all covered.
- **Depends on:** AUTH-006, AUTH-008, D-AUTH-03, D-AUTH-09. **Milestone:** DC1.

#### AUTH-013 — Enforcement of R5 (Branch Manager discount cap = staff cap)
- **Status:** `BLOCKED` — by AUTH-006 and AUTH-008
- **Behaviour:** a Branch Manager's discounts are capped at the staff cap.
- **Implementation:** `app/services/pricing.py::apply_discount` chooses the
  cap from `users.role` (ADMIN 100 %, otherwise staff cap).
- **Acceptance:** cap chosen from the resolved role; tests for each role.
- **Depends on:** AUTH-006, AUTH-008, D-AUTH-03. **Milestone:** DC1.

#### AUTH-014 — Owner designation and transfer (R4, CLI-only)
- **Status:** `BLOCKED` — by AUTH-006 (D-AUTH-06 was approved 2026-11-17)
- **Behaviour:** an operator designates the Owner and transfers ownership from
  the command line only; no web workflow.
- **Implementation:** none (`app/cli.py` has `create-admin`,
  `installation show`, `organization members` — all read-only except
  `create-admin`).
- **Acceptance:** to be specified by D-AUTH-06; audited; at most one Owner.
- **Depends on:** AUTH-006, D-AUTH-06. **Milestone:** DC1.

#### AUTH-015 — Owner recovery
- **Status:** `APPROVED, NOT STARTED` (D-AUTH-06 approved by the product owner 2026-11-17; not implemented)
- **Behaviour:** what happens when the Owner account is lost, deactivated or
  its holder leaves.
- **Depends on:** D-AUTH-06. **Milestone:** DC1.

#### AUTH-016 — Branch Manager assignment and recognition
- **Status:** `BLOCKED` — by AUTH-006 and AUTH-008 (implementation prerequisites, as recorded under *Depends on*; D-AUTH-07 was approved 2026-11-17)
- **Behaviour:** an authorized user makes a staff member a Branch Manager (or
  revokes it); the manager then holds the O3.5 manager permissions.
- **Implementation:** none; the resolver rejects a stored `manager`
  (`role_mismatch`).
- **Depends on:** AUTH-006, AUTH-008, D-AUTH-07. **Milestone:** DC1.

#### AUTH-017 — Workforce management UI (memberships and branch assignments)
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** an authorized admin views, adds, revokes and reinstates
  memberships and branch assignments from the web interface.
- **Exists:** services `add_member`, `assign_branch`, revoke/reinstate (audited,
  atomic) in `app/services/organization.py`; read-only `flask organization
  members`; enrollment on invite/`create-admin`. Verified by
  `tests/test_organization.py` (e.g.
  `test_revoking_a_membership_revokes_its_assignments_atomically`).
- **Remains:** any UI or write command; authorization through the policy
  (`organization.members.manage`, `branch.members.manage`) with R1–R3.
- **Depends on:** AUTH-008, AUTH-012. **Milestone:** DC1.

#### AUTH-018 — Branch-scoped authorization
- **Status:** `BLOCKED` — by AUTH-008
- **Behaviour:** branch-scoped permissions apply to the branch the actor is
  assigned to.
- **Implementation:** one installation = one organization + one branch (O1);
  operational tables carry no branch id, so every branch-scoped check is
  currently trivially "this branch".
- **Depends on:** AUTH-008. **Milestone:** DC1 (the local single-branch
  form). Any branch scoping of operational *data* is a separate entry,
  ORG-005 (DC9), not a second milestone for this one. D-ORG-01 governs
  ORG-005; it does not gate AUTH-018 or DC1.

#### AUTH-019 — Policy representation once it decides access
- **Status:** `NOT DECIDED`
- **Behaviour:** none; whether frozen dataclasses and module constants remain
  adequate when runtime authorization depends on them.
- **Depends on:** D-AUTH-08. **Milestone:** DC1.

---

### D.2 CUST — Customer application

#### CUST-001 — Customer registration, sign-in and password change
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** public registration (role fixed to customer), sign-in,
  password change with re-authentication that signs out other sessions.
- **Implementation:** `app/routes/auth.py` (`/register`),
  `app/routes/account.py` (`/account/password`), `app/services/auth.py`.
- **Verification:** `tests/test_auth.py`
  (`test_1_registration_succeeds_with_valid_data`,
  `test_14_user_cannot_assign_themselves_admin_role`, …),
  `tests/test_m4_account_security.py`
  (`test_password_change_works_for_every_role`,
  `test_password_change_signs_out_other_sessions`).
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### CUST-002 — Customer self-service password reset
- **Status:** `NOT DECIDED`
- **Behaviour:** a customer who forgot their password regains access.
- **Exists:** only admin-issued one-time reset codes (`/admin/accounts/<id>/reset`,
  `/account/setup`). No email or SMS capability exists (STATUS "What does NOT
  exist": "email of any kind").
- **Depends on:** D-CUST-01 (channel). **Milestone:** DC2.

#### CUST-003 — Customer profile management
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** a customer views and edits their own account details.
- **Exists:** `/account/` renders the customer dashboard only; no edit form.
- **Acceptance:** fields per D-CUST-03; uniqueness rules as registration;
  audited; cannot change role.
- **Depends on:** D-CUST-03. **Milestone:** DC2.

#### CUST-004 — Menu browsing, categories and dish detail
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** public menu by category in display order, dish detail,
  sold-out and inactive items hidden.
- **Implementation:** `app/routes/menu.py`, `app/services/menu.py`,
  `app/templates/menu/index.html`, `menu/detail.html`.
- **Verification:** `tests/test_m5_catalog.py::test_public_menu_follows_category_then_item_order`,
  `test_sold_out_item_leaves_the_menu_cart_and_checkout`,
  `test_inactive_category_hides_its_items_everywhere`,
  `test_available_item_in_active_category_is_public_everywhere`;
  `tests/test_menu.py` (model and admin-side rules).
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### CUST-005 — English and Nepali menu content
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** category and item names/descriptions shown in English or
  Nepali by the customer's chosen language, falling back to English.
- **Implementation:** `app/utils/locale.py` (`localized`, `current_locale`),
  `POST /locale`, translation columns (migration `c2d5f8a1b3e6`), Nepali fields
  in `CategoryForm` / `MenuItemForm`.
- **Verification:** `tests/test_m5_catalog.py::test_nepali_menu_renders_translated_items_and_categories`,
  `test_missing_nepali_falls_back_to_canonical`,
  `test_switcher_sets_the_locale_and_returns_to_a_local_page`,
  `test_admin_enters_edits_and_clears_nepali_text`,
  `test_operations_shell_stays_english`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met for menu content. **Milestone:** done.
- **Open / constraints:** interface text ("page chrome") stays English by
  design — see CUST-006.

#### CUST-006 — Nepali user-interface text
- **Status:** `NOT DECIDED`
- **Behaviour:** buttons, labels, messages and pages in Nepali.
- **Exists:** nothing; `app/utils/locale.py` states "Not a UI translation layer
  -- page chrome stays English". No i18n framework.
- **Depends on:** D-CUST-02. **Milestone:** DC10.

#### CUST-007 — In-page dish search
- **Status:** `IMPLEMENTED, NOT VERIFIED`
- **Behaviour:** a search box on `/menu` filters the dishes on the page by
  name, category, cuisine and diet (client-side).
- **Implementation:** `app/templates/menu/index.html` (`#menu-search`,
  `data-filter`).
- **Verification:** none found (no test references the filter).
- **Acceptance:** a test (template or browser) proving the filter and its
  empty state. **Milestone:** DC2.

#### CUST-008 — Server-side search and attribute filters
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** search and filter by dietary type, spice level and cuisine
  that works without JavaScript and across all pages.
- **Exists:** server-side category filter only (`?category_id=`).
- **Acceptance:** allow-listed filter values; empty-state message; works with
  both languages. **Milestone:** DC2.

#### CUST-009 — Dietary preferences and recommendations
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** customers save preferences; deterministic TF-IDF
  recommendations never include dietary-filtered or unavailable items.
- **Implementation:** `app/routes/preferences.py`,
  `app/services/preferences.py`, `app/services/recommendations.py`.
- **Verification:** `tests/test_recommendations.py`,
  `tests/test_preference_safeguard.py`, `tests/test_match_scoring.py`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### CUST-010 — Session cart
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** add/update/remove/clear items; quantities bounded.
- **Exists (verified):** `app/routes/cart.py`, `app/services/cart.py`;
  `tests/test_orders.py` tests 1–10, 26.
- **Remains:** the anonymous cart is discarded on login (STATUS known issue
  #3).
- **Acceptance:** an anonymous cart survives sign-in (merge rule to be stated
  in the milestone plan). **Milestone:** DC2.

#### CUST-011 — Checkout with server-side pricing and tax
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** customer checkout with source `takeaway` or `online`
  (`CUSTOMER_ORDER_SOURCES`; `online` is the default); customers cannot
  self-seat dine-in; prices, tax and totals computed on the server; price
  snapshots.
- **Implementation:** `app/routes/orders.py`, `app/services/orders.py`
  (`checkout_as_customer`, `checkout`), `app/services/pricing.py`.
- **Verification:** `tests/test_orders.py` (tests 11–19, 25, 27–28),
  `tests/test_pricing.py::test_checkout_snapshots_default_tax`,
  `test_checkout_page_previews_tax`,
  `tests/test_restaurant_ops.py::test_checkout_route_refuses_customer_dine_in`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.
- **Open / constraints:** checkout idempotency relies on cart clearing (known
  issue #4) — QA item, §I.1.

#### CUST-012 — Order history, detail and customer cancellation
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** customers see only their own orders; cancel before
  preparation starts and only when no money is held.
- **Implementation:** `app/routes/orders.py`, `app/services/orders.py`
  (`cancel_order_as_customer`, `customer_can_cancel`).
- **Verification:** `tests/test_orders.py::test_20…`, `test_21_idor_attempt_rejected`;
  `tests/test_restaurant_ops.py` (cancellation and race tests).
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### CUST-013 — Live order status
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** the customer's order page updates as the kitchen and staff
  move the order on.
- **Exists:** status shown on page load
  (`tests/test_staff_orders.py::test_7_customer_sees_own_order_status`).
- **Remains:** automatic update; no refresh or polling on
  `orders/detail.html`.
- **Depends on:** D-UX-02. **Milestone:** DC2.

#### CUST-014 — Customer payment history
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** a customer sees what they paid and what was refunded.
- **Exists:** `orders/detail.html` lists the order's ledger *payment* entries
  and a payment badge; verified indirectly by ledger route tests.
- **Remains:** ledger refund entries are not listed to the customer (only the
  legacy `order.payment.refunded_amount`); no cross-order payment history
  view.
- **Depends on:** FIN-005 for balance semantics. **Milestone:** DC2.

#### CUST-015 — Outstanding balance visibility
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** a customer sees how much of an order remains unpaid.
- **Exists:** "Partially paid" badge
  (`app/templates/partials/_payment_badge.html`).
- **Remains:** the amount due on an order is shown only on the staff page
  (`staff/order_detail.html`), not to the customer. This entry covers the
  per-order balance; a customer-level total (FIN-007) is shown only if
  D-FIN-05 approves one.
- **Depends on:** D-FIN-01 (order balance rules). **Milestone:** DC2.

#### CUST-016 — Customer-initiated payment (incl. partial)
- **Status:** `NOT DECIDED`
- **Behaviour:** whether a customer can pay (fully or partly) through the
  application.
- **Exists:** no payment gateway (STATUS "online payment gateway" absent);
  all payments are recorded by staff.
- **Depends on:** D-FIN-03. **Milestone:** DC6, conditional on D-FIN-03
  approving customer-initiated payment (if not approved, the entry is closed
  as an owner-approved exception, §J).

#### CUST-017 — Reservations
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** customers book a table for a fixed two-hour slot, see and
  cancel their own reservations; double booking prevented; active-booking
  limit.
- **Implementation:** `app/routes/reservations.py`,
  `app/services/reservations.py` (`SLOT_STARTS`, `MAX_DAYS_AHEAD`).
- **Verification:** `tests/test_reservations.py` (21, incl.
  `test_concurrent_bookings_only_one_wins`), MySQL concurrency guard.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`; the concurrency tests ran in the MySQL job only).
- **Acceptance:** met. **Milestone:** done.
- **Open / constraints:** slots are code constants — UX-006.

#### CUST-018 — Customer notifications
- **Status:** `NOT DECIDED`
- **Behaviour:** customers are told about order-status changes, cancellations
  and reservation changes (STATUS known issue #11: "customer notification is
  still missing").
- **Depends on:** D-UX-01 (channel; local-first, no email exists).
  **Milestone:** DC2.

#### CUST-019 — Responsive customer interface
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** every customer page usable on phone and desktop.
- **Exists (verified):** M6.1 design system, M6.2 mobile layouts for
  cart/checkout/order history — `tests/test_m6_design.py`,
  `tests/test_m6_2_responsive.py`.
- **Remains:** an audit of the remaining customer pages (menu detail,
  reservations, preferences, account) against the same standard.
- **Milestone:** DC10.

#### CUST-020 — Customer dashboard
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** after sign-in a customer lands on a dashboard with their own
  data only.
- **Implementation:** `app/routes/account.py::index`,
  `app/templates/dashboard/customer.html`.
- **Verification:** `tests/test_reservations.py::test_customer_login_lands_on_dashboard_with_own_data_only`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

---

### D.3 POS — Staff and point of sale

#### POS-001 — Staff dashboard
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** staff landing page with order, table, reservation and
  low-stock KPIs.
- **Implementation:** `app/services/dashboard.py`,
  `app/templates/dashboard/staff.html`.
- **Verification:** `tests/test_ui_overhaul.py::test_staff_dashboard_is_operational_and_shows_no_money`
  (asserts "Kitchen now", "Order queue", "Low stock" with the low ingredient,
  today's reservations, and no currency amounts on the staff dashboard);
  `tests/test_reservations.py::test_staff_and_admin_dashboards_unchanged`
  (only checks the staff variant renders, not the KPIs).
- **Evidence:** E1 · E2 · E3 (the first test body) · E4.
- **Acceptance:** met. **Milestone:** done.

#### POS-002 — Staff order entry (dine-in and takeaway)
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** `/staff/orders/new` — build an order, review server totals,
  place it; dine-in seats a free table.
- **Implementation:** `app/routes/staff_orders.py`,
  `app/services/orders.py::place_staff_order`.
- **Verification:** `tests/test_m3_staff_orders.py` (29).
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.
- **Open / constraints:** orders are owned by the acting staff account — see
  POS-007.

#### POS-003 — Table assignment and table board
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** only AVAILABLE/RESERVED tables can be seated; a table with an
  open order is never seated twice; table freed to CLEANING when its last
  order finishes; staff table board with status changes.
- **Implementation:** `app/routes/tables.py`, `app/services/tables.py`,
  `app/services/orders.py::_lock_table_for_seating`.
- **Verification:** `tests/test_m3_staff_orders.py::test_table_with_an_open_order_is_never_seated_twice`,
  `tests/test_restaurant_ops.py::test_valid_and_invalid_table_status_changes`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### POS-004 — Order workflow (status transitions)
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** pending → confirmed → preparing → ready → (served) →
  completed, or cancelled before ready; atomic, race-safe; stock deducted on
  completion.
- **Implementation:** `app/services/orders.py`
  (`ALLOWED_STATUS_TRANSITIONS`, `_apply_transition`).
- **Verification:** `tests/test_staff_orders.py`,
  `tests/test_restaurant_ops.py::test_full_valid_lifecycle`,
  `test_two_staff_cannot_double_transition`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.
- **Open / constraints:** completion does not require full payment — see
  FIN-005.

#### POS-005 — Open-order editing (add/remove items)
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** staff add or remove items on an open order (STATUS: "No
  'add items to an open order'").
- **Exists:** nothing; an order's items are fixed at checkout.
- **Acceptance:** rules from D-POS-03 (which statuses, kitchen visibility of
  changes, re-pricing, interaction with discounts and payments already taken,
  stock); audited; totals recomputed server-side.
- **Depends on:** D-POS-03, D-FIN-01, D-FIN-02. **Milestone:** DC3.

#### POS-006 — Order notes and special instructions
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** notes per order (and/or per item) entered by customer or
  staff, shown to staff and kitchen (STATUS known issue #37).
- **Exists:** no notes column on `orders` or `order_items`.
- **Acceptance:** length-bounded, escaped, visible on staff detail and kitchen
  board; scope (order vs item, who may enter) to be stated in the milestone
  plan. **Milestone:** DC3.

#### POS-007 — Customer lookup and attribution at the POS
- **Status:** `NOT DECIDED`
- **Behaviour:** staff attach a registered customer to an order they enter.
- **Exists:** none; `place_staff_order` docstring: "The order is owned by the
  acting staff account (walk-in guests have no account)".
- **Depends on:** D-POS-01. **Milestone:** DC3.

#### POS-008 — Payment collection (full and partial)
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** staff record cash/card/wallet payments of any amount up to
  the balance due; several payments per order; audited.
- **Implementation:** `POST /staff/orders/<id>/payment`,
  `app/services/payment_ledger.py::record_ledger_payment`,
  `app/models/payment_ledger.py`.
- **Verification:** `tests/test_payment_ledger_service.py`
  (`test_multiple_partial_payments_accumulate_to_exact_settlement`,
  `test_overpayment_rejected`, …), `tests/test_payment_ledger.py`,
  `tests/test_payments.py::test_payment_amount_is_server_validated_against_balance_due`,
  `test_payment_rbac_and_csrf` (that file dates from M11; its
  one-payment-per-order test concerns the legacy `payments` table only).
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met for per-order payments. **Milestone:** done.
- **Open / constraints:** the collection form is hidden once an order is
  completed (`staff/order_detail.html`) — FIN-005.

#### POS-009 — Authorized discounts
- **Status:** `VERIFIED COMPLETE` (global-role caps)
- **Behaviour:** percentage or fixed discount with reason; STAFF up to the
  staff cap, ADMIN up to 100 %; refused once paid or finished.
- **Implementation:** `POST /staff/orders/<id>/discount`,
  `app/services/pricing.py::apply_discount`.
- **Verification:** `tests/test_pricing.py::test_staff_cap_and_admin_up_to_100`,
  `test_stale_discount_after_payment_is_refused`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met for today's roles. **Milestone:** done; Manager cap is
  AUTH-013.

#### POS-010 — Receipts and bill printing
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** print a bill/receipt for an order (STATUS: "receipts" absent).
- **Exists:** no receipt template or print stylesheet.
- **Acceptance:** contents and format per D-POS-02; amounts from the ledger
  and price snapshots; reprint possible; audited if required.
- **Depends on:** D-POS-02, D-FIN-01/D-FIN-02 (bill per order or per visit).
  **Milestone:** DC3.

#### POS-011 — Live operational updates for staff
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** the staff order queue and table board update without manual
  reload.
- **Exists:** none on staff pages (only the kitchen board refreshes).
- **Depends on:** D-UX-02. **Milestone:** DC3.

#### POS-012 — Staff sold-out control
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** staff mark menu items available/unavailable at `/staff/menu`.
- **Implementation:** `app/routes/staff_menu.py`, `app/services/menu.py`.
- **Verification:** `tests/test_m5_catalog.py::test_staff_and_admin_mark_sold_out_and_available`,
  `test_customers_and_anonymous_cannot_change_availability`,
  `test_availability_requires_csrf`,
  `test_sold_out_item_leaves_the_menu_cart_and_checkout`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### POS-013 — Staff reservation handling
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** staff list reservations and move them through their states.
- **Implementation:** `/staff/reservations`, `app/services/reservations.py`.
- **Verification:** `tests/test_reservations.py::test_staff_status_transitions`,
  `test_staff_list_shows_username_not_email_and_can_mark_completed`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### POS-014 — Staff order queue pagination
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** staff can reach every relevant order, not only the newest.
- **Exists:** queue is unpaginated (STATUS known issues #12/#39).
- **Remains:** pagination or filtering that keeps every active order visible.
  **Milestone:** DC3.

---

### D.4 KITCHEN — Kitchen operations

#### KITCHEN-001 — Kitchen display queue
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** active orders oldest first with their items; finished and
  cancelled orders leave the board; no customer data shown.
- **Implementation:** `app/routes/kitchen.py`, `app/services/kitchen.py`,
  `app/templates/kitchen/board.html`.
- **Verification:** `tests/test_kitchen.py`
  (`test_queue_groups_active_orders_oldest_first_and_hides_finished_ones`,
  `test_board_shows_what_to_cook_but_no_customer_data`,
  `test_cancelled_order_leaves_the_board`).
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### KITCHEN-002 — Preparation status, timestamps and stats
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** kitchen buttons drive the real workflow; `preparing_at` /
  `ready_at` stamped; average prep time and longest waiting shown.
- **Implementation:** `app/services/orders.py::_apply_transition`,
  `app/services/kitchen.py`; migration `f3a6d9b2e8c5`.
- **Verification:** `tests/test_kitchen.py::test_transitions_stamp_preparation_times`,
  `test_stats_average_prep_time_and_longest_waiting`,
  `test_kitchen_cannot_bypass_the_workflow`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### KITCHEN-003 — Automatic refresh
- **Status:** `IMPLEMENTED, NOT VERIFIED`
- **Behaviour:** the board reloads every 30 s.
- **Implementation:** `<meta http-equiv="refresh" content="30">` in
  `kitchen/board.html`.
- **Verification:** none found.
- **Acceptance:** a test asserting the refresh; mechanism may change under
  D-UX-02. **Milestone:** DC4.

#### KITCHEN-004 — New-order notification
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** the kitchen is alerted when a new order arrives.
- **Exists:** none.
- **Depends on:** D-KIT-02, D-UX-02. **Milestone:** DC4.

#### KITCHEN-005 — Kitchen-visible order notes
- **Status:** `BLOCKED` — by POS-006 (no notes exist)
- **Behaviour:** order/item notes shown prominently on the board.
- **Milestone:** DC4.

#### KITCHEN-006 — Item-level preparation status
- **Status:** `NOT DECIDED`
- **Behaviour:** each item marked prepared separately (today the board lists
  items, but status is per order).
- **Depends on:** D-KIT-01. **Milestone:** DC4.

#### KITCHEN-007 — Screen-appropriate kitchen layout
- **Status:** `IMPLEMENTED, NOT VERIFIED`
- **Behaviour:** readable on a wall-mounted display.
- **Implementation:** `kitchen/board.html` ("A wall screen").
- **Verification:** none specific.
- **Acceptance:** layout check at the target display size(s) to be named in
  the milestone plan. **Milestone:** DC4.

---

### D.5 ADMIN — Restaurant administration

#### ADMIN-001 — Admin dashboard
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** today's net sales, amount collected, and operational KPIs
  (kitchen state) on the admin landing page.
- **Implementation:** `app/services/dashboard.py`,
  `app/templates/dashboard/admin.html`.
- **Verification:** `tests/test_ui_overhaul.py::test_admin_dashboard_shows_the_business_view`
  (asserts today's net sales excluding tax, collected including tax, and
  "Kitchen now"). (An earlier draft cited
  `tests/test_sales.py::test_admin_dashboard_and_statement_render`; that test
  exercises the `/admin/reports` statement, not this dashboard — it is now
  cited under ADMIN-012.)
- **Evidence:** E1 · E2 · E3 · E4.
- **Acceptance:** met. **Milestone:** done.

#### ADMIN-002 — Account management (list, deactivate, reactivate, reset code)
- **Status:** `VERIFIED COMPLETE` (global-role rules)
- **Behaviour:** `/admin/accounts` lists all accounts with a role filter;
  deactivation revokes sessions; one-time reset codes; last active admin
  protected.
- **Implementation:** `app/routes/admin_accounts.py`,
  `app/services/accounts.py`.
- **Verification:** `tests/test_m4_account_security.py`
  (`test_admin_reset_flow`, …).
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met for today's rules. **Milestone:** done; R1–R3 are
  AUTH-012.

#### ADMIN-003 — Staff invitation and onboarding
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** admin invites staff (username + email); a single-use,
  expiring code shown once; staff sets a password at `/account/setup`.
- **Implementation:** `/admin/accounts/invite`,
  `app/services/accounts.py::invite_staff`, `account_tokens`.
- **Verification:** `tests/test_m4_account_security.py::test_admin_invites_and_staff_completes_setup`,
  `test_code_is_single_use`, `test_expired_code_is_refused`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### ADMIN-004 — Staff approval and revocation
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** `/admin/staff` approves or revokes staff; revocation ends the
  session on the next request.
- **Implementation:** `app/routes/admin_staff.py`.
- **Verification:** `tests/test_staff_approval.py`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.
- **Open / constraints:** no service function (O3.1
  `test_gap_staff_approval_has_no_service_function`) — AUTH-009.

#### ADMIN-005 — Customer management
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** an admin looks up a customer and sees their account, orders,
  payments and reservations.
- **Exists:** customers appear in `/admin/accounts` (role filter) and can be
  deactivated/reset.
- **Remains:** a customer detail view with history; search.
  **Milestone:** DC5.

#### ADMIN-006 — Role and permission management UI
- **Status:** `BLOCKED` — by AUTH-006 and AUTH-008 (D-AUTH-07 was approved 2026-11-17)
- **Behaviour:** authorized users assign workforce roles (Admin, Manager,
  Staff) within the approved policy; role change is absent today (STATUS).
- **Milestone:** DC5 (after DC1).

#### ADMIN-007 — Menu and category management
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** create/edit categories and items, prices, attributes,
  display order, Nepali text.
- **Note:** dish photos are decorative, vendored images chosen automatically
  from an item's name, category and cuisine (`app/utils/imagery.py`); admins
  cannot upload a photo per item. Per-item images are not listed in the
  approved inventory, so no entry is created for them here.
- **Implementation:** `app/routes/admin_menu.py`, `app/services/menu.py`.
- **Verification:** `tests/test_menu.py` (tests 1–22),
  `tests/test_m5_catalog.py`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### ADMIN-008 — Ingredient and recipe management
- **Status:** `VERIFIED COMPLETE`
- **Implementation:** `/admin/inventory/new|<id>/edit`,
  `/admin/menu/<id>/recipe`, `app/services/inventory.py`.
- **Verification:** `tests/test_inventory.py::test_admin_manages_ingredients_and_recipes`,
  `test_recipe_quantities_survive_menu_form_edits`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### ADMIN-009 — Table management
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** create and edit tables (unique name, capacity, status).
- **Implementation:** `/admin/tables/new`, `/admin/tables/<id>/edit`.
- **Verification:** `tests/test_restaurant_ops.py::test_table_creation_and_unique_name`,
  `test_capacity_validated`, `test_admin_creates_table_and_board_shows_active_order`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### ADMIN-010 — Payments view and refunds
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** `/admin/payments` lists ledger payments and refunds; admins
  refund a specific payment entry (partial or full, reason required).
- **Implementation:** `app/routes/admin_views.py::payments`,
  `POST /staff/orders/<id>/payments/<entry_id>/refund`,
  `app/services/payment_ledger.py::refund_ledger_payment`.
- **Verification:** `tests/test_payment_ledger_service.py`
  (`test_partial_then_full_refund_never_exceeds_amount`,
  `test_refund_requires_a_nonempty_reason`),
  `tests/test_payments.py::test_refund_is_admin_only`,
  `tests/test_ui_overhaul.py::test_payments_page_admin_only_and_lists_refunds`
  (asserts anonymous 401, customer and staff 403, and the admin page listing
  the order, method, amount, refund amount, refund reason and refunding user).
- **Evidence:** E1 · E2 · E3 (the payments-page test) · E4.
- **Acceptance:** met. **Milestone:** done.

#### ADMIN-011 — Tax and discount-cap settings
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** `/admin/settings` edits the tax rate and staff discount cap;
  audited; never changes existing orders.
- **Implementation:** `app/routes/admin_settings.py`,
  `app/services/pricing.py`, `pricing_settings`.
- **Verification:** `tests/test_pricing.py::test_settings_page_admin_only_and_audited`,
  `test_setting_changes_never_touch_existing_orders`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### ADMIN-012 — Sales reports
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** `/admin/reports` — daily/hourly, by source and table, range
  presets; gross, discounts, tax, refunds, net, collected; from ledger and
  price snapshots.
- **Implementation:** `app/services/sales.py`, `app/routes/reports.py`.
- **Verification:** `tests/test_sales.py` (12 tests, incl.
  `test_reports_use_historical_prices_not_current_menu`,
  `test_cancelled_and_unfinished_orders_are_not_sales`,
  `test_admin_dashboard_and_statement_render` — the latter renders the
  `/admin/reports` statement),
  `tests/test_pricing.py::test_report_uses_snapshots_not_current_settings`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### ADMIN-013 — Operational reports
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** reports beyond sales — e.g. preparation times, reservations,
  table turnover — as listed in the milestone plan (scope: "Sales and
  operational reports").
- **Exists:** kitchen stats on the board only (KITCHEN-002).
- **Acceptance:** report list approved by the product owner at milestone
  start. **Milestone:** DC5.

#### ADMIN-014 — Audit history view
- **Status:** `VERIFIED COMPLETE` (reclassified in the v1.0 correction pass
  from `IMPLEMENTED, NOT VERIFIED`: the content test below had been missed)
- **Behaviour:** `/admin/audit` lists audit events newest first, ADMIN only,
  with an allow-listed event filter and escaped metadata.
- **Implementation:** `app/routes/admin_views.py::audit`, `app/templates/admin/audit.html`.
- **Verification:** `tests/test_ui_overhaul.py::test_audit_page_admin_only_filters_by_allow_list_and_escapes`
  (asserts staff 403, a script payload rendered escaped, and the
  `?event=login_failure` filter excluding other events).
- **Evidence:** E1 · E2 · E3 · E4.
- **Acceptance:** met. **Milestone:** done. Paging beyond `PAGE_SIZE` is
  ADMIN-017.

#### ADMIN-015 — Restaurant profile
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** name, tagline, address, phone, email, default language;
  admin-only, audited old → new.
- **Implementation:** `/admin/settings/restaurant`,
  `app/services/restaurant.py`, `restaurant_profile`.
- **Verification:** `tests/test_m5_catalog.py`
  (`test_admin_updates_profile_and_the_change_is_audited`, …).
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done. Branding is UX-002.

#### ADMIN-016 — Administrative notifications
- **Status:** `NOT DECIDED`
- **Behaviour:** admins alerted to events (e.g. low stock, refunds, pending
  approvals) — which events and how.
- **Depends on:** D-UX-01. **Milestone:** DC5.

#### ADMIN-017 — Paginated admin lists
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** admins can reach every payment and audit row, not only the
  newest page.
- **Exists:** `/admin/payments` and `/admin/audit` use `.limit(PAGE_SIZE)`
  with no paging (STATUS known issues #12/#39).
- **Remains:** paging/filtering. **Milestone:** DC5.

---

### D.6 FIN — Financial completion

#### FIN-001 — Payment ledger as the only payment writer
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** every payment and refund is an append-only ledger entry with
  an unconditional audit event, written under the order-row lock.
- **Implementation:** `app/services/payment_ledger.py`,
  `app/models/payment_ledger.py`; legacy writer retired (M7.5.4.7).
- **Verification:** `tests/test_payment_ledger*.py` (service, audit,
  migration, reconciliation), `tests/test_mysql_concurrency.py`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`; the concurrency tests ran in the MySQL job only).
- **Acceptance:** met. **Milestone:** done.

#### FIN-002 — Multiple partial payments per order
- **Status:** `VERIFIED COMPLETE` — see POS-008.

#### FIN-003 — Refunds against a specific payment
- **Status:** `VERIFIED COMPLETE` — see ADMIN-010.

#### FIN-004 — Ledger corrections and adjustments
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** authorized staff correct a mistaken payment or record a
  standalone adjustment, with reason and audit.
- **Exists:** schema only — `LedgerEntryType.ADJUSTMENT` / `CORRECTION`,
  `corrected_amount` projection, CHECKs (`app/models/payment_ledger.py`).
- **Remains:** service functions, UI, authorization, report treatment.
- **Depends on:** D-FIN-04. **Milestone:** DC6.

#### FIN-005 — Post-completion order balance (one order)
- **Status:** `NOT DECIDED`
- **Scope:** the unpaid balance (`total − amount_settled`) of **a single
  order** that reaches `completed`. The aggregate across a customer's orders
  is a different concept — FIN-007.
- **Current behaviour (evidence):** `_apply_transition`
  (`app/services/orders.py`) completes an order without checking
  `amount_settled`; `record_ledger_payment` would still accept a payment on a
  completed order (it refuses only cancelled orders); but the staff
  collection form is shown only while the order is not completed or cancelled
  (`app/templates/staff/order_detail.html`, condition
  `balance_due > 0 and order.status.value not in ("completed", "cancelled")`),
  so a balance left at completion cannot be collected from the UI.
- **Decision needed (D-FIN-01):** may a completed order retain an unpaid
  balance at all (or must completion require full settlement)? If it may: how
  the balance is displayed (staff, customer, admin), who may collect it, how
  the later payment is recorded, and how refunds, corrections and adjustments
  on such an order are reflected.
- **Integrity requirement (not negotiable, applies to every option):** a
  completed order must never silently lose an outstanding financial
  obligation. Any remaining balance stays traceable to the order and its
  ledger entries and reconcilable in reports; the ledger
  (`payment_ledger_entries`, `orders.amount_settled`) remains the only source
  of payment truth.
- **Acceptance (once decided):** the chosen rule enforced in the service
  (not only the template); tests for completion with and without a balance;
  report figures (`app/services/sales.py`) show any unpaid completed balance
  explicitly.
- **Depends on:** D-FIN-01; FIN-004 if corrections are part of the rule.
- **Milestone:** DC6. (D-FIN-01 is resolved at gate G2, before DC2, because
  CUST-015 and POS-010 display this balance; that does not move this entry.)

#### FIN-006 — Visit/table bills and split bills
- **Status:** `NOT DECIDED`
- **Behaviour:** one bill across several orders at a table; splitting a bill
  among guests (STATUS known issue: "No partial/split payment ledger or
  outstanding-balance workflow … a product decision, not yet made").
- **Depends on:** D-FIN-02. **Milestone:** DC6.

#### FIN-007 — Customer-level outstanding balance (aggregate across orders)
- **Status:** `NOT DECIDED`
- **Scope:** an aggregate balance owed by (or credit held for) **a customer
  across their orders** — not the balance of one completed order (FIN-005).
- **Exists:** nothing; orders placed at the POS are owned by the staff
  account, so most walk-in orders have no customer to aggregate against
  (POS-007).
- **Decision needed (D-FIN-05):** whether a customer-level balance exists at
  all; if so, how it is derived (always computed from per-order ledger state,
  never stored independently), who sees it, and how it is settled.
- **Integrity requirement:** any customer-level figure must be derivable from
  per-order ledger state and reconcile to it exactly.
- **Depends on:** D-FIN-05, FIN-005, POS-007. **Milestone:** DC6.

#### FIN-008 — Consistent financial figures across interfaces
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** customer order page, staff order page, admin payments,
  dashboard and sales report agree for every order.
- **Exists:** sales report and admin payments read the ledger
  (`app/services/sales.py` docstring; `admin_views.py`); per-area tests.
- **Remains:** a cross-interface consistency test; the documented badge gap
  (a ledger-only order paid then fully refunded reads "Unpaid",
  `_payment_badge.html`); customer page omits ledger refunds (CUST-014).
  **Milestone:** DC6.

#### FIN-009 — Financial reporting for refunds/corrections
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** reports show payments, refunds and (once built) corrections.
- **Exists:** refunds and collected in `/admin/reports` (ADMIN-012).
- **Remains:** corrections/adjustments once FIN-004 exists.
- **Depends on:** FIN-004. **Milestone:** DC6.

---

### D.7 INV — Inventory completion

#### INV-001 — Ingredients and recipes — `VERIFIED COMPLETE` (see ADMIN-008).

#### INV-002 — Stock movements (purchase, restock, waste, adjustment)
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** ledgered movements; staff record purchases/restock/waste but
  not adjustments; admins adjust.
- **Implementation:** `POST /staff/inventory/<id>/movement`,
  `app/services/inventory.py::record_movement`, `stock_movements`.
- **Verification:** `tests/test_inventory.py::test_purchase_restock_waste_adjustment_are_ledgered`,
  `test_staff_cannot_adjust`, `test_invalid_movements_rejected`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### INV-003 — Stock movement history view
- **Status:** `IMPLEMENTED, NOT VERIFIED`
- **Behaviour:** `/staff/inventory/<id>` shows an ingredient's movements.
- **Implementation:** `app/templates/inventory/detail.html`.
- **Verification:** reachability only (`tests/test_authz_baseline_routes.py`,
  `tests/test_demo_flow.py`); no content test found.
- **Remains:** content test; paging for long histories. **Milestone:** DC7.

#### INV-004 — Automatic deduction on completed sales
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** recipe quantities deducted exactly once at completion;
  completion refused under shortage; cancelled/unfinished orders deduct
  nothing; race-safe.
- **Implementation:** `app/services/inventory.py::deduct_for_order` (M7.4
  locking).
- **Verification:** `tests/test_inventory.py::test_completion_deducts_the_recipe_exactly_once`,
  `test_completion_refused_when_stock_is_insufficient`,
  `tests/test_mysql_concurrency.py`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`; the concurrency tests ran in the MySQL job only).
- **Acceptance:** met. **Milestone:** done.

#### INV-005 — Low-stock indicators
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** ingredients at or below `minimum_quantity` flagged on the
  inventory list, detail and staff dashboard.
- **Implementation:** `app/models/ingredient.py::is_low`.
- **Verification:** `tests/test_inventory.py::test_low_stock_detection`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### INV-006 — Inventory and ingredient-usage reports
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** stock levels over time and ingredient usage by period/item.
- **Exists:** no inventory report (reports cover sales only).
- **Depends on:** D-INV-01 for any valuation. **Milestone:** DC7.

#### INV-007 — Ingredient costs and stock valuation
- **Status:** `NOT DECIDED`
- **Behaviour:** cost per ingredient; stock and recipe valuation (STATUS known
  issue #36 "No ingredient costs").
- **Depends on:** D-INV-01. **Milestone:** DC7 if approved.

#### INV-008 — Consistent stock calculation
- **Status:** `VERIFIED COMPLETE`
- **Behaviour:** the stored `ingredients.current_quantity` matches the sum of
  that ingredient's stock movements, including under concurrent movements and
  sale deductions; a second sale row for one order is impossible.
- **Implementation:** `app/services/inventory.py` (quantity and movement
  written together), `app/models/ingredient.py`.
- **Verification:** `tests/test_mysql_concurrency.py::test_concurrent_movements_and_sale_deductions_never_lose_an_update`
  (MySQL job only; compares `current_quantity` with the movement sum, lines
  668–669); `tests/test_demo_flow.py` integrity check "stock = ledger sum"
  (SQL over `stock_movements`); `tests/test_inventory.py::test_database_rejects_a_second_sale_row`,
  `test_failed_completion_rolls_back_the_deduction`.
- **Evidence:** E1 · E2 · E3 (the concurrency assertion and the demo-flow
  check) · E4 (concurrency test in the MySQL job; skipped on SQLite).
- **Acceptance:** met. **Milestone:** done.

---

### D.8 AI — Hybrid AI

Approved decision: keep local Qwen for recommendation explanations with the
deterministic engine as authority; add Google Gemini as the primary cloud
provider for optional business assistance; Owner and Organization Admin only;
core operations never depend on Gemini or internet; metering in scope;
HQ allowances deferred.

**Hard constraint for every AI entry:** `tests/test_llm.py::test_13_no_external_api_or_secret_in_the_ai_code`
forbids `gemini`, `api_key`, `http://`, `https://`, `requests.post` and
`urllib.request` in `app/services/local_llm.py`. Gemini code must live in a
separate module so the local Qwen path stays provably offline; that test must
not be weakened. `docs/AI.md` §8 and `docs/SECURITY.md` ("There is no API key
in the codebase because there is no external service") must be updated in the
same milestone (§H, DOC-11).

#### AI-001 — Local Qwen recommendation explanations
- **Status:** `VERIFIED COMPLETE` (the integration, guards and failure
  behaviour; not inference quality with the real weights)
- **Behaviour:** optional explanation for recommendations, off by default
  (`LLM_ENABLED`), never altering authoritative data, offline-only.
- **Implementation:** `app/services/local_llm.py`, `/recommendations/explain`,
  `config.py` `LLM_*`.
- **Verification:** `tests/test_llm.py` (e.g.
  `test_6_llm_disabled_returns_none_without_loading`,
  `test_8_llm_output_cannot_alter_authoritative_data`,
  `test_9_llm_failure_does_not_break_recommendations`,
  `test_12_prompt_injection_via_menu_text_is_neutralised`,
  `test_13_no_external_api_or_secret_in_the_ai_code`). `test_llm.py` runs in
  full in CI without the weights; the adapter tests that load the real Qwen
  weights (`tests/test_dataset_v2/v3/v4.py`) skip in CI because `models/` is
  git-ignored (§B.4).
- **Evidence:** E1 · E2 · E3 (`test_13` only) · E4 for `test_llm.py`. Real-weight
  inference has no CI evidence.
- **Acceptance:** met; must be preserved unchanged by AI-002+.
  **Milestone:** done.

#### AI-002 — Gemini provider integration
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** the application can call Gemini for business assistance.
- **Exists:** no cloud AI code.
- **Acceptance:** separate module; timeouts; no call on any core-operations
  request path; failure never breaks a page; API key never logged or shown.
- **Depends on:** D-AI-01, D-AI-02. **Milestone:** DC8.

#### AI-003 — AI provider configuration and AI-disabled mode
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** an installation enables/disables cloud AI; disabled is the
  default and hides AI features.
- **Exists:** `LLM_ENABLED` governs local Qwen only.
- **Depends on:** D-AI-02. **Milestone:** DC8.

#### AI-004 — Owner/Admin-only AI access
- **Status:** `BLOCKED` — by AUTH-006/AUTH-008 (no Owner or Organization Admin
  is recognized at runtime yet)
- **Behaviour:** only Owner and Organization Admin reach AI features; Managers,
  Staff and Customers do not.
- **Acceptance:** permission-gated; denial tests for every other role.
  **Milestone:** DC8 (after DC1).

#### AI-005 — Restaurant-scoped system instructions
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** every Gemini request carries instructions that confine it to
  this restaurant's business assistance.
- **Depends on:** AI-002. **Milestone:** DC8.

#### AI-006 — Business, sales, menu and operational insights
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** Owner/Admin ask for insights over sales, menu performance and
  operations.
- **Depends on:** AI-002, D-AI-01 (what data may leave the premises).
  **Milestone:** DC8.

#### AI-007 — Usage metering (tokens, requests, model and provider records)
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** every AI request recorded locally with provider, model,
  token counts, outcome and actor.
- **Acceptance:** new table + migration; recorded even on failure; visible to
  Owner/Admin. **Milestone:** DC8.

#### AI-008 — Cost estimates in USD and NPR
- **Status:** `NOT DECIDED`
- **Behaviour:** estimated cost per request and per period.
- **Depends on:** D-AI-03 (price table and exchange-rate source).
  **Milestone:** DC8.

#### AI-009 — Graceful offline behaviour
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** with no internet or no key, AI features show a clear
  "unavailable" state and nothing else is affected.
- **Acceptance:** tests with the provider unreachable. **Milestone:** DC8.

---

### D.9 ORG — Applicable local organization/branch functionality

#### ORG-001 — Installation, organization and branch identity (O1)
- **Status:** `VERIFIED COMPLETE`
- **Implementation:** `app/models/installation.py`,
  `app/services/installation.py`, migration `4c7e2a9f1b38`,
  `flask installation show` (commit `44e63c2`).
- **Verification:** `tests/test_installation*.py`; CI `43347276196`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### ORG-002 — Memberships and branch assignments (O2)
- **Status:** `VERIFIED COMPLETE` (data and services; no UI — AUTH-017)
- **Implementation:** `app/models/organization.py`,
  `app/services/organization.py`, migration `4f1d8b2c6a90` (commit `080fd5b`).
- **Verification:** `tests/test_organization*.py`; CI `43356441796`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met. **Milestone:** done.

#### ORG-003 — Workforce permission integration
- Covered by AUTH-008 – AUTH-018 (not duplicated here).

#### ORG-004 — Organization and branch information in the admin interface
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** authorized users see the installation's organization and
  branch identity in the UI (today CLI only, `flask installation show`).
- **Acceptance:** read-only; gated by `organization.view` once AUTH-008 exists.
- **Depends on:** AUTH-008. **Milestone:** DC9.

#### ORG-005 — Branch data scoping
- **Status:** `NOT DECIDED`
- **Behaviour:** whether operational data carries a branch id in this campaign.
- **Depends on:** D-ORG-01. **Milestone:** DC9.

#### ORG-006 — Organization-level shared customer identity foundation
- **Status:** `APPROVED, NOT STARTED`
- **Approved direction (product owner; recorded in the v1.0 correction
  pass):** customer identity is shared at the **organization** level;
  customers should not need unrelated accounts for each branch of the same
  organization; the organization owns the shared customer identity
  foundation; branch-level operational access and data visibility remain
  appropriately controlled.
- **Exists:** nothing organization-level for customers. `users` is local to
  one installation; customers are deliberately never organization members
  (O2: `test_customers_cannot_be_members`).
- **Constraints:** local-first — each branch installation works offline
  with its own MySQL; branch-to-HQ synchronization and any central identity
  service are **deferred** (§C.2), so this campaign builds only the local
  foundation and must not depend on synchronization to function.
- **Open technical decisions (D-ORG-02):** the schema boundary (which
  identity attributes are organization-owned vs branch-local); the stable
  organization-scoped customer identifier and how it relates to the O1
  `public_id`/`hq_id` pattern; which synchronization assumptions the
  foundation may make for later HQ work; how branch visibility of customer
  data is enforced.
- **Acceptance:** to be written at DC9 planning from the resolved D-ORG-02;
  no behaviour change for today's single-branch customers.
- **Depends on:** D-ORG-02, AUTH-008. **Milestone:** DC9.

#### ORG-007 — Optional organization-level shared menu templates
- **Status:** `APPROVED, NOT STARTED`
- **Approved direction (product owner; recorded in the v1.0 correction
  pass):** optional organization-level shared menu categories/templates;
  branches keep control of their local menu configuration and operational
  availability; sharing must never let one branch unintentionally overwrite
  another branch's local menu decisions.
- **Exists:** nothing; categories and items are local to the installation;
  staff availability control is local (`/staff/menu`).
- **Constraints:** local-first; no synchronization in this campaign (§C.2).
- **Open technical decisions (D-ORG-03):** ownership rules (which fields a
  template controls), branch override behaviour (what a branch may change
  locally and how an override survives template updates), how templates
  reach a branch installation without HQ synchronization, and how local
  availability stays branch-owned.
- **Acceptance:** to be written at DC9 planning from the resolved D-ORG-03;
  every branch-local menu decision and availability flag remains under that
  branch's control in all tests.
- **Depends on:** D-ORG-03. **Milestone:** DC9.

---

### D.10 UX — Restaurant configuration and usability

#### UX-001 — Restaurant profile — `VERIFIED COMPLETE` (see ADMIN-015).

#### UX-002 — Branding and logo
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** an admin uploads a logo and sets branding shown on customer
  pages and receipts.
- **Exists:** no logo field (`restaurant_profile` has name, tagline, address,
  phone, email, default_locale).
- **Acceptance:** validated upload (type/size), safe storage path, shown in
  header and receipts. **Milestone:** DC10.

#### UX-003 — Currency configuration
- **Status:** `NOT DECIDED`
- **Behaviour:** currency shown on all amounts.
- **Exists:** fixed `CURRENCY_SYMBOL = "Rs. "` with Nepali grouping
  (`app/utils/formatting.py`).
- **Depends on:** D-CFG-01. **Milestone:** DC10.

#### UX-004 — Tax configuration — `VERIFIED COMPLETE` (see ADMIN-011).

#### UX-005 — Menu display settings
- **Status:** `NOT DECIDED`
- **Behaviour:** settings that control how the menu is displayed — content not
  yet specified.
- **Depends on:** D-CFG-02. **Milestone:** DC10.

#### UX-006 — Reservation slot configuration
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** an admin sets reservation slot times and booking horizon.
- **Exists:** constants `SLOT_STARTS` (11:00–21:00, two-hour slots) and
  `MAX_DAYS_AHEAD = 60` in `app/services/reservations.py`.
- **Acceptance:** stored settings, validated, audited; existing bookings
  unaffected; double-booking guarantees preserved. **Milestone:** DC10.

#### UX-007 — Table configuration — `VERIFIED COMPLETE` (see ADMIN-009).

#### UX-008 — Receipt formatting
- **Status:** `BLOCKED` — by POS-010 (no receipts exist) and D-POS-02
- **Milestone:** DC10.

#### UX-009 — Language preferences
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** customers choose a language that persists.
- **Exists (verified):** session-level switcher, `?lang=`, browser language,
  restaurant default (`tests/test_m5_catalog.py`).
- **Remains:** a per-account preference, if wanted (part of D-CUST-02).
  **Milestone:** DC10.

#### UX-010 — Operational settings
- **Status:** `NOT DECIDED`
- **Behaviour:** admin-editable operational settings; which ones is undecided
  (candidates already configurable only by environment, e.g.
  `RESERVATION_ACTIVE_LIMIT`).
- **Depends on:** D-CFG-03. **Milestone:** DC10.

#### UX-011 — Installation and onboarding experience
- **Status:** `PARTIALLY IMPLEMENTED`
- **Behaviour:** a restaurant gets from a fresh machine to a working,
  configured installation.
- **Exists:** `setup.ps1`, `setup.bat`, `scripts/db_setup.py`,
  `flask create-admin`, `scripts/seed_demo.py`, `HANDOFF.md`.
- **Remains:** a guided first-run experience as decided in D-CFG-04.
  **Milestone:** DC10.

#### UX-012 — Responsive staff, admin and kitchen interfaces
- **Status:** `PARTIALLY IMPLEMENTED`
- **Exists:** shared Bootstrap layout; responsive work verified for customer
  order pages only (CUST-019).
- **Remains:** audit and fixes for staff/admin/kitchen at tablet and phone
  widths. **Milestone:** DC10.

#### UX-013 — Helpful errors and empty states
- **Status:** `IMPLEMENTED, NOT VERIFIED`
- **Exists:** `app/templates/errors/{403,404,500,generic}.html`; empty-state
  partial used on lists (e.g. `staff/order_list.html`, `menu/index.html`).
- **Verification:** error pages covered (e.g.
  `tests/test_staff_orders.py::test_18_missing_order_is_404_not_an_error_page`);
  empty states not systematically tested.
- **Remains:** review of every list/form for a helpful empty state and error.
  **Milestone:** DC10.

---

### D.11 INT — Product integration and development closure

#### INT-001 — Customer → staff → kitchen → payment → report flow
- **Status:** `VERIFIED COMPLETE` (test-client level)
- **Verification:** `tests/test_m10_end_to_end.py` (one scenario,
  customer → staff → admin through real HTTP routes, a separate client per
  role, 27 numbered checks); `tests/test_demo_flow.py` (the complete demo
  through real HTTP routes, ending with data-integrity SQL checks). Both run
  on SQLite and on MySQL in CI.
- **Evidence:** E1 · E2 · E3 (scope read from the module docstrings and step
  markers) · E4 · **E5** (test client, not a browser or real network; not E6).
- **Acceptance:** met for today's flow. **Milestone:** done. Extending the
  flow to new behaviour is INT-004 (DC11).

#### INT-002 — Access-aware navigation
- **Status:** `BLOCKED` — by AUTH-008
- **Behaviour:** menus and links show only what the signed-in role may do,
  from the same permission source that gates the routes.
- **Exists:** role-based navigation in `app/templates/base.html`.
  **Milestone:** DC11.

#### INT-003 — Live dashboard updates
- **Status:** `APPROVED, NOT STARTED`
- **Depends on:** D-UX-02. **Milestone:** DC11.

#### INT-004 — Cross-role financial and stock consistency checks
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** integration tests proving the same order shows the same money
  and stock effects in every interface (builds on FIN-008, INV-008), and the
  INT-001 end-to-end flow extended to the behaviour added in DC2–DC8.
  **Milestone:** DC11.

#### INT-005 — Documentation reconciliation
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** every conflict in §H corrected or explicitly marked historical.
  **Milestone:** DC11 (individual fixes may land earlier).

#### INT-006 — Final deferred-work list
- **Status:** `APPROVED, NOT STARTED`
- **Behaviour:** §I reviewed and handed to the QA/security/deployment phases,
  including the NFR-001 validation plan.
  **Milestone:** DC11.

---

### D.12 NFR — Non-functional requirements

#### NFR-001 — Minimum customer capacity
- **Status:** `APPROVED, NOT STARTED`
- **Requirement (approved by the product owner):** the restaurant
  application supports **at least 1,000 customers**.
- **What it means, and what it does not:**
  - The established target is **≥ 1,000 registered customer accounts** with
    realistic order history. `docs/PRODUCTION_READINESS.md` C2
    ("Registered-user capacity", NOT STARTED) states the same:
    "≥ 1,000 customer accounts with realistic order history (e.g. tens of
    thousands of orders) without degrading the SLOs".
  - **1,000 concurrent users has not been established and is not a
    requirement.** Concurrent active customers, concurrent orders,
    throughput, response-time targets and resource limits are separate
    quantities, and none has been defined (PRODUCTION_READINESS: C1
    "Measured load test" BLOCKED by D1–D5; C3 concurrent users, C4 checkout
    throughput and C5 resource measurements NOT STARTED / UNKNOWN; STATUS:
    "No capacity claim is made").
- **Current evidence:** none. Capacity has never been measured or tested
  (E1–E6 all absent for this requirement). Known obstacles already recorded:
  unpaginated or 200-row-capped staff and admin views (POS-014, ADMIN-017;
  PRODUCTION_READINESS C6); synchronous CPU generation for the local LLM
  (STATUS known issues #20a–24, #27).
- **Evidence needed to validate:** (1) the concurrency, throughput,
  response-time and resource targets defined (D-NFR-01); (2) a dataset of
  ≥ 1,000 customer accounts with realistic order history on MySQL 8.0;
  (3) a repeatable load test on representative branch hardware measuring
  the defined targets; (4) query plans (`EXPLAIN`) for the customer-history,
  order-queue, payments and audit queries on that dataset; (5) recorded
  results.
- **Development-campaign obligation:** no milestone may introduce an
  unbounded per-customer or per-order query on a page or API; each
  milestone's plan states any capacity-relevant change.
- **Primary milestone:** **none in DC1–DC11, by design.** Validation belongs
  to the later performance/capacity phase (§I.3), where this requirement is
  carried explicitly. DC11 (INT-006) hands over its validation plan, and §J
  requires that hand-over.
- **Depends on:** D-NFR-01; POS-014, ADMIN-017 for the known pagination
  obstacles.

---

## E. Existing implementation inventory

What already exists, so it is not rebuilt. "Verified" = named tests in the
suite that passed in CI `44052109851` at HEAD.

| Area | What exists | Evidence | Remaining **product** gaps (operational gaps are in §I) |
| --- | --- | --- | --- |
| Authentication & accounts | Three portals, Argon2id, session revocation, CSRF, password change, admin invitations, reset codes, deactivation, staff approval, `flask create-admin` | AUTH-001, CUST-001, ADMIN-002–004 | Self-service reset (CUST-002), profile edit (CUST-003), role change (ADMIN-006) |
| Menu & bilingual | Categories, items, display order, attributes, images, English/Nepali **content**, sold-out control | CUST-004/005, ADMIN-007, POS-012 | Nepali **UI** (CUST-006), server-side search (CUST-008) |
| Cart & checkout | Session cart, server-side pricing, tax snapshot, takeaway checkout | CUST-010/011 | Cart lost on login (CUST-010) |
| Orders & workflow | Customer and staff orders, atomic transitions, served step, cancellation rules, table seating | POS-002–004, CUST-012 | Open-order editing (POS-005), notes (POS-006), customer attribution (POS-007) |
| Kitchen | Board, timestamps, prep stats, 30 s refresh | KITCHEN-001–003 | Alerts (KITCHEN-004), notes (KITCHEN-005), item status (KITCHEN-006) |
| Tables & reservations | Table CRUD and board, fixed-slot reservations, double-booking prevention, active limit | ADMIN-009, CUST-017, POS-003/013 | Configurable slots (UX-006) |
| Payments, refunds, ledger | Ledger-only writer, partial/multiple payments, per-payment refunds, admin payments view, ledger-based reports, reconciliation and audit scripts | FIN-001–003, POS-008, ADMIN-010/012 | Corrections (FIN-004), balance semantics (FIN-005–007), receipts (POS-010) |
| Inventory | Ingredients, recipes, ledgered movements, exactly-once deduction with shortage refusal, low-stock flags | INV-001–005, INV-008 | Inventory/usage reports (INV-006), costs (INV-007) |
| Reporting & audit | Sales reports, dashboards, audit log with 47 event types, admin audit view | ADMIN-001/012/014 | Operational reports (ADMIN-013), pagination (ADMIN-017) |
| Backup/restore tooling | Encrypted, checksummed `mysqldump` backups, verified restore, retention, ledger audit drill (`scripts/backup_database.py`, `restore_database.py`, `audit_payment_ledger.py`) | `tests/test_backup_restore.py` (live drill ran on MySQL in CI per PRODUCTION_READINESS P4) | None as product; scheduling, off-site copies, alerting are operational (§I.5) |
| Rate limiting | Redis sliding-window limiter with per-process fallback on seven routes (S1-A/S1-B) | `tests/test_ratelimit*.py`; Redis job 23/23 in CI | None as product; no Redis deployed anywhere (§I.4) |
| O1/O2/O3 foundations | Identity, memberships, stored roles, permission catalog, resolver, inert policy | AUTH-002–005, ORG-001/002 | All runtime enforcement (DC1) |
| Local Qwen | Explanations behind deterministic guard, disabled by default, offline-only | AI-001 | None for Qwen; Gemini entirely new (AI-002+) |

---

## F. Remaining development milestones

The approved order is kept. Each milestone starts only after its decision gate
(the decisions in §G that block its entries) is resolved by the product owner.
Each entry appears in exactly one row's "Entries" column — its primary
implementation milestone. A gate may resolve a decision earlier than the
milestone that implements the affected entry (G2 and G3 do this); that is a
change of decision timing, not of ownership.

| # | Milestone | Entries | Decision gate | Notes on order |
| --- | --- | --- | --- | --- |
| DC1 | O3.6 workforce authorization | AUTH-006, AUTH-007, AUTH-008, AUTH-009, AUTH-010, AUTH-011, AUTH-012, AUTH-013, AUTH-014, AUTH-015, AUTH-016, AUTH-017, AUTH-018, AUTH-019 | **G1:** D-AUTH-01 – D-AUTH-07, D-AUTH-09, D-AUTH-11 (D-AUTH-10 is already resolved) — **G1 resolved 2026-11-17**: all nine approved by the product owner (D-AUTH-03 as an enforcement direction; its technical design is approved with the DC1 implementation plan) | First, as approved: AI access (AI-004), access-aware navigation (INT-002), role management (ADMIN-006) and R5 all depend on it. Expected to touch the O3.1 baseline on purpose; each changed expectation must be listed. |
| DC2 | Customer workflow completion | CUST-002, CUST-003, CUST-007, CUST-008, CUST-010, CUST-013, CUST-014, CUST-015, CUST-018 | **G2:** D-CUST-01, D-CUST-03, D-UX-01, **D-FIN-01** | Evidence-based adjustment to *decision timing only*: D-FIN-01 (post-completion order balance) is decided at G2 because CUST-014/015 display balances; FIN-005 itself is still implemented in DC6. D-CUST-02 may also be resolved here if convenient, but CUST-006 is implemented in DC10. |
| DC3 | POS and staff workflow | POS-005, POS-006, POS-007, POS-010, POS-011, POS-014 | **G3:** D-POS-01 – D-POS-03, **D-FIN-02** | Evidence-based adjustment to decision timing: open-order editing and receipts depend on bill/balance semantics (FIN-005/006), and pricing is locked after payment today (`test_stale_discount_after_payment_is_refused`); FIN-006 is still implemented in DC6. |
| DC4 | Kitchen workflow | KITCHEN-003, KITCHEN-004, KITCHEN-005, KITCHEN-006, KITCHEN-007 | **G4:** D-KIT-01, D-KIT-02 | After DC3 because kitchen notes need POS-006. |
| DC5 | Admin completion | ADMIN-005, ADMIN-006, ADMIN-013, ADMIN-016, ADMIN-017 | — (D-UX-01 for ADMIN-016 is resolved at G2) | ADMIN-006 needs DC1 complete. |
| DC6 | Financial completion | FIN-004, FIN-005, FIN-006, FIN-007, FIN-008, FIN-009, CUST-016 (conditional on D-FIN-03) | **G6:** D-FIN-03, D-FIN-04, D-FIN-05 | D-FIN-01/02 were decided at G2/G3. |
| DC7 | Inventory completion | INV-003, INV-006, INV-007 | **G7:** D-INV-01 | |
| DC8 | Hybrid AI | AI-002, AI-003, AI-004, AI-005, AI-006, AI-007, AI-008, AI-009 | **G8:** D-AI-01 – D-AI-04 | Needs DC1 (Owner/Admin recognition) and reporting data (DC5/6). |
| DC9 | Local organization/branch completion | ORG-004, ORG-005, ORG-006, ORG-007 | **G9:** D-ORG-01 (open product decision); D-ORG-02, D-ORG-03 (open technical decisions — the product direction is already approved) | Builds local foundations only; no HQ synchronization (§C.2). |
| DC10 | Configuration and UX | UX-002, UX-003, UX-005, UX-006, UX-008, UX-009, UX-010, UX-011, UX-012, UX-013, CUST-006, CUST-019 | **G10:** D-CFG-01 – D-CFG-04, D-CUST-02 (unless already resolved at G2) | |
| DC11 | Integration and closure | INT-002, INT-003, INT-004, INT-005, INT-006 | — | Includes §H documentation reconciliation and the §I hand-off (incl. the NFR-001 validation plan). INT-001 is already done; INT-004 extends it. |
| — | (no development milestone) | NFR-001 | D-NFR-01 | Validated in the performance/capacity phase (§I.3), by design; see the entry. |

Every milestone follows the project's existing practice: plan → approval →
implementation with tests → CI on SQLite and MySQL → documentation closure,
and updates this register (§K).

---

## G. Decision register

The register holds four kinds of record. "Options" appear only where the
repository itself documents them.

| Kind | Meaning | IDs |
| --- | --- | --- |
| **Resolved — kept for reference** | Already decided by the product owner. Not to be reopened; recorded so later work applies them | D-AUTH-10 (eligibility policy, 2026-11-14); the nine **G1** decisions approved 2026-11-17 — D-AUTH-01, D-AUTH-02, D-AUTH-04, D-AUTH-05, D-AUTH-06, D-AUTH-07, D-AUTH-09, D-AUTH-11, and the **enforcement direction** of D-AUTH-03; the **product direction** in D-ORG-02 and D-ORG-03 (organization-level shared customer identity; optional shared menu templates with branch control) |
| **Open product decisions** | Business rules only the product owner can set | D-FIN-01 – D-FIN-05, D-CUST-01 – D-CUST-03, D-POS-01 – D-POS-03, D-KIT-01, D-KIT-02, D-UX-01, D-INV-01, D-AI-01, D-AI-03, D-AI-04, D-ORG-01, D-CFG-01 – D-CFG-04, D-SCOPE-01, D-NFR-01 |
| **Open technical implementation decisions** | How to build something whose purpose is settled; proposed at milestone planning and approved with the plan | the precise technical design under D-AUTH-03 (its enforcement direction is approved), D-AUTH-08, D-UX-02, D-AI-02, the open technical parts of D-ORG-02 and D-ORG-03 |
| **Milestone-blocking** | Any of the above marked "Yes" in the *Blocks?* column; listed per gate in §F | — |

### G.1 Workforce authorization (gate G1)

| ID | Question | Why it matters | Options from evidence | Affects | Blocks? |
| --- | --- | --- | --- | --- | --- |
| D-AUTH-01 | **Approved 2026-11-17 by the product owner (G1; kept for reference, not open).** *Question:* Which `users.role` represents an Organization Owner and a Branch Manager, and how do the resolver's `_EXPECTED_*_ROLE` rules change to admit them? *Decision:* Global `users.role` values: `owner` (Organization Owner), `admin` (Organization Admin), `manager` (Branch Manager), `staff` (Staff), `customer` (Customer). The resolver's expected-role rules must recognize Owner and Manager. The membership policy remains authoritative for permissions. Inconsistent or unknown workforce states fail closed. | Today only `admin`/`staff`/`customer` exist; the resolver rejects stored `owner` and `manager` | Recorded as open in `PROJECT_PROGRESS.md` O3.5 "O3.6 dependencies" item 1 | AUTH-006/008/012–016, AI-004, ADMIN-006 | No — resolved 2026-11-17 (G1) |
| D-AUTH-02 | **Approved 2026-11-17 by the product owner (G1; kept for reference, not open).** *Question:* Do membership-role grants **replace** or **add to** compatibility grants? *Decision:* Membership-role grants **replace** compatibility grants; they are not unioned. No broader global-role fallback when membership resolution fails. A Manager must not regain Admin-only permissions such as `refunds.create`. | `permissions_for()` unions them; under a union a Manager whose global role is ADMIN would regain `refunds.create`, contradicting O3.5 | Replace or add (O3.5 item 2) | AUTH-007/008/009 | No — resolved 2026-11-17 (G1) |
| D-AUTH-03 | **Approved 2026-11-17 by the product owner (G1; kept for reference, not open).** *Question:* Where and how R1–R3 (target-aware) and R5 (cap from membership role) are enforced *Decision:* **Approved enforcement direction:** R1–R3 target-aware restrictions are enforced in the service layer and cover all four permissions (`accounts.manage`, `organization.admins.manage`, `organization.members.manage`, `branch.members.manage`); the R5 discount cap comes from the resolved membership role, never `users.role`; routes enforce mapped permissions and services independently protect against route bypass; fail closed if actor, target or organization state cannot be established. **Not yet finalized:** the precise technical design, which remains subject to DC1 implementation planning and approval. | Static permissions cannot express them | O3.5 item 3 names service-level target checks and cap from membership role | AUTH-012/013 | No for the approved direction (resolved 2026-11-17, G1); the technical design is approved with the DC1 implementation plan |
| D-AUTH-04 | **Approved 2026-11-17 by the product owner (G1; kept for reference, not open).** *Question:* HTTP response for `WorkforceContextError` *Decision:* An authenticated workforce user whose context is missing, revoked or inconsistent receives HTTP 403 with the message "Your workplace access could not be verified. Please contact your administrator." API/JSON requests receive a structured 403 response. Internal details are logged securely and sensitive information is never exposed. No fallback to compatibility permissions. Unauthenticated users keep normal authentication behaviour. | An eligible workforce user with a broken context must see something safe and clear | Not specified anywhere | AUTH-010, AUTH-008 | No — resolved 2026-11-17 (G1) |
| D-AUTH-05 | **Approved 2026-11-17 by the product owner (G1; kept for reference, not open).** *Question:* Shadow evaluation (report disagreements) before enforcement? *Decision:* **Yes** — run shadow evaluation before enforcement. Existing authorization remains authoritative during shadow mode; shadow decisions never grant or deny a request; disagreements are recorded securely; the report is reviewed and unexpected disagreements resolved before enforcement. | Lowers the risk of locking out staff | O3.5 item 5 | AUTH-011 | No — resolved 2026-11-17 (G1) |
| D-AUTH-06 | **Approved 2026-11-17 by the product owner (G1; kept for reference, not open).** *Question:* Owner CLI designation, transfer and recovery procedure *Decision:* Designation, transfer and recovery are CLI-only; no web-based ownership transfer or recovery. At most one Owner per organization. Designation requires an existing active, eligible Admin. Transfer is atomic and explicitly confirmed. Previous Owner, new Owner, operator, timestamp and reason are recorded. Recovery requires trusted local-server access and an existing eligible Admin; if no eligible Admin exists, stop and require supervised recovery. Never silently create multiple Owners or bypass eligibility. | R4 is CLI-only; at most one Owner; recovery path unknown | — | AUTH-014/015 | No — resolved 2026-11-17 (G1) |
| D-AUTH-07 | **Approved 2026-11-17 by the product owner (G1; kept for reference, not open).** *Question:* How a Branch Manager is assigned and recognized, and by whom *Decision:* The Organization Owner, or an Organization Admin with `branch.members.manage`, may appoint a Branch Manager, through the authorized workforce-management process, never by direct database role edits. A Manager needs an active organization membership, the Manager membership role and an explicit branch assignment; authority is restricted to the assigned branch. No self-promotion or unauthorized escalation. Appointments, changes and revocations are audited; an authorized Owner/Admin can revoke or change assignments. The global `manager` role identifies the account type; membership and branch assignment determine authority. | Resolver rejects `manager`; no write path exists | — | AUTH-016, ADMIN-006 | No — resolved 2026-11-17 (G1) |
| D-AUTH-08 | Are frozen dataclasses and module constants sufficient once the policy decides access? | `object.__setattr__` and rebinding can alter them in-process | Documented as O3.5 item 7 / known limitation | AUTH-019 | No (can proceed with an explicit trust statement) |
| D-AUTH-09 | **Approved 2026-11-17 by the product owner (G1; kept for reference, not open).** *Question:* Self-target and edge cases: an Admin acting on their own account through target-sensitive permissions; the Owner acting on self; interplay of R2/R3 with the existing last-active-admin and no-self-deactivation rules *Decision:* An Admin cannot use the four target-sensitive permissions to manage their own account or membership. The Owner cannot use them to remove, deactivate, demote or revoke their own Owner authority; ownership transfer remains CLI-only. The existing last-active-Admin and no-self-deactivation safeguards are preserved. R2/R3 never create a self-management exception. | R2 data says "Admin on Admin target" without separating self | Raised in the O3.5 final review | AUTH-012 | No — resolved 2026-11-17 (G1) |
| D-AUTH-10 | **Resolved 2026-11-14 — eligibility policy (kept for reference, not open).** `staff_approved` applies to STAFF only: an active STAFF account is eligible once approved; an active ADMIN is eligible whatever `staff_approved` says (`flask create-admin` creates every admin with it false); an inactive account never is; customers hold no workforce permission. | Enforced today by `AuthContext.is_eligible` (`app/utils/permissions.py`) and pinned by the 108-case `test_permissions_for_ignores_the_policy` | — | AUTH-008 must preserve it | No |
| D-AUTH-11 | **Approved 2026-11-17 by the product owner (G1; kept for reference, not open).** *Question:* Which O3.1 `test_gap_*` service-authorization gaps O3.6 closes, and which (if any) are accepted *Decision:* Close **all 11** existing `test_gap_*` findings in `tests/test_authz_baseline_services.py`; accept **zero** gaps. Replace each gap test with appropriate refusal/security tests; preserve legitimate behaviour for authorized actors; do not weaken financial-ledger, payment or account-safety invariants. | Closing them changes pinned tests on purpose | The 11 findings in `tests/test_authz_baseline_services.py` | AUTH-009 | No — resolved 2026-11-17 (G1) |

### G.2 Financial (gates G2, G3, G6)

| ID | Question | Why it matters | Options from evidence | Affects | Blocks? |
| --- | --- | --- | --- | --- | --- |
| D-FIN-01 | **Post-completion order balance (one order).** May a completed order retain an unpaid balance? If yes: how it is displayed (staff, customer, admin), who may collect it, how the later payment is recorded, and how refunds, corrections and adjustments are reflected. If no: completion requires full settlement. | Completion ignores `amount_settled`; the staff UI hides collection after completion, so a balance can be stranded today. Whatever is chosen, a completed order must never silently lose an outstanding obligation; the ledger stays authoritative (FIN-005) | Retain-and-collect, or require settlement before completion — both consistent with the current schema | FIN-005, CUST-014, CUST-015, POS-010 | Yes |
| D-FIN-02 | Visit/table-level bills and split bills | STATUS known issue: "a product-scope decision, not yet made" | — | FIN-006, POS-005, POS-010 | Yes |
| D-FIN-03 | Can customers pay through the application (needs an online payment method; none exists)? | Scope says "partial-payment support where applicable" | — | CUST-016 | Yes for CUST-016 |
| D-FIN-04 | Who may record corrections/adjustments, with what reasons and limits | Schema supports them; no rules exist | — | FIN-004/009 | Yes |
| D-FIN-05 | **Customer-level outstanding balance (aggregate across orders).** Does a customer-level balance or credit exist? If yes: derived how (computed from per-order ledger state, never stored independently), shown to whom, settled how. | Separate from D-FIN-01: one order's balance vs a customer's total. Most POS orders have no customer attached today (POS-007) | — | FIN-007, CUST-015 (customer total only) | Yes for FIN-007 |

### G.3 Customer, POS, kitchen, UX

| ID | Question | Why it matters | Affects | Blocks? |
| --- | --- | --- | --- | --- |
| D-CUST-01 | Channel for self-service password reset (no email/SMS exists; core must work offline) | Determines whether CUST-002 is buildable | CUST-002 | Yes |
| D-CUST-02 | Must the interface itself be translated to Nepali, and is the language a per-account preference? | `locale.py` says chrome stays English | CUST-006, UX-009 | Yes |
| D-CUST-03 | Which account fields a customer may edit | Username/email uniqueness and audit | CUST-003 | Yes |
| D-POS-01 | Should staff-entered orders be attributable to a registered customer, and how is the customer found? | Orders are owned by the staff account today | POS-007 | Yes |
| D-POS-02 | Receipt contents, numbering and printing (printer type, paper width, any legally required fields — to be supplied by the product owner) | No receipt exists | POS-010, UX-008 | Yes |
| D-POS-03 | Open-order editing rules: allowed statuses, kitchen visibility of changes, re-pricing after discount/payment, stock | Pricing locks after payment today | POS-005 | Yes |
| D-KIT-01 | Order-level or item-level preparation status | Changes the data model | KITCHEN-006 | Yes |
| D-KIT-02 | Form of the kitchen new-order alert | Hardware/environment dependent | KITCHEN-004 | Yes |
| D-UX-01 | Notification channels for customers and admins (in-app only vs external; core must work offline) | No notification mechanism exists | CUST-018, ADMIN-016 | Yes |
| D-UX-02 | Live-update mechanism (the codebase uses meta refresh today) | Affects CUST-013, POS-011, KITCHEN-003/004, INT-003 | those | No (a default can be proposed at milestone planning) |

### G.4 Inventory, AI, organization, configuration, scope, non-functional

| ID | Question | Why it matters | Affects | Blocks? |
| --- | --- | --- | --- | --- |
| D-INV-01 | Ingredient costs and stock valuation in scope? (known issue #36) | Valuation reports need costs | INV-006/007 | Yes for valuation |
| D-AI-01 | What restaurant data may be sent to Gemini (aggregates only? any customer data?) | Data leaves the premises | AI-002/006 | Yes |
| D-AI-02 | How the Gemini API key and provider settings are stored and configured (environment vs admin UI; protection at rest) | Secret handling | AI-002/003 | Yes |
| D-AI-03 | Source of the model price table and the USD→NPR rate, and how they are updated offline | Cost estimates | AI-008 | Yes |
| D-AI-04 | Which Gemini model(s), and any local usage limits per installation (HQ allowances are deferred) | Cost control | AI-002/007 | Yes |
| D-ORG-01 | Do operational tables get a branch id in this campaign (one branch per installation today)? | Migration scope | ORG-005 | Yes |
| D-ORG-02 | **Product direction approved** (not open): organization-level shared customer identity; no unrelated per-branch accounts; the organization owns the identity foundation; branch access and data visibility stay controlled. **Open technical decisions:** schema boundary between organization-owned and branch-local customer data; the organization-scoped customer identifier; synchronization assumptions the local foundation may make for later (deferred) HQ work; enforcement of branch visibility | The foundation must work offline per installation while not foreclosing later HQ synchronization | ORG-006 | Yes (technical parts, at DC9 planning) |
| D-ORG-03 | **Product direction approved** (not open): optional organization-level shared menu categories/templates; branches keep their local menu configuration and availability; no branch can unintentionally overwrite another's local decisions. **Open technical decisions:** which fields a template owns; branch override behaviour and how overrides survive template updates; how templates reach an installation without HQ synchronization | Prevents cross-branch overwrites by construction | ORG-007 | Yes (technical parts, at DC9 planning) |
| D-NFR-01 | Define the capacity targets beyond the approved ≥ 1,000 registered customers: concurrent active customers, concurrent orders, throughput, response-time targets and resource limits, and the reference hardware | Only the registered-customer figure is established; nothing about concurrency is | NFR-001 | Yes for validating NFR-001 (not for DC1–DC11) |
| D-CFG-01 | Is currency configurable or fixed to NPR? | `CURRENCY_SYMBOL` constant | UX-003 | Yes |
| D-CFG-02 | Which menu display settings exist | Undefined | UX-005 | Yes |
| D-CFG-03 | Which operational settings become admin-editable | Undefined | UX-010 | Yes |
| D-CFG-04 | Guided first-run onboarding in the web UI, or scripts only? | Onboarding scope | UX-011 | Yes |
| D-SCOPE-01 | `OrderSource.DELIVERY` is defined (`app/models/order.py`) but used nowhere, and delivery fleet management is excluded; `ONLINE` is the default customer checkout source, without a separate meaning from `TAKEAWAY` in any workflow. Keep `DELIVERY` unused, remove it, or define it? What distinguishes `ONLINE` from `TAKEAWAY`? | Avoids accidental delivery scope and an ambiguous source in reports | — | No |

---

## H. Documentation conflict register

Recorded, not fixed. Corrections belong to INT-005 (or the milestone that
touches the area).

| ID | Source and section | Conflicting statement | More recent / authoritative evidence | Recommended correction | PO decision? |
| --- | --- | --- | --- | --- | --- |
| DOC-01 | `README.md` §11 "Run migrations" (line 285), test section (line 298), status note (line 514) | "should print f3a6d9b2e8c5 (head)"; "**725 tests**"; "v0.9.0 — audited prototype baseline" | Head `9a3e6c1d7b54` (19 revisions); CI `44052109851`: 3314/3282 passed | Update head, test figures (or point to STATUS), and feature/setup text; keep v0.9.0 as release history | No |
| DOC-02 | `docs/STATUS.md` "What does NOT exist" | Lists "admin user management (deactivate, reset, role change) · password change / reset" | The same document's "What exists today" lists them (M4); `tests/test_m4_account_security.py` | Keep only what is truly absent: role change and self-service password reset | No |
| DOC-03 | `docs/STATUS.md` "What exists today", **Size** line | "18 blueprints · 14 model modules / 14 tables · 17 service modules · 51 templates · 32 audit event types" | Counted at HEAD: 20 blueprints, 19 model modules, 24 tables, 22 service modules, 60 templates, 47 audit event types | Recount and date the line | No |
| DOC-04 | `docs/STATUS.md` open known issues (also `PROJECT_PROGRESS.md` known issue #40) | "No partial/split payment ledger … `payments.order_id` is unique, so an order is paid in full in one transaction or not at all; refunds alone can be partial" | Ledger supports multiple partial payments since M7.5.2/M7.5.3 (`record_ledger_payment`; `test_multiple_partial_payments_accumulate_to_exact_settlement`); `payments` is legacy-only | Restate as: per-order partial payments exist; post-completion order balances (D-FIN-01), visit/table and split bills (D-FIN-02) and customer-level balances (D-FIN-05) are undecided | Yes (D-FIN-01, D-FIN-02, D-FIN-05) |
| DOC-05 | `docs/PRODUCTION_READINESS.md` header and R3 | "Last reviewed 2026-10-04"; "11 linear revisions, head `f3a6d9b2e8c5`" | Head `9a3e6c1d7b54`, 19 revisions; several rows already cite later work (S1-B, M7.5) | Update R3 and the review date | No |
| DOC-06 | `docs/DATABASE.md` table inventory | Mentions none of `payment_ledger_entries`, `organization_memberships`, `branch_assignments`, `installation`, `organizations`, `branches`, `account_tokens`, `stock_movements`, `pricing_settings`, `restaurant_profile` | `app/models/` (24 tables) | Add the missing tables and their milestones | No |
| DOC-07 | `docs/ARCHITECTURE.md` title and §"Preferences and the recommendation engine" (line 293) | "Architecture — Milestone 09"; "No LLM, no external API" for the recommendation design | Local Qwen exists (`app/services/local_llm.py`); O1–O3 and the ledger are not described | Mark historical or bring up to date | No |
| DOC-08 | `CHANGELOG.md` `[Unreleased]` | Ends at M6.2; no M7.x, S1, O1–O3 entries; Migration section lists heads up to `c2d5f8a1b3e6` | Git history `75ab4b8` (M7.2) … `fa4249c` (O3.5); head `9a3e6c1d7b54` | Add the missing entries, including migrations and operator actions | No |
| DOC-09 | Code comments: `app/models/payment_ledger.py` module docstring; `app/models/order.py` `amount_settled` comment | "`app/services/payments.py` … is still what `app/routes/staff_orders.py` calls"; legacy orders "keep whatever value" | `app/services/payment_ledger.py` docstring: wired into routes by M7.5.3, legacy writer retired in M7.5.4.7; `app/services/payments.py` no longer exists | Update the comments (code-comment change, in a later milestone) | No |
| DOC-10 | `HANDOFF.md` line 259; `docs/TECHNICAL_HANDOFF.md` lines 3733–3736; `docs/MYSQL_SETUP_HANDOFF.md` lines 1321, 1392, 2551; `docs/PHASE3_PRODUCT_IMPROVEMENTS.md` line 3; `docs/DATABASE_SETUP_GUIDE.md` lines 868–881 | Migration heads `7c4e1a9b52d3`, `2d9f3b20045f`, `f3a6d9b2e8c5` / "11 revisions" | Head `9a3e6c1d7b54` | Mark these as dated records or update the current-state lines; `HANDOFF.md` is a setup guide and should be current | No |
| DOC-11 | `docs/AI.md` §8 and `docs/SECURITY.md` AI section | "There is no API key in the codebase because there is no external service" | True today, but contradicts the approved hybrid AI decision once Gemini lands | Update in DC8 to describe the separate Gemini module, its key handling, and that the Qwen path remains offline (`test_13`) | No (decision already approved) |
| DOC-12 | `docs/PROJECT_PROGRESS.md` historical milestone sections (e.g. M11 "Payments, refunds…": one payment per order; earlier "next milestone" paragraphs) | Statements true when written, now superseded | Later milestones in the same file; STATUS | Add a short note at the top that sections are historical and STATUS is current; do not rewrite history | No |
| DOC-13 | `app/templates/partials/_payment_badge.html` (documented limitation) | A ledger-only order paid then fully refunded reads "Unpaid" | The comment itself calls it a known wording gap | Fix in FIN-008 | No |

---

## I. Deferred work register

Not restaurant features and not counted as development progress. Sources in
brackets.

### I.1 QA and bug fixing
- Checkout idempotency relies on cart clearing; no idempotency key [STATUS known issue #4].
- Logout revokes every session of the account [#26a].
- Test fixture keeps one app context per test (identity can leak between simulated users) [#29].
- `migrations/env.py` uses deprecated `get_engine()` [#13].
- Full downgrade to base fails on MySQL (pre-M10 revisions) [#32].
- Recommendation-engine limits: re-vectorised per request, cold start, coarse matching [#14–18].
- Comprehensive end-to-end and browser testing beyond the test client.

### I.2 Security hardening
- Optional AI stack: 13 known advisories in torch 2.10.0, transformers 4.57.1, accelerate 1.14.0 — report-only, unchanged since M0 [STATUS; CI `44011403083`].
- Audit-log retention job [#8; PRODUCTION_READINESS S9].
- Database privilege separation: live drill never run; pre-M7.3 installations keep DDL grants until `narrow-runtime` [S10].
- CI maintenance: GitHub Actions Node.js 20 deprecation and `ubuntu-latest` image migration notices (CI annotations, run `44011403083`).
- Penetration testing and a security review of the Gemini integration after DC8.

### I.3 Performance and capacity
- **NFR-001 — validate the approved minimum of ≥ 1,000 registered customer
  accounts** with realistic order history, after D-NFR-01 defines the
  concurrency, throughput, response-time and resource targets. Not yet
  measured; no claim is made that it is met [NFR-001; PRODUCTION_READINESS C2].
- Unbounded queries / 200-row caps beyond the product pagination entries (POS-014, ADMIN-017) [C6].
- Capacity otherwise unknown: concurrent users, throughput, resource use [C1, C3–C5].
- Local LLM: synchronous CPU generation, one model copy per worker [#20a–24, #27].

### I.4 Deployment and operations
- Production deployment configuration: WSGI service, reverse proxy, TLS, service management [D-items].
- A deployed Redis for the shared limiter (none exists) [#5].
- Readiness check beyond `/health` liveness [D7]; monitoring and alerting [D9].
- Version endpoint [STATUS "does NOT exist"].

### I.5 Backup and disaster-recovery operationalization
- Unattended scheduled backups, failure alerting, off-machine copies, key escrow, DR runbook [P1–P6].
- Execute `scripts/reconcile_payment_ledger.py` against any real database that took legacy payments [P7].

### I.6 Release management
- Version in code and admin view; CHANGELOG enforcement; upgrade and rollback procedures; release artifact with hash-locked requirements; verified branch protection [R1–R7].

### I.7 Real-world pilot
- Installation on restaurant hardware, admin bootstrap, real menu setup, backup verification, smoke test, staff training [PRODUCTION_READINESS §6, O-items].

### I.8 HQ and commercial platform
- Everything in §C.2. Not started; not part of this campaign.

---

## J. Development completion definition

This development campaign is complete when **all** of the following hold:

1. Every entry in §D has a final disposition: `VERIFIED COMPLETE`, or an
   explicit, product-owner-approved exception recorded against the entry
   (deferred, descoped, or accepted as-is), with the reason.
2. Every decision in §G is resolved or explicitly deferred by the product
   owner, and the affected entries updated.
3. Every approved requirement is implemented with tests that pass in CI on
   SQLite and MySQL 8.0.
4. Customer, staff/POS, kitchen and admin workflows are connected end to end
   (INT-001 extended to the new behaviour; INT-004 green).
5. No in-scope feature is silently omitted: each one in §C.1 maps to at least
   one §D entry with a disposition.
6. Deferred work is recorded in §I and handed over (INT-006).
7. NFR-001 is carried forward explicitly: no milestone introduced an
   unbounded per-customer or per-order query on a page, and its validation
   plan (targets per D-NFR-01, dataset, load test, query plans) is handed to
   the performance phase (§I.3). Measuring it is **not** required to declare
   this campaign complete.
8. This register is up to date with the final statuses.

Comprehensive QA, penetration testing, capacity work, production deployment
and the pilot are **not** required to declare this campaign complete; they
belong to the subsequent phases in §I.

---

## K. Progress reporting rules

- **No overall completion percentage yet.** An aggregate is not calculated
  until (a) the product owner has reviewed this inventory, (b) entries are
  confirmed granular enough, and (c) the product owner approves the weighting
  and counting rules.
- Until then, progress is reported as status counts per section
  (appendix) and per milestone, never as a single percentage.
- A status changes only with evidence: `VERIFIED COMPLETE` needs named
  passing tests and the CI run/commit; downgrades are recorded too.
- Each milestone's documentation closure updates this register in the same
  commit as `docs/STATUS.md` and `docs/PROJECT_PROGRESS.md`.
- Entry IDs are stable: never reuse or renumber; split entries get new IDs and
  the old entry records where it went.

---

## Appendix: status counts

Counted from §D as of v1.0.3 (entries whose body is only a
cross-reference — FIN/INV/UX aliases and ORG-003 — are excluded so nothing
is double counted). Regenerated by script from the entries themselves, not
by hand.

| Section | `VERIFIED COMPLETE` | `IMPLEMENTED, NOT VERIFIED` | `PARTIALLY IMPLEMENTED` | `APPROVED, NOT STARTED` | `NOT DECIDED` | `BLOCKED` | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AUTH | 5 | 0 | 1 | 5 | 1 | 7 | 19 |
| CUST | 8 | 1 | 5 | 2 | 4 | 0 | 20 |
| POS | 8 | 0 | 1 | 4 | 1 | 0 | 14 |
| KITCHEN | 2 | 2 | 0 | 1 | 1 | 1 | 7 |
| ADMIN | 12 | 0 | 2 | 1 | 1 | 1 | 17 |
| FIN | 1 | 0 | 3 | 0 | 3 | 0 | 7 |
| INV | 4 | 1 | 0 | 1 | 1 | 0 | 7 |
| AI | 1 | 0 | 0 | 6 | 1 | 1 | 9 |
| ORG | 2 | 0 | 0 | 3 | 1 | 0 | 6 |
| UX | 0 | 1 | 3 | 2 | 3 | 1 | 10 |
| INT | 1 | 0 | 0 | 4 | 0 | 1 | 6 |
| NFR | 0 | 0 | 0 | 1 | 0 | 0 | 1 |
| **All** | **44** | **5** | **15** | **30** | **17** | **12** | **123** |

130 entries in §D; 7 are cross-reference aliases not counted (FIN-002, FIN-003, INV-001, ORG-003, UX-001, UX-004, UX-007); 123 counted. These counts are a snapshot for review, not a progress measure (§K).

**Changes in the v1.0 correction pass:** NFR-001 added (`APPROVED, NOT STARTED`); ADMIN-014 reclassified `IMPLEMENTED, NOT VERIFIED` → `VERIFIED COMPLETE` (content test found and inspected); ORG-006 and ORG-007 reclassified `NOT DECIDED` → `APPROVED, NOT STARTED` (product direction approved; technical decisions D-ORG-02/03 remain open). Previous totals: 122 counted — 43 / 6 / 15 / 22 / 24 / 12.

**Changes in v1.0.3:** AUTH-006, AUTH-007, AUTH-010, AUTH-011 and AUTH-015 reclassified `NOT DECIDED` → `APPROVED, NOT STARTED` (their G1 decisions were approved 2026-11-17). Totals before v1.0.3: 123 counted — 44 / 5 / 15 / 25 / 22 / 12.
