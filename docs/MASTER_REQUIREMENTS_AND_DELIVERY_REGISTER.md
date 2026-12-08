# Quick Junction — Master Requirements & Delivery Register (MRDR)

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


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

The O3.1–O3.5 foundations are complete and verified, and **since DC1 they
are what authorizes every workforce request**: routes gate on a permission
from the account's organization membership (`permission_required` →
`app/services/access.py`), services re-check the same permission, and the
target-aware restrictions are enforced. `require_role` remains only for
`customer_required`. See `docs/SECURITY.md` §4.2–§4.4. The DC1 work below is
implemented in the working tree and **not yet committed or CI-verified**.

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
- **Status:** `VERIFIED COMPLETE` (the foundation; **used by every workforce route since DC1** — AUTH-008)
- **Behaviour:** none user-visible. **27** permission identifiers
  (**9** organization-scoped, 18 branch-scoped) — 26/8 until DC8 added the
  organization-scoped `ai.use` (AI-004); counted from
  `app/utils/permissions.py` on 2026-11-20 — immutable `AuthContext`,
  `permissions_for()`, `has_permission()`, `require_permission()`,
  `@permission_required`, and `COMPATIBILITY_GRANTS` (STAFF 10, ADMIN 24,
  CUSTOMER 0) mirroring today's role checks.
- **Implementation:** `app/utils/permissions.py` (commit `f477f1a`).
- **Verification:** `tests/test_permissions.py` (548 cases incl. the
  54-route compatibility mapping); CI `43450199986`.
- **Evidence:** E1 · E2 · E4 (CI `44052109851` @ `a517260`).
- **Acceptance:** met for the foundation. **Milestone:** done.
- **Open / constraints:** resolved. `permissions_for()` no longer unions the
  two: AUTH-007 replaced the compatibility grants with membership-role grants
  (D-AUTH-02). `COMPATIBILITY_GRANTS` remains in the module as the O3.1
  baseline evidence AUTH-008 needs, read by no decision.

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
- **Status:** `VERIFIED COMPLETE` (**called by every workforce request since DC1** — AUTH-008/009)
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
- **Open / constraints:** resolved. The resolver recognizes all four
  workforce roles (AUTH-006) and `WorkforceContextError` has its approved
  HTTP answer (AUTH-010).

#### AUTH-005 — Workforce permission policy (O3.5)
- **Status:** `VERIFIED COMPLETE` (the authoritative policy; **enforced since DC1** through the runtime grant maps — AUTH-007/008)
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
  immutability, not a security boundary (D-AUTH-08, AUTH-019); the explicit
  trust statement that decision allows is `docs/SECURITY.md` §4.3.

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
- **Status:** `IMPLEMENTED, NOT COMMITTED` — membership-based resolution complete; awaiting product-owner review. SQLite only; **MySQL not verified.**
- **Behaviour:** none directly; determines every runtime authorization answer.
  No user-visible change: nothing authorizes through this layer yet.
- **Implementation:** `app/utils/permissions.py` — `permissions_for()` answers
  from the account's membership role alone: the organization role when it
  holds one, otherwise the branch role (with the branch it is held at),
  otherwise **nothing**. No union of the two, no union with
  `COMPATIBILITY_GRANTS`, no `users.role` fallback (D-AUTH-02); an explicit
  customer guard ahead of either role (D-AUTH-10); `ORGANIZATION_ROLE_GRANTS`
  / `BRANCH_ROLE_GRANTS` populated from the approved O3.5 policy as a
  **mirror** (Option A, approved 2026-11-19 — the policy module imports this
  one, so the dependency cannot be reversed, and the policy's import-time
  validation must not reach application startup); `GrantDefinitionError` and
  `_validate_grants()` refuse an incomplete map or a branch role carrying
  organization-scoped authority at import. `COMPATIBILITY_GRANTS` kept as
  reference evidence only. **No migration; no route, service, decorator,
  model or payment-ledger change.** Docstring-only touch to
  `app/utils/role_matrix.py` (two passages AUTH-007 falsified; no policy data,
  validation or logic).
- **Verification:** `tests/test_permission_resolution.py` (new, 305) — the
  acceptance matrix (4 membership roles × every permission, checked in both
  directions so it cannot pass by granting nothing — 104 cases at 26
  permissions, **108 since `ai.use` made it 27**; the per-role split is now
  Owner 27/0, Admin 26/1, Manager 14/13, Staff 10/17),
  bidirectional policy↔runtime parity and completeness per role, the 45
  no-union context shapes, legacy global-role conflicts, organization vs
  branch scope (18 branch-scoped × 2), eligibility (16 cases), the resolved
  path end to end (revoked / missing membership, missing / wrong-branch
  assignment, inactive, customer), unknown identifiers against an Owner
  context, and the enforcement-off AST check. Re-pointed with explicit
  before/after rationale: `tests/test_role_matrix.py` (the 180-case context
  matrix, now `test_permissions_for_answers_from_the_policy`; the empty-map
  test; the R1–R3 metadata tests; the resolver-side grant test; the reader
  allowlist split into "may import" / "may mention"),
  `tests/test_permissions.py` (13 re-points), `tests/test_membership_roles.py`
  (2), `tests/test_authz_shadow.py` (1). The fresh-interpreter policy-import
  inertness probe is **unchanged and still passes**. No test deleted.
- **Acceptance (D-AUTH-02):** met — membership grants replace compatibility
  grants and are never unioned; no global-role fallback; the MRDR's named
  criterion (a test proving no role holds a permission its O3.5 policy denies)
  is the 104-case matrix; `refunds.create` is unreachable for a Manager under
  every global role.
- **Depends on:** D-AUTH-02. **Milestone:** DC1 (G1).
- **Open / constraints:** **resolution is not enforcement.** No route and no
  service reads `permissions_for()` / `has_permission()` / either grant map —
  pinned by AST over every production module — so this milestone changed no
  response. `require_role` on `users.role` is still the only authoritative
  gate (AUTH-008), services still check `actor.role` themselves (AUTH-009),
  R1–R3 are still metadata (AUTH-012) and the R5 cap still reads `users.role`
  (AUTH-013). Measured effect on a **resolved** context: Branch Staff
  unchanged (10), Organization Admin +`organization.view` (24→25, mapped to no
  route or service), Owner 0→26, Branch Manager 0→14, Customer 0. A
  **membership-blind** context now holds nothing where it held its global
  role's grants; the only helper affected, `@permission_required`, guards no
  route and is re-pointed at the resolver by AUTH-008. The D-AUTH-08 trust
  statement this milestone required is recorded in `docs/SECURITY.md` §4.3;
  AUTH-019 remains open and non-blocking.

#### AUTH-008 — Runtime permission enforcement on routes
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** every workforce route authorizes through the resolved,
  membership-aware context and the approved policy instead of `users.role`.
  Access for today's ADMIN and STAFF is unchanged (the O3.1 route baseline
  passes with every expectation it had, except the deliberate ones listed in
  AUTH-009/AUTH-012); Owner and Manager now reach exactly their O3.5 policy.
- **Implementation:** `app/utils/permissions.py::permission_required` now
  authorizes through `app/services/access.py` (`authorize`, resolved context,
  memoised per request); all **41 workforce view functions / 55 (rule,
  method) pairs** carry `@permission_required(<their mapped permission>)`;
  `require_role` remains only for `customer_required`.
  `app/routes/account.py` chooses the dashboard from the resolved permissions
  (it raised HTTP 500 for Owner and Manager before);
  `app/routes/auth.py` portals admit MANAGER (staff) and OWNER (admin);
  `app/services/orders.py::CANCELLATION_ACTOR_FOR_ROLE` covers every role.
- **Verification:** `tests/test_authz_baseline_routes.py` (809 cases, the
  O3.1 matrix, passing under enforcement),
  `tests/test_permission_resolution.py` (every workforce pair gated by
  exactly its mapped permission; no route gated on `users.role`, by AST),
  `tests/test_service_authorization.py` (Owner/Manager route matrix, the
  dashboard, the portals), `tests/test_permissions.py` (the decorator answers
  exactly as `require_role` did for every account class).
- **Acceptance:** met — each workforce pair is enforced through its mapped
  permission; the allowed roles equal the O3.5 policy for that permission;
  the 36 customer/public/shared pairs keep their behaviour exactly; no route
  reads a role, organization or branch from request data.
- **Depends on:** AUTH-006, AUTH-007, AUTH-010, AUTH-011 — all met.
- **Milestone:** DC1.
- **Open / constraints:** the shadow disagreement log's review is the product
  owner's step (D-AUTH-05) and is not a code dependency any more.
#### AUTH-009 — Service-level authorization for the O3.1 gap findings
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** services refuse unauthorized actors even when a route is
  bypassed.
- **Implementation:** `app/services/access.py` is the single entry point
  (`authorize`, `authorize_actor`, `authorize_target`). Every
  state-changing workforce service calls it: `payment_ledger` (record,
  refund), `pricing` (settings, discounts), `orders` (staff entry, status,
  and the shared `checkout` core), `inventory` (movements, ingredients,
  recipes), `menu` (availability, categories, items), `tables`,
  `reservations`, `restaurant`, `accounts`, `organization`. Five services
  that took no actor now take one; `accounts.set_staff_approval` is new and
  the `/admin/staff` route calls it instead of writing `staff_approved`
  itself. `actor=None` means *system* and is accepted only outside an HTTP
  request (CLI, seeds, migrations).
- **Verification:** `tests/test_authz_baseline_services.py` — all 11
  `test_gap_*` findings replaced by `test_closed_*` refusal tests, each
  naming the gap it replaces; `tests/test_service_authorization.py` re-proves
  every closure from the attacker's side, Owner and Manager included.
- **Acceptance:** met — all 11 gaps closed, **zero** accepted (D-AUTH-11);
  no financial-ledger, payment or account-safety invariant weakened.
- **Depends on:** AUTH-007, D-AUTH-11 — met. **Milestone:** DC1.
#### AUTH-010 — HTTP handling of `WorkforceContextError`
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** an authenticated workforce user whose organization context
  is missing, revoked or inconsistent receives HTTP 403 with exactly
  "Your workplace access could not be verified. Please contact your
  administrator." — an HTML page or, for JSON callers, a structured body
  with `code: "workplace_access_unverified"`. The resolver's reason code and
  the account id go to the application log only. Anonymous users keep normal
  authentication behaviour.
- **Implementation:** `app/utils/errors.py` (application error handlers for
  `WorkforceContextError` and `PermissionDenied`),
  `app/templates/errors/workplace_access.html`.
- **Verification:** `tests/test_service_authorization.py` (HTML page, JSON
  body, the reason never disclosed, the operator log line, anonymous
  behaviour), `tests/test_authz_baseline_services.py`
  (`test_membership_revocation_ends_workforce_access`).
- **Acceptance:** met per D-AUTH-04; no fallback to compatibility
  permissions. **Depends on:** D-AUTH-04. **Milestone:** DC1.
#### AUTH-011 — Shadow evaluation before enforcement
- **Status:** `VERIFIED COMPLETE` for the shadow stage itself (implemented in
  commit `e472ef0`, CI-verified at that commit); **superseded by AUTH-008**,
  which made the policy answer authoritative. The MRDR previously recorded
  this entry as `APPROVED, NOT STARTED` while the code was already live — a
  documentation lag, corrected here.
- **Behaviour:** none user-visible. Shadow evaluation ran before enforcement
  (D-AUTH-05): it computed policy-based decisions alongside the authoritative
  check, never granted or denied, and recorded disagreements for review.
- **Implementation:** `app/services/authz_shadow.py`, hooked once in
  `app/utils/authorization.py::require_role` (`_shadow_check`). Since
  AUTH-008 workforce routes use `permission_required` and do not shadow;
  the evaluator, its route map and its recorder remain and are tested
  directly, and every row already written is preserved.
- **Verification:** `tests/test_authz_shadow.py` (77).
- **Acceptance:** met. **Depends on:** D-AUTH-05. **Milestone:** DC1.
#### AUTH-012 — Target-aware enforcement of R1–R3
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** an Admin cannot reset, deactivate, revoke, re-role or
  otherwise act on the Owner; Admins manage other Admins only while no Owner
  exists; once an Owner exists only the Owner manages Admin targets — through
  all four target-sensitive permissions. Nobody manages their own account
  through them, and the Owner cannot revoke their own Owner authority.
- **Implementation:** `app/services/access.py::authorize_target`
  (`TargetRefused` names the rule: `self`, `R1_admin_cannot_act_on_owner`,
  `R3_only_owner_manages_admins`), wired into `app/services/accounts.py`,
  `app/services/organization.py` and `app/services/workforce.py`. A target
  counts as Owner or Admin by **either** its global role or a stored
  membership role (fails closed in the target's favour); "an Owner exists"
  means an active owner membership on an active account.
- **Verification:** `tests/test_service_authorization.py` (R1, R2, R3, the
  self rules, the deactivated-Owner case, Admin-on-Staff/Manager still
  allowed), `tests/test_workforce_roles.py` (the same rules over role
  changes), `tests/test_authz_baseline_services.py` (the two O3 Task 1
  findings, now R2 while no Owner exists and refused once one does).
- **Acceptance:** met — refusal tests for every (actor, target, permission,
  owner-exists) combination in R1–R3, over all four permissions.
- **Depends on:** AUTH-006, AUTH-008, D-AUTH-03, D-AUTH-09. **Milestone:** DC1.
#### AUTH-013 — Enforcement of R5 (Branch Manager discount cap = staff cap)
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** a Branch Manager's discounts are capped at the staff cap.
- **Implementation:** `app/services/pricing.py::discount_cap_for(context)` —
  the cap comes from the **resolved membership role**: organization roles
  (Owner, Admin) up to 100 %, every branch role to the staff cap in
  `pricing_settings`. `users.role` is no longer read for the cap.
- **Verification:** `tests/test_service_authorization.py` (Manager held to
  the staff cap, Owner and Admin to 100 %, and an ADMIN-global account whose
  membership says Manager is unresolvable rather than capped),
  `tests/test_authz_baseline_services.py::test_discount_service_checks_the_permission_and_the_cap`.
- **Acceptance:** met — cap chosen from the resolved role, tests per role.
- **Depends on:** AUTH-006, AUTH-008. **Milestone:** DC1.
#### AUTH-014 — Owner designation and transfer (R4, CLI-only)
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** an operator designates the Owner and transfers ownership
  from the command line only; no web workflow.
- **Implementation:** `app/services/ownership.py` (`designate_owner`,
  `transfer_ownership`, `current_owner`, `eligible_admins`) and
  `flask owner show|designate|transfer` in `app/cli.py`. At most one Owner
  per organization (the service checks, and migration `6c2d9e4f7a13`'s slot
  index enforces it regardless); only an active, eligible Admin whose
  membership resolves may become Owner; transfer is atomic, requires the new
  Owner's username typed again, and demotes the previous Owner to Admin in
  the same transaction; previous Owner, new Owner, operator, timestamp and
  reason are recorded in one audit row (`owner_designated`,
  `owner_transferred`).
- **Verification:** `tests/test_ownership.py` (16), including a test that no
  route module reaches the ownership service.
- **Acceptance:** met per D-AUTH-06; audited; at most one Owner.
- **Depends on:** AUTH-006, D-AUTH-06. **Milestone:** DC1.
#### AUTH-015 — Owner recovery
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** when the Owner account is lost or deactivated, an operator
  moves Owner authority to an existing eligible Admin from the command line
  (`flask owner recover`), whatever the current Owner's state; the former
  Owner is demoted to Admin. **If no eligible Admin exists it stops** and
  says supervised recovery is required — it never creates an account and
  never bypasses eligibility.
- **Implementation:** `app/services/ownership.py::recover_ownership`;
  audit event `owner_recovered` with the same five recorded facts.
- **Verification:** `tests/test_ownership.py` (recovery from a deactivated
  Owner; the no-eligible-Admin stop).
- **Acceptance:** met per D-AUTH-06. **Depends on:** D-AUTH-06. **Milestone:** DC1.
#### AUTH-016 — Branch Manager assignment and recognition
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** an authorized Owner or Organization Admin makes a staff
  member a Branch Manager (or moves them back), and the manager then holds
  the O3.5 manager permissions.
- **Implementation:** `app/services/workforce.py::change_role` — one
  transaction moves `users.role`, the membership's organization role and
  every assignment's branch role together, by the same rule account creation
  uses, so the account always resolves afterwards; one
  `workforce_role_changed` audit row (migration `7d3e1f5a9c20`). Authorized
  by `branch.members.manage` (Staff ↔ Manager) or
  `organization.admins.manage` (to or from Admin), with the AUTH-012 target
  rules. The Owner role is never assignable here (AUTH-014).
- **Verification:** `tests/test_workforce_roles.py` (26).
- **Acceptance:** met per D-AUTH-07 — membership plus explicit branch
  assignment determine authority; no self-promotion; audited.
- **Depends on:** AUTH-006, AUTH-008, D-AUTH-07. **Milestone:** DC1.
#### AUTH-017 — Workforce management UI (memberships and branch assignments)
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** an authorized admin views accounts and changes a workforce
  member's role from the web interface; memberships and branch assignments
  are managed by the audited services behind it.
- **Implementation:** `POST /admin/accounts/<id>/role`
  (`app/routes/admin_accounts.py`) and the role selector in
  `app/templates/admin/accounts.html`, over
  `app/services/workforce.py::change_role`; the existing O2 services
  (`add_member`, `assign_branch`, revoke/reinstate) now authorize their actor
  and their target (AUTH-009/012).
- **Verification:** `tests/test_workforce_roles.py` (the page offers exactly
  the assignable roles, never Owner, never for your own account; the route is
  gated; a refused change writes nothing),
  `tests/test_authz_baseline_routes.py` (the new route in the O3.1 matrix).
- **Acceptance:** met for role management. **Open / constraints:** a
  dedicated membership/assignment management screen is not built; the
  services and the role selector cover the approved workflow.
- **Depends on:** AUTH-008, AUTH-012. **Milestone:** DC1.
#### AUTH-018 — Branch-scoped authorization
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** branch-scoped permissions apply to the branch the actor is
  assigned to.
- **Implementation:** `app/utils/permissions.py::permissions_for` refuses a
  branch-scoped permission when the context carries no branch, and
  `app/services/auth_context.py` refuses an assignment to any branch but
  this installation's (`wrong_branch`). One installation = one organization
  + one branch (O1), so every branch-scoped check is "this branch"; no
  operational table carries a branch id (that is ORG-005, undecided).
- **Verification:** `tests/test_permission_resolution.py` (18 branch-scoped
  permissions × branch present/absent; branch roles never hold
  organization-scoped permissions), `tests/test_auth_context.py`
  (`wrong_branch`).
- **Acceptance:** met in the local single-branch form. **Depends on:**
  AUTH-008. **Milestone:** DC1.
#### AUTH-019 — Policy representation once it decides access
- **Status:** `NOT DECIDED` (D-AUTH-08 open, non-blocking) — proceeding
  under the explicit trust statement in `docs/SECURITY.md` §4.3, as that
  decision allows.
- **Behaviour:** none; whether frozen dataclasses and module constants remain
  adequate now that runtime authorization depends on them.
- **Depends on:** D-AUTH-08. **Milestone:** DC1.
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
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** a customer views and edits their own account details at
  `/account/profile` — username and email.
- **Implementation:** `app/services/accounts.py::update_own_profile`,
  `GET/POST /account/profile` (`app/routes/account.py`), `ProfileForm`,
  `app/templates/account/profile.html`. The **signed-in account is the only
  subject** — no user id, role or status is read from the request — and the
  same username pattern, email syntax and uniqueness rules registration uses
  apply, with the account's own current values excluded from the duplicate
  check. Audited old → new (`customer_profile_changed`, migration
  `7d3e1f5a9c20`); the unique indexes remain the backstop against a race.
- **Verification:** `tests/test_customer_experience.py` (8 for this entry,
  incl. a posted `role` being ignored and an unchanged save being a no-op).
- **Acceptance:** met — fields per D-CUST-03 as the schema supports them
  (username, email); uniqueness as registration; audited; cannot change role.
- **Open / constraints:** a per-account **language** preference is UX-009 and
  stays undecided (`users` has no locale column; the switcher is per
  session). **Milestone:** DC2.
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
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.** (was `IMPLEMENTED, NOT VERIFIED` for lack of a test)
- **Behaviour:** a search box on `/menu` filters the dishes on the page by
  name, category, cuisine and diet (client-side, instant).
- **Implementation:** `app/templates/menu/index.html` (`#menu-search`,
  `data-filter`, `data-filter-text`, `#menu-no-match`). The same box is now
  also the server-side search's input (CUST-008), so it works with and
  without JavaScript.
- **Verification:** `tests/test_customer_experience.py::test_the_in_page_filter_hooks_are_still_there`
  (the hooks and the empty-state target), plus the CUST-008 tests for the
  no-JavaScript path.
- **Acceptance:** met. **Milestone:** DC2.
#### CUST-008 — Server-side search and attribute filters
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** search and filter the menu by dietary type, spice level and
  cuisine, **without JavaScript** and in both languages.
- **Implementation:** `app/services/menu.py` — `parse_menu_filters`
  (allow-listed enum values; unknown values dropped, never queried, never
  echoed back) and `list_public_menu_items(category_id, filters)`, which
  always starts from `public_menu_query()` so no filter can widen what is
  public. The search matches item and category names and descriptions **and
  their translation rows** (CUST-005), with `%` and `_` escaped so a
  shopper's characters are literal. `/menu` is a plain GET form that
  re-renders only the filters actually applied; the empty state distinguishes
  "no dish matches" from "nothing available".
- **Verification:** `tests/test_customer_experience.py` (16 for this entry,
  incl. wildcard escaping, an unknown value being dropped, a sold-out item
  never appearing, and the controls keeping applied values).
- **Acceptance:** met. **Milestone:** DC2.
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
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** add/update/remove/clear items; quantities bounded; **the
  cart survives signing in**.
- **Exists (verified):** `app/routes/cart.py`, `app/services/cart.py`;
  `tests/test_orders.py` tests 1–10, 26.
- **Implementation (DC2):** `app/utils/cart.py::merge_carts` and the carry in
  `app/utils/authorization.py::login_user` — the cart is preserved across the
  session reset exactly as the locale is, then re-bounded
  (`MAX_QUANTITY_PER_ITEM`, `MAX_DISTINCT_ITEMS`). Per item the larger
  quantity wins, never the sum. The cart carries only ids and quantities,
  re-resolved against the live menu on every read, so it grants nothing and
  a sold-out line still cannot reach checkout.
- **Verification:** `tests/test_customer_experience.py` (8 for this entry).
- **Acceptance:** met — an anonymous cart survives sign-in; the merge rule is
  stated above. Closes STATUS known issue #3. **Milestone:** DC2.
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
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** the customer's order page updates as the kitchen and staff
  move the order on.
- **Implementation:** `app/templates/orders/detail.html` refreshes every 30 s
  **while the order is still active**, and stops at `completed`/`cancelled`
  so a finished page does not keep polling. The same lightweight mechanism
  the kitchen board uses (D-UX-02, approved 2026-11-19: no new
  infrastructure, works with no JavaScript).
- **Verification:** `tests/test_customer_experience.py` (an active order
  refreshes; a completed and a cancelled one do not).
- **Acceptance:** met. **Milestone:** DC2.
#### CUST-014 — Customer payment history
- **Status:** `DELIVERED` (DC12)
- **Behaviour:** a customer sees what they paid and what was refunded.
- **Implementation:** `app/templates/orders/detail.html` lists the order's
  ledger payment **and refund** entries (the refund listing landed with
  FIN-005/DC6; the entry below recorded it as missing after it existed).
  The cross-order view is new in DC12:
  `app/services/payment_ledger.py::payment_history_for_user` and
  `GET /orders/payments` (`app/routes/orders.py`,
  `app/templates/orders/payments.html`), reachable from the top navigation
  and from the orders page.
- **Deliberate limits:** ownership is enforced inside the query, joined
  through the order, as `get_order_for_user` does it; **payments and refunds
  only**, because adjustments and corrections (FIN-004) are staff-side
  bookkeeping, not a customer-facing fact; and **no customer-level total**,
  which is FIN-007 and depends on the undecided **D-FIN-05**.
- **Verification:** `tests/test_customer_payment_history.py` (8) — the
  listing, the ownership boundary, the exclusion of FIN-004 entries, the
  absence of any aggregate, paging, the empty state and the signed-out case.
- **Depends on:** FIN-005 for balance semantics (approved, D-FIN-01).
  **Milestone:** DC2, completed DC12.

#### CUST-015 — Outstanding balance visibility
- **Status:** `VERIFIED COMPLETE` (corrected in DC12 — the entry below was
  stale: the work landed with FIN-005/DC6 once D-FIN-01 was approved)
- **Behaviour:** a customer sees how much of an order remains unpaid.
- **Implementation:** `app/templates/orders/detail.html` shows "Paid so far"
  and "Still to pay" from `order.total - order.amount_settled` — the same
  ledger-derived figure the staff page uses (FIN-008) — and names the
  balance on a completed order with "settle with our staff";
  `app/templates/partials/_payment_badge.html` carries the badge. This entry
  covers the **per-order** balance; a customer-level total (FIN-007) is
  shown only if **D-FIN-05** approves one, and deliberately appears nowhere
  today, including on the new payment-history page (CUST-014).
- **Verification:** `tests/test_order_balances.py` (12), which asserts the
  four interfaces agree; `tests/test_customer_payment_history.py` asserts no
  aggregate balance leaked onto the cross-order view.
- **Depends on:** D-FIN-01 (approved 2026-11-19). **Milestone:** DC2,
  corrected DC12.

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
- **Status:** `DELIVERED; RENDERED IN A BROWSER (DC15), DEVICE CHECK OUTSTANDING` (DC10, DC15)
- **Behaviour:** every customer page is usable on a phone and on a desktop.
- **Exists (verified earlier):** the M6.1 design system and M6.2 mobile
  layouts for cart, checkout and order history —
  `tests/test_m6_design.py`, `tests/test_m6_2_responsive.py`.
- **What DC10 added:** the audit of the pages that were outstanding — the
  menu, menu detail, reservations and the booking form, the account pages,
  preferences, orders, the cart and recommendations — each fetched and
  checked against the same structural standard as the staff and admin
  interfaces (the responsive shell, the viewport, a reflowing layout, and
  no table able to overflow). The sweep covers every template, so these
  pages cannot regress silently and a new customer page is audited without
  anybody adding it to a list.
- **What DC15 added:** the customer journey was driven in Chrome on
  2026-11-21 — sign in, menu, add to cart, cart, checkout, **order #1
  placed**, order detail — with a clean console on every page. Nothing was
  wrong with it; the defect that pass found was on an admin page (UX-012,
  known issue #53).
- **Outstanding, and not claimed:** no customer page has been laid out at
  390 px or 768 px. The browser pass ran at the only viewport available to
  it, 1265 x 575 CSS px (`docs/TECHNICAL_RISKS.md` section 6), and the
  check on a real phone stands.
- **Verification:** `tests/test_responsive_and_empty_states.py`.
  **Milestone:** DC10, DC15.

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
- **Status:** `DELIVERED` (DC3)
- **Behaviour:** staff add, remove or re-quantify lines on an open order; the
  order is re-priced server-side and the kitchen sees that it changed.
- **Implementation:** `app/services/orders.py` — `can_edit_items`,
  `add_order_item`, `remove_order_item`, `change_item_quantity`, `_reprice`;
  routes in `app/routes/staff_orders.py`; UI in `staff/order_detail.html`.
  New column `orders.items_changed_at` (migration `8e4f2a6b1d37`).
- **Rules applied (D-POS-03 was never specified — these are the assumptions,
  derived from existing invariants, and need product-owner confirmation):**
  1. *Statuses:* PENDING, CONFIRMED and PREPARING only. READY means the food
     is plated; COMPLETED and CANCELLED are final.
  2. *Money:* refused once `amount_settled > 0` ("Refund the payment
     first") — editing a part-paid bill would silently change what someone
     already paid against.
  3. *Discounts:* refused once `discount_amount > 0` ("Remove the discount
     first"), because a discount was authorised against a specific subtotal
     (R5, FIN-002).
  4. *Re-pricing:* subtotal, tax and total are recomputed from the order's
     **own snapshotted `tax_rate`**, never today's setting, so an edit cannot
     retroactively re-tax an order.
  5. *Last line:* an order must keep at least one item; emptying it is a
     cancellation, which has its own route, reason and audit.
  6. *Stock:* untouched. INV-004 deducts once at completion, from whatever
     lines the order has then — asserted directly in
     `tests/test_pos_workflow.py`.
  7. *Kitchen:* `items_changed_at` drives an "Items changed" flag on the
     board (KITCHEN-005), because the cook may have started already.
- **Audit:** `order_items_changed` with the action, the item and the new
  total.
- **Verification:** `tests/test_pos_workflow.py` (57 cases in the module),
  including each refusal, the re-pricing arithmetic, the last-line rule and
  the stock assertion. **Milestone:** DC3.

#### POS-006 — Order notes and special instructions
- **Status:** `DELIVERED` (DC3)
- **Behaviour:** a note on the whole order and a note on any line, entered by
  staff, shown on the staff order page and on the kitchen ticket.
- **Implementation:** `orders.notes` (500) and `order_items.notes` (255),
  migration `8e4f2a6b1d37`; `set_order_notes` / `set_item_notes` in
  `app/services/orders.py`; routes in `app/routes/staff_orders.py`; shown in
  `staff/order_detail.html`, `kitchen/board.html` and on the receipt.
- **Scope decided here:** staff-entered only. A customer-entered note would
  need a decision about who may change it and whether the kitchen should
  trust it, and CUST-018 (customer notifications) is undecided, so the
  customer path is deliberately not built.
- **Rules:** trimmed; an empty note clears it; bounded at 500/255 with a
  refusal message naming the limit; refused once the order is COMPLETED or
  CANCELLED ("cannot be annotated"); no-op writes are not audited.
- **Safety:** Jinja autoescaping only, no `|safe` — asserted on both the
  staff page and the kitchen board.
- **Audit:** `order_notes_changed` with the scope (order or item).
- **Verification:** `tests/test_pos_workflow.py`,
  `tests/test_kitchen_display.py`. Closes STATUS known issue #37.
  **Milestone:** DC3.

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
- **Status:** `DELIVERED` (DC3; numbering and paper width DC13)
- **Behaviour:** a printable bill for one order, reprintable at any time, on
  either a 58 mm or an 80 mm thermal roll.
- **Implementation:** `GET /staff/orders/<id>/receipt` (`ORDERS_VIEW`) →
  `app/templates/staff/receipt.html`, a standalone page with a scoped
  `@media print` block, plus `app/static/js/receipt.js`.
- **Contents:** restaurant name and contact from the
  profile; order number, placed-at, type and table; printed-at; each line
  with its **snapshot** name, unit price, quantity, line total and note;
  subtotal, discount (with reason), tax at the order's own rate, total; then
  every ledger entry — payments, refunds and corrections — the settled total
  and any balance due.
- **Numbering — owner-approved, D-POS-02, 2026-11-20:** the order id **is**
  the bill number, printed as `Bill / order #<id>`. There is deliberately
  **no separate invoice sequence and no gapless numbering**, so nothing
  allocates a number, a reprint prints the same number, and the paper can
  never disagree with the database. The owner was told before deciding that
  retrofitting a gapless series after real bills exist means deciding
  retrospectively what number those bills carried; the decision stands.
- **Paper width — owner-approved, D-POS-02, 2026-11-20:** both thermal roll
  sizes, **58 mm and 80 mm**, selected per installation at
  `/admin/settings/restaurant` and stored on
  `restaurant_profile.receipt_paper_width` (migration `c3a9e5d17f64`,
  `NOT NULL`, server default `80mm` — the layout the bill already had, so no
  existing installation changes). `app/services/receipt.py` holds the two
  layouts; the receipt's `@page` box is sized to the roll's **printable**
  width (58 → 48 mm, 80 → 72 mm) because a thermal head cannot reach the
  edge of the roll and the right-hand column is every money value on the
  bill. `?paper=58mm` / `?paper=80mm` previews the other roll and **writes
  nothing**; an unrecognised value falls back to the configured width rather
  than failing the page. Both layouts carry the same information — nothing
  is dropped to make the narrow roll fit — and the narrow layout steps the
  type down while keeping the totals largest and above a legibility floor.
- **Legally required fields — still unresolved, and the pilot blocker.**
  The owner has **not** established which tax identification or other
  statutory fields apply. Nothing is assumed: no PAN/VAT or other identifier
  field was added, because adding one would imply a decision nobody has
  made, and **no claim is made that this receipt is legally compliant**. It
  requires verification with an appropriate Nepal tax authority or a
  qualified accountant **before the first real restaurant pilot**.
  **D-POS-02 therefore remains open** and must not be closed on the strength
  of the two parts above.
- **DC15 — both layouts rendered in a real browser.** On 2026-11-21 the
  receipt for order #1 was opened in Chrome at `?paper=58mm` and
  `?paper=80mm`. The 58 mm page is visibly the narrower of the two; both
  carry the same rows; every money value sits inside the printable box with
  the right-hand column intact; the bill number reads `#1`, the order id,
  with nothing resembling an invoice sequence on the page; the preview link
  to the other roll and the footer naming the configured roll both render;
  and the console was clean, so `app/static/js/receipt.js` loads and runs
  without complaint under the CSP. This is page geometry confirmed by a
  renderer rather than by a stylesheet assertion — it is **still not** a
  printer test.
- **Guarantees:** every figure comes from the order's own snapshots and the
  payment ledger, so a reprint months later shows **what was charged**, not
  what today's menu or tax rate would charge — asserted by changing the tax
  setting and reprinting. Reprinting writes nothing: no state, no audit row.
  CSP-safe — the print button is enabled by a static script, not an inline
  handler, and the page works without JavaScript via the browser's own print
  command.
- **Scope:** one order per bill. Split bills and visit tabs are FIN-006,
  which is **not approved** (D-FIN-01/D-FIN-02, per-order design).
- **Not covered:** a till/thermal printer driver, and **physical printer
  verification**. The browser print dialog is still the mechanism; nothing
  here speaks ESC/POS. Supporting both paper widths is a page-geometry
  change, **not** evidence that either layout prints correctly on a real
  device — no printer has been tested, and the standard printable widths
  for the two rolls are taken as given rather than measured. Real-hardware
  verification stays outstanding (class E).
- **Verification:** `tests/test_pos_workflow.py`,
  `tests/test_receipt_paper_width.py` (47),
  `tests/test_receipt_paper_width_migration.py` (12).
  **Milestone:** DC3; numbering and paper width DC13.

#### POS-011 — Live operational updates for staff
- **Status:** `DELIVERED` (DC3)
- **Behaviour:** the active staff order queue and the table board refresh
  without a manual reload.
- **Implementation:** `<meta http-equiv="refresh" content="30">` on the
  active queue view and on `tables/board.html` — the same mechanism the
  kitchen board has used since KITCHEN-003.
- **Deliberate limits:** the history view (`?status=all`) does **not** poll,
  because an admin reading back through orders should not have the page move
  under them. No WebSocket or SSE: D-UX-02 (the live-update mechanism) is
  settled as "a lightweight mechanism", and a 30 s meta refresh needs no
  process, no Redis and no reconnect logic. If sub-second updates are ever
  required, this is the single place to change.
- **Verification:** `tests/test_pos_workflow.py`,
  `tests/test_kitchen_display.py` (including that nothing scripts the
  reload). **Milestone:** DC3.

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
- **Status:** `DELIVERED` (DC3)
- **Behaviour:** staff reach every order through a bounded, filtered queue.
- **Implementation:** `list_orders_for_staff_page` and
  `list_orders_for_user_page` in `app/services/orders.py` over the shared
  `app/utils/paging.py` (`Page`, `coerce_page`, `paged`); filters for
  active / unpaid / all, by status, by table and by order number;
  `staff/order_list.html` renders the controls and the pager.
- **Why it matters beyond paging:** this **removes the unbounded
  `list_orders_for_staff` from every page that rendered it** — a query whose
  cost grew with the restaurant's whole history, and a direct NFR-001
  obstacle.
- **Rules:** page size clamped (default 50, maximum 200), so a hand-edited
  `?page_size=` cannot force a full-table read; one row is fetched beyond
  the page to learn whether a next page exists, avoiding a `COUNT(*)`; an
  unusable `?page=` falls back to page 1 rather than erroring; an unknown
  status filter falls back to *active*; the search escapes `%` and `_`.
- **Verification:** `tests/test_pos_workflow.py` — including that every
  order is reachable by walking the pager, and that a filter survives
  paging. Contributes to closing STATUS known issues #12/#39 (the admin
  halves are ADMIN-017). **Milestone:** DC3.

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
- **Status:** `DELIVERED` (DC4 — verified)
- **Behaviour:** the board reloads every 30 s.
- **Implementation:** `<meta http-equiv="refresh" content="30">` in
  `kitchen/board.html`.
- **Verification:** `tests/test_kitchen_display.py` — the tag is present, and
  nothing scripts the reload, so a kitchen display with scripting off or a
  failed asset fetch still follows the floor. (Previously implemented with
  no test; this closes that gap.) **Milestone:** DC4.

#### KITCHEN-004 — New-order notification
- **Status:** `DELIVERED` (DC4)
- **Behaviour:** the kitchen is alerted when a new order arrives, rather than
  having to notice a column change.
- **Implementation:** a server-rendered banner in `kitchen/board.html`
  showing how many orders are unconfirmed and how long the oldest has
  waited, plus the count in the page `<title>` so it is visible when the
  board is not the foreground window. `app/static/js/kitchen.js` adds a
  brief flash when the count **rises** between refreshes, using
  `sessionStorage` to remember the previous count per display.
- **Deliberately not built, and why:** no sound, no bell, no device
  integration. D-KIT-02 (the form of the alert) is undecided and is
  hardware- and environment-dependent; a silent failed `audio.play()` would
  be a worse promise than no promise. The alert is therefore complete with
  **no** JavaScript and on a display with no speaker; the flash is an
  enhancement only and honours `prefers-reduced-motion`.
- **Verification:** `tests/test_kitchen_display.py` — the count tracks
  confirmations, the banner disappears when nothing is waiting, the title
  carries the count, and the board has no inline script (CSP
  `script-src 'self'`). **Milestone:** DC4.

#### KITCHEN-005 — Kitchen-visible order notes
- **Status:** `DELIVERED` (DC4; unblocked by POS-006)
- **Behaviour:** order and item notes shown prominently on the board, plus a
  flag when a ticket was edited after the cook started it.
- **Implementation:** `kitchen/board.html` renders `order.notes` as a
  highlighted `qj-kot__note` on the ticket and each `item.notes` as a
  `qj-kot__item-note` beside its dish; `orders.items_changed_at` (POS-005)
  drives an "Items changed" flag, because a cook who has already started
  needs to know the ticket moved under them.
- **Safety:** notes are escaped by Jinja autoescaping (no `|safe`) —
  asserted on the board itself, not only on the staff page.
- **Verification:** `tests/test_kitchen_display.py`,
  `tests/test_pos_workflow.py`. **Milestone:** DC4.

#### KITCHEN-006 — Item-level preparation status
- **Status:** `NOT DECIDED`
- **Behaviour:** each item marked prepared separately (today the board lists
  items, but status is per order).
- **Depends on:** D-KIT-01. **Milestone:** DC4.

#### KITCHEN-007 — Screen-appropriate kitchen layout
- **Status:** `DELIVERED; RENDERED IN A BROWSER (DC15), DEVICE CHECK OUTSTANDING` (DC4, DC15)
- **Behaviour:** readable on a wall-mounted display.
- **Implementation:** `kitchen/board.html` with the `qj-kot`, `qj-kitchen-head`
  and `qj-kitchen-alert` styles in `app/static/css/app.css`, sized to be read
  across a kitchen; the alert carries an icon and wording so it does not rely
  on colour alone.
- **Verification:** `tests/test_kitchen_display.py` asserts the markup the
  wall-screen stylesheet targets, that tickets stay oldest-first, and that
  **no customer name or email appears** — a kitchen screen is visible to
  everyone in the room.
- **DC15 — rendered in a real browser.** The board was opened in Chrome on
  2026-11-21 at 1265 px with a live order on it: the `NEW` and `CONFIRMED`
  lanes, the ticket card, the waiting time, the three head tiles and the
  "1 new order" banner all laid out and legible, and the tab title carried
  the `(1)` count. Console clean. The head tiles use `.qj-kitchen-head`,
  one of the two regions already protected against the tile-collapse fault
  that hit the operations report (known issue #53) — so this page was
  correct before the fix and stayed correct after it.
- **Outstanding:** the board has not been laid out at a wall-display size,
  and reading distance is a property of the display rather than of the
  page, so the device check stands in full. **Milestone:** DC4, DC15.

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
- **Status:** `DELIVERED` (DC5)
- **Behaviour:** an admin finds a customer and sees their account, orders,
  payments and reservations on one page.
- **Implementation:** `search_accounts` and `account_history` in
  `app/services/accounts.py`; `GET /admin/accounts/<id>` →
  `admin/account_detail.html`; a search box on the accounts list that
  narrows together with the role filter.
- **Read-only by design:** every action on an account (deactivate, activate,
  reset, change role) keeps its own POST route with its own target rules
  (AUTH-009), so opening a colleague's page can never become a side door to
  acting on them — asserted directly.
- **Figures:** lifetime spend and outstanding balance come from the ledger
  projection `orders.amount_settled` (FIN-001/008), never recomputed. The
  lists are bounded to the newest 20 of each (NFR-001) while the totals are
  computed over **every** row in SQL, so a short list never means a wrong
  total — asserted by comparing a limit of 1 against a limit of 100.
- **Search safety:** `%` and `_` are escaped, so an admin's characters are
  literal and cannot widen the search to every account.
- **Verification:** `tests/test_admin_operations.py` (45 cases in the
  module), including that staff and customers get 403.
  **Milestone:** DC5.

#### ADMIN-006 — Role and permission management UI
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** authorized users assign workforce roles (Organization Admin,
  Branch Manager, Staff) within the approved policy, at `/admin/accounts`.
- **Implementation:** delivered with AUTH-016/017 —
  `POST /admin/accounts/<id>/role`, `app/services/workforce.py`, the role
  selector in `app/templates/admin/accounts.html`. The Owner role is not
  assignable in the UI (CLI-only, AUTH-014). Permissions themselves are not
  editable: the O3.5 policy is the specification (AUTH-005), by design.
- **Verification:** `tests/test_workforce_roles.py` (26).
- **Milestone:** DC1 (delivered there rather than DC5, with AUTH-016/017).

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
- **Status:** `DELIVERED` (DC5)
- **Behaviour:** reports beyond sales — how service went, as distinct from
  what it took.
- **Implementation:** `build_operations_report` in `app/services/sales.py`;
  `GET /admin/reports/operations` → `reports/operations.html`, with the same
  range controls as the sales statement and cross-linked both ways so the
  period is preserved.
- **The three reports, and why only these three:** each is built **solely
  from rows the application already writes**, so every figure could be
  counted by hand from the same rows:
  1. *Kitchen preparation* — from the KITCHEN-002 timestamps: how many
     orders were timed, the average and slowest durations, and how many took
     longer than 30 minutes (`LATE_PREPARATION_MINUTES`).
  2. *Table turnover* — orders and money per table, over **completed orders
     only**, because a cancelled order turned no table. An order with no
     table (online, takeaway) is excluded rather than overstating how hard
     the room worked.
  3. *Reservation outcomes* — booked, honoured, cancelled, no-shows and
     guest counts, by status.
- **Honesty rule:** nothing is estimated or modelled. An order that never
  started cooking has no duration and is not counted; a quiet period reports
  zero and `None`, not a guess. Ingredient-cost valuation and profit remain
  **excluded** (§ excluded scope), so this is not a margin report.
- **Verification:** `tests/test_admin_operations.py`, including the late
  threshold, the completed-only rule, the no-table rule, an empty period and
  that the page writes nothing. **Milestone:** DC5.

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
- **Status:** `DELIVERED` (DC5)
- **Behaviour:** admins reach every payment and audit row, not only the
  newest page.
- **Implementation:** `app/utils/paging.py` — extracted from POS-014 so
  there is one paging contract, not two — applied to `/admin/payments`
  (with a payment-method filter) and `/admin/audit` (with its existing
  event filter), rendered through the shared `partials/_pager.html`.
- **Rules:** the pager carries **every current filter** into both links, so
  paging never silently drops the filter an admin chose; page size is
  clamped; one row is fetched beyond the page instead of a `COUNT(*)`; a
  page past the end is an empty page, not an error; both filters are
  allow-listed, so an unknown value is ignored rather than reaching SQL.
- **Totals:** the payments page computes "taken" and "refunded" over **all
  matching rows** in SQL, not the current page — a figure that changed as an
  admin paged would be worse than no figure. Asserted by comparing page 1
  with page 2.
- **Verification:** `tests/test_admin_operations.py`, including that page 2
  is served, that the controls appear only when there is more than one page,
  and that both lists stay admin-only. **Closes STATUS known issues #12 and
  #39.** **Milestone:** DC5.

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
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** authorized staff correct a mistaken payment or record a
  standalone adjustment, with a reason, on the order page.
- **Implementation:** `app/services/payment_ledger.py` —
  `record_ledger_adjustment` (standalone, tied to no payment) and
  `correct_ledger_payment` (carried on that payment's `corrected_amount`).
  Both are **new append-only entries**, never an edit; signed either
  direction; mandatory actor and reason; written under the order-row lock
  with SQL-computed conditional `UPDATE`s. Bounds: the settled total stays
  within 0.00–the order total, and a correction can never put a payment's
  effective amount below what has been refunded against it
  (`ck_payment_ledger_entries_effective_nonnegative`, enforced at write
  time as well). Routes `POST /staff/orders/<id>/adjustment` and
  `POST /staff/orders/<id>/payments/<entry_id>/correction`
  (`payments.record`), the forms on `staff/order_detail.html`, audit events
  `ledger_adjustment_recorded` / `ledger_correction_recorded`
  (migration `7d3e1f5a9c20`).
- **Verification:** `tests/test_ledger_corrections.py` (21) — the bounds in
  both directions, the refund interaction, append-only accumulation, the
  audit rollback, the routes and the refusals.
- **Acceptance:** met per D-FIN-04 (approved 2026-11-19): who may record
  them (`payments.record`), with what reason (mandatory) and what limits
  (the two bounds above); report treatment is FIN-009.
- **Milestone:** DC6.
#### FIN-005 — Post-completion order balance (one order)
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Scope:** the unpaid balance (`total − amount_settled`) of **a single
  order** that reaches `completed`. The aggregate across a customer's orders
  is a different concept — FIN-007.
- **Decision (D-FIN-01, approved 2026-11-19):** **retain and collect.** A
  completed order keeps its balance; it stays collectable by staff and
  visible to staff, the customer, the admin payments view and the reports
  until it is settled.
- **Implementation:** `app/services/payment_ledger.py::record_ledger_payment`
  accepts payment on a completed order (only a *cancelled* order refuses
  one) with the same `total − amount_settled` bound;
  `app/templates/staff/order_detail.html` keeps the collection form on a
  completed order with a balance and names it;
  `app/templates/partials/_payment_badge.html` labels such an order
  "Balance due"; `app/templates/orders/detail.html` shows the customer what
  is paid and what is left; `app/services/sales.py` reports
  `outstanding_completed` (the amount) alongside `unpaid_completed` (now
  every completed order that owes, not only the never-paid ones).
- **Verification:** `tests/test_order_balances.py` (12) — the balance
  survives completion and is collectable, overpayment still refused, a
  refund after completion reopens it, the report figure, and the four
  interfaces agreeing.
- **Integrity requirement:** met — the obligation is never silently lost; it
  stays traceable to the order and its ledger entries and reconcilable in
  reports, and the ledger remains the only source of payment truth.
- **Milestone:** DC6.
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
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** the customer order page, the staff order page, the admin
  payments view, the dashboard and the sales report agree for every order.
- **Implementation:** all five read the ledger and `orders.amount_settled`.
  Two gaps closed in DC6: the customer page now lists **refund** entries and
  the amount still due (it showed neither), and the payment badge no longer
  reads "Unpaid" for a ledger-only order that was paid and fully refunded
  (DOC-13) — it reads "Fully refunded", from the ledger. The legacy
  "Needs reconciliation" branch deliberately still outranks both labels.
- **Verification:** `tests/test_order_balances.py` — a partly paid completed
  order and a fully refunded one, asserted across staff page, customer page
  and report in one test each.
- **Open / constraints:** the cross-interface tests cover the money figures;
  stock consistency across interfaces is INT-004.
- **Milestone:** DC6.
#### FIN-009 — Financial reporting for refunds/corrections
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** reports show payments, refunds **and** corrections.
- **Implementation:** `app/services/sales.py` reports `corrections` (signed,
  summed over completed orders in range) and `corrections_count` as their
  own figure — never folded into payments or refunds, which would misstate
  both — surfaced on `/admin/reports`.
- **Verification:** `tests/test_ledger_corrections.py::test_the_report_shows_corrections_as_their_own_figure`,
  `tests/test_payments.py::test_report_figures_come_from_payments`.
- **Depends on:** FIN-004 — met. **Milestone:** DC6.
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
- **Status:** `DELIVERED` (DC7)
- **Behaviour:** `/staff/inventory/<id>` shows an ingredient's movements,
  paged and filterable by type.
- **Implementation:** `history_page` and `coerce_movement_type` in
  `app/services/inventory.py` over the shared `app/utils/paging.py`;
  `inventory/detail.html` gained a type filter and the shared pager.
- **Why paging mattered here:** the previous `history()` capped at 200 rows
  with no offset, so a busy ingredient's older movements simply could not be
  read — and stock history is exactly what you go back to when something has
  gone wrong.
- **Also fixed here (a real authorization defect):** the page decided who
  may record an ADJUSTMENT with `get_current_user().role == Role.ADMIN`, a
  legacy global-role test left from before membership authorization (DC1).
  Owner, Admin **and Manager** all hold `INVENTORY_ADJUST`, and
  `record_movement` has always enforced that permission — so a Manager was
  offered no adjustment option although the service would have accepted one
  from them. The page now asks `holds(actor, INVENTORY_ADJUST)`. The service
  was always right; only the page was wrong.
- **Verification:** `tests/test_inventory_reporting.py` (36 cases in the
  module) — reachability by walking the pager, the type allow-list, note
  escaping, and the Manager/Staff split asserted on the record form rather
  than on the page as a whole. **Milestone:** DC7.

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
- **Status:** `DELIVERED` (DC7)
- **Behaviour:** per ingredient, over a period: what completed orders
  consumed, what was wasted, what was bought, what was corrected, how many
  movements there were, and where stock stands now against its minimum.
- **Implementation:** `build_inventory_report` in
  `app/services/inventory.py`; `GET /admin/reports/inventory` →
  `reports/inventory.html`, with the same range controls as the sales and
  operations reports and cross-linked to both.
- **Quantities only — no money, deliberately.** Valuing stock needs a
  costing method (**D-INV-01, undecided**) and per-purchase prices the
  application does not record (known issue #36, ingredient costs — excluded
  scope). A report that invented a value would be worse than one that
  declines to, so the page says so in plain words and a test asserts no
  currency appears in the table.
- **Design notes:** SALE and WASTE are stored as negative changes and
  reported as the positive amounts a human would say out loud, while an
  ADJUSTMENT keeps its sign because its direction is the information. Waste
  is also given as a **share of everything that left the shelf**, since an
  amount alone says nothing without the throughput behind it. Ingredients
  with no movements still appear, with zeros, because an owner comparing
  ingredients needs the quiet ones in the list rather than missing from it.
  Low stock comes from `Ingredient.is_low`, not a second copy of the
  threshold rule.
- **Verification:** `tests/test_inventory_reporting.py` — consumption traced
  to INV-004's deduction at completion, each movement type reported
  separately, the waste share, an empty period, out-of-range exclusion, and
  that the page writes nothing. **Milestone:** DC7.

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
- **Status:** `DELIVERED, LIVE CALL NOT VERIFIED` (DC8)
- **Behaviour:** the application can call Google Gemini for business
  assistance.
- **Implementation:** `app/services/ai_provider.py` — the only module that
  talks to an external AI service. One POST via `urllib` (no new
  dependency), to a pinned API version rather than "latest".
- **Acceptance, point by point:**
  - *Separate module* — yes; the assistant, the route and the page all go
    through it.
  - *Timeouts* — every call carries one (`AI_REQUEST_TIMEOUT`, 20 s
    default). A provider that stops answering cannot hold a worker.
  - *No call on any core-operations request path* — nothing in orders,
    payments, kitchen or tables reaches this module; it is entered only
    from the assistant page when an Owner or Admin asks a question.
  - *Failure never breaks a page* — every failure mode becomes
    `AIUnavailable` with a short human reason: no key, off, unreachable,
    timeout, 401/403, 429, 5xx, other refusal, unparseable response,
    blocked by the provider's own filter, empty answer. Asserted for each.
  - *API key never logged or shown* — read from configuration only, sent in
    an `x-goog-api-key` **header** (never the URL, the part most likely to
    reach a proxy log), excluded from every exception message, and
    `redacted()` strips it from any provider text before it could be
    logged. Tests assert it appears in no error, no reason code and no
    rendered page.
- **D-AI-02 (key storage) is undecided**, so the key is read from the
  environment only: never from the database and never editable through the
  admin UI, so it cannot be read back out of a page, an export or a backup.
- **NOT VERIFIED:** no live call to Gemini has ever been made. No API key
  exists in this environment, so the HTTP layer is verified against a
  stubbed transport and **nothing here is evidence that the integration
  works against the real service**. That verification needs a key and
  remains outstanding.
- **Verification:** `tests/test_ai_assistant.py` (56 cases in the module).
  **Milestone:** DC8.

#### AI-003 — AI provider configuration and AI-disabled mode
- **Status:** `DELIVERED` (DC8)
- **Behaviour:** an installation enables or disables cloud AI; disabled is
  the default and the feature is absent.
- **Implementation:** `AI_ENABLED` (default **false**), `GEMINI_API_KEY`,
  `GEMINI_MODEL`, `AI_MONTHLY_REQUEST_ALLOWANCE`, `AI_REQUEST_TIMEOUT` and
  `AI_MAX_OUTPUT_TOKENS` in `config.py`, kept separate from the local-Qwen
  `LLM_*` settings in every respect: that model is offline with no key,
  this one leaves the premises and costs money per request.
- **Two distinct unavailable states, not one.** "Switched off" is a choice
  someone made; "switched on with no key" is an installation that is not
  finished. The page names them separately, because telling an owner the
  wrong one wastes their time.
- **Off means off:** no key is read, no request is built and nothing is
  sent. Asserted, including that the outbound transport is never touched.
- Under test, cloud AI is off and unkeyed (`TestingConfig`), so no test can
  reach the provider or spend an allowance by accident.
- **Verification:** `tests/test_ai_assistant.py`. **Milestone:** DC8.

#### AI-004 — Owner/Admin-only AI access
- **Status:** `DELIVERED` (DC8)
- **Behaviour:** only the Owner and Organization Admin reach AI features;
  Managers, Staff and Customers do not.
- **Implementation:** a new permission, `Permission.AI_USE` (`ai.use`),
  **organization-scoped on purpose**. Branch roles never receive an
  organization-scoped permission — the rule AUTH-007 established — so
  Manager and Staff are excluded by that one existing rule rather than by a
  second list that could drift out of step with it. Granted to `_OWNER` and
  `_ADMIN`, explicitly denied to `_MANAGER` and `_STAFF`.
- **Policy counts moved by one each** and every pinned count was updated
  with the before/after stated: Owner 26/0 → 27/0, Admin 25/1 → 26/1,
  Manager 14/12 → 14/13, Staff 10/16 → 10/17; the catalog 26 → 27 and the
  scope split 8/18 → 9/18 (**the branch side is unchanged**, which is the
  part that matters: no branch role gained anything).
- `ai.use` is in no compatibility grant, since cloud AI did not exist when
  that baseline was drawn. `tests/test_permissions.py` records it in
  `NO_COMPATIBILITY_BASELINE` with the premise asserted, rather than
  weakening the comparison that protects every other route.
- **Enforced in the service, not only the route:** `ai_assistant.answer`
  authorizes its own actor (AUTH-009), so a route is not the only thing
  between a Manager and the provider. A denial is *not* metered — nothing
  was spent and no provider was reached.
- **Verification:** `tests/test_ai_assistant.py` has denial tests for
  Manager, Staff and Customer on the service and on both route methods,
  plus the nav link following the permission. **Milestone:** DC8.

#### AI-005 — Restaurant-scoped system instructions
- **Status:** `DELIVERED` (DC8)
- **Behaviour:** every Gemini request carries instructions confining it to
  this restaurant's business assistance.
- **Implementation:** `ai_assistant.system_instruction()` names the
  restaurant from its own profile and states the rules: answer only
  questions about running this restaurant; use **only** the figures
  supplied; say what is missing rather than estimating, extrapolating or
  inventing a number; amounts are NPR and are not converted; there are no
  customer records and none may be asked for; do not discuss individual
  customers or members of staff; decline anything unrelated.
- Sent as the provider's own `systemInstruction` field rather than
  prepended to the question, **so a long question cannot displace it**.
  Temperature 0.2 — low, not zero, because for business analysis an
  invented figure is the worst possible failure.
- **Verification:** `tests/test_ai_assistant.py` asserts the instructions
  travel in their own field and carry each rule. **Milestone:** DC8.

#### AI-006 — Business, sales, menu and operational insights
- **Status:** `DELIVERED UNDER A STATED ASSUMPTION` (DC8)
- **Behaviour:** the Owner or Admin asks for insights over sales, menu
  performance and operations.
- **Implementation:** `ai_assistant.build_context()` assembles this month's
  figures — revenue, order counts and averages, gross/discounts/tax/refunds,
  orders placed/cancelled/open, outstanding balances, best-selling dishes
  (a new `sales.top_items()`, computed from order-line **snapshots** so a
  renamed or re-priced dish still reports what it earned), order types,
  busiest hours, kitchen preparation times, reservation outcomes, table
  turnover, and ingredient usage and wastage.
- **D-AI-01 (what data may be sent) is an open product decision.** Something
  had to be chosen to build this at all, so the most conservative reading
  that still answers a business question was taken, and it is stated in the
  module docstring, on the page itself and here **for the product owner to
  confirm or narrow**:
  - aggregates only — period totals, per-dish quantities, turnover counts,
    stock quantities;
  - **no personal data of any kind** — no customer or staff name, username,
    email, phone, order history or reservation; no identifier that could be
    used to look a person up;
  - only on request — nothing is sent in the background.
  `build_context` is the single place this is enforced, and the tests assert
  that no seeded account's email appears anywhere in the **actual outbound
  body**, and no username in the figures.
- The page carries a plain-language "What is sent to Google" disclosure, so
  an owner knows before typing a question.
- **Verification:** `tests/test_ai_assistant.py`. **Milestone:** DC8.

#### AI-007 — Usage metering (tokens, requests, model and provider records)
- **Status:** `DELIVERED` (DC8)
- **Behaviour:** every AI request recorded locally with provider, model,
  token counts, outcome and actor; visible to Owner/Admin.
- **Implementation:** `ai_usage_events` (model `app/models/ai_usage.py`,
  migration `9b7c3e5d8f21`) and the usage panel on the assistant page.
- **One row per attempt, written on every path** — succeeded, failed and
  refused — because a month of timeouts should not look like a quiet month.
  `REFUSED` (this application declining: off, unkeyed, over allowance) is
  kept distinct from `FAILED` (the provider or network faulting): one is a
  budget decision the restaurant made, the other is a fault.
- **Token counts are nullable and never estimated.** They come from the
  provider's own `usageMetadata`; a request that never reached it has none.
  §2.4 of the approved plan forbids fabricating usage, so the column can
  say "unknown" and the summary adds only what was actually reported.
- **Neither the question nor the answer is stored.** A question may name a
  supplier, a member of staff or a commercial problem; keeping it would make
  this table a second, unguarded copy of that. Asserted directly.
- `reason` holds a short machine tag (`no_key`, `unreachable`,
  `over_allowance`…), never prose and never the provider's own message,
  which could echo the key. Indexed on `created_at`, because the allowance
  is counted from this table on every request. `actor_id` is RESTRICT: a
  usage record that cannot say who made the request is not a usage record.
- No separate audit event: this row already names the actor, time, model and
  outcome, and a second record of the same facts would need its own
  CHECK-widening migration to say nothing new.
- **Verification:** `tests/test_ai_assistant.py`. **Milestone:** DC8.

#### AI-008 — Cost estimates in USD and NPR
- **Status:** `NOT DECIDED — DELIBERATELY NOT BUILT`
- **Behaviour:** estimated cost per request and per period.
- **Why nothing was built:** estimating cost needs a model price table and a
  USD→NPR rate, and **D-AI-03 (their source, and how they are updated
  offline) is undecided**. §2.4 of the approved plan forbids fabricating
  provider cost data, so no rate was invented and no cost is shown anywhere.
  Tokens are recorded exactly as the provider reports them (AI-007), which
  is the input a cost calculation would need once the decision is made.
- The assistant page says so in plain words, and
  `tests/test_ai_assistant.py` asserts that **no currency appears** in the
  usage panel — so this cannot be half-implemented by accident later.
- **Needs from the product owner:** the price table source, the exchange-rate
  source, and how both are refreshed on an installation that may be offline.
- **Depends on:** D-AI-03. **Milestone:** DC8.

#### AI-009 — Graceful offline behaviour
- **Status:** `DELIVERED` (DC8)
- **Behaviour:** with no internet or no key, AI features show a clear
  "unavailable" state and nothing else is affected.
- **Implementation:** every provider failure becomes `AIUnavailable` with a
  reason safe to show; the route catches it, flashes the reason and renders
  **the same page it would have rendered on success, minus the answer**. An
  outage therefore looks like a quiet page with an explanation on it, not a
  broken one.
- Each state is named rather than lumped together: switched off, no key,
  allowance used up, provider unreachable, rate-limited, provider error,
  key rejected, answer declined by the provider's filter.
- *"nothing else is affected"* is asserted, not asserted-by-implication:
  after a forced outage the staff queue, kitchen board and sales report are
  each fetched and must still return 200.
- **Verification:** `tests/test_ai_assistant.py`, with the provider stubbed
  unreachable, timing out and returning each error status. **Milestone:**
  DC8.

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
- **Status:** `DELIVERED` (DC9)
- **Behaviour:** authorized users see the installation's organization,
  branch and installation identity, and its membership, in the UI — which
  previously required shell access (`flask installation show`,
  `flask organization members`).
- **Implementation:** `app/routes/organization.py` →
  `admin/organization.html`, reading the same `installation` and
  `organization` services the CLI reads, so the two cannot disagree.
- **Read-only, completely.** No form, no POST, one GET route under the
  prefix — asserted. Every change to this data stays where its authority
  lives: the identity is created once at installation and never edited
  through the application; Owner designation, transfer and recovery are
  **CLI-only** (D-AUTH-06); role changes go through the workforce process on
  `/admin/accounts/<id>/role` with its own target rules (AUTH-016/017).
- **Consistency issues are reported, never repaired.** Repairing an identity
  relationship automatically would be a change no audit could later
  explain, so the page tells an operator and leaves the rows alone —
  asserted by breaking an assignment and checking nothing is rewritten.
- A broken identity renders as an explanation rather than a 500: the
  administrator who needs to *see* that the identity is unhealthy is exactly
  the person this page is for.
- **First use of `organization.view`.** AUTH-007 granted that permission and
  nothing mapped it, which was recorded at the time as something for the
  product owner to resolve rather than an invention to make; this is the
  resolution. `tests/test_permission_resolution.py` now pins that it gates
  **exactly** this one read-only route, so a second use must be deliberate.
- Local only: HQ synchronization is deferred (§C.2), so the HQ fields say
  only whether this installation has ever been linked, and a test asserts
  that rendering the page makes **no outbound request**.
- **Verification:** `tests/test_organization_overview.py` (22).
  **Milestone:** DC9.

#### ORG-005 — Branch data scoping
- **Status:** `NOT DECIDED — DELIBERATELY NOT BUILT`
- **Behaviour:** whether operational data carries a branch id in this
  campaign.
- **Why nothing was built:** this is a schema-shape decision (**D-ORG-01**)
  with no resolution. Adding a branch id to operational tables is cheap to
  do and expensive to undo — it would reach orders, payments, inventory and
  reservations, and every query over them — so guessing it would bake in a
  choice that a later decision could only reverse by migration.
- **Needs from the product owner:** whether this campaign's single-branch
  installations should carry a branch id on operational rows at all, given
  that branch-to-HQ synchronization is deferred (§C.2).
- **Depends on:** D-ORG-01. **Milestone:** DC9.

#### ORG-006 — Organization-level shared customer identity foundation
- **Status:** `BLOCKED ON D-ORG-02 — DELIBERATELY NOT BUILT` (DC9)
- **Approved direction (product owner; recorded in the v1.0 correction
  pass):** customer identity is shared at the **organization** level;
  customers should not need unrelated accounts for each branch of the same
  organization; the organization owns the shared customer identity
  foundation; branch-level operational access and data visibility remain
  appropriately controlled.
- **Why nothing was built in DC9.** The *direction* is approved, but the
  entry's own acceptance criteria are **"to be written at DC9 planning from
  the resolved D-ORG-02"**, and D-ORG-02 is unresolved on all four of its
  questions: which identity attributes are organization-owned versus
  branch-local; what the stable organization-scoped customer identifier is
  and how it relates to the O1 `public_id`/`hq_id` pattern; which
  synchronization assumptions the foundation may make; and how branch
  visibility of customer data is enforced.
  Those are precisely the choices that cannot be guessed: a customer
  identity schema is the hardest thing in this application to migrate
  afterwards, and every account, order, reservation and preference row
  hangs off it. Inventing a boundary here would create work to undo rather
  than a foundation to build on, and the campaign's own rule is not to
  implement undecided features silently.
- **What is already true and needs nothing:** `users` is local to the
  installation; customers hold no workforce membership (D-AUTH-10); and
  today's single-branch customers are unaffected either way, which is what
  the entry requires of any eventual implementation.
- **Needs from the product owner, to proceed:** the attribute boundary, the
  identifier scheme, the permitted synchronization assumptions, and the
  branch-visibility rule — i.e. D-ORG-02 resolved.
- **Depends on:** D-ORG-02, AUTH-008 (done). **Milestone:** DC9.

#### ORG-007 — Optional organization-level shared menu templates
- **Status:** `BLOCKED ON D-ORG-03 — DELIBERATELY NOT BUILT` (DC9)
- **Approved direction (product owner; recorded in the v1.0 correction
  pass):** optional organization-level shared menu categories/templates;
  branches keep control of their local menu configuration and operational
  availability; sharing must never let one branch unintentionally overwrite
  another branch's local menu decisions.
- **Why nothing was built in DC9.** As with ORG-006, the direction is
  approved but the acceptance criteria are **"to be written at DC9 planning
  from the resolved D-ORG-03"**, and D-ORG-03 is unresolved on: which
  fields a template controls; what a branch may change locally and **how an
  override survives a template update**; how templates reach a branch
  installation with no HQ synchronization (§C.2); and how local availability
  stays branch-owned.
  The override-survival rule is the crux. The approved direction's own
  safety requirement — that sharing must never overwrite a branch's local
  decisions — cannot be implemented without knowing which field wins when a
  template and a local override disagree. Any guess would either silently
  overwrite a branch's menu or silently ignore the template, and both
  failures are invisible until a branch sells the wrong dish at the wrong
  price.
- **What exists and stays branch-owned meanwhile:** categories and items are
  local to the installation, and staff availability control is local
  (`/staff/menu`) — the property every eventual test must preserve.
- **Needs from the product owner, to proceed:** the template field set, the
  override and update-collision rule, the distribution mechanism without
  synchronization, and confirmation that availability stays branch-local —
  i.e. D-ORG-03 resolved.
- **Depends on:** D-ORG-03. **Milestone:** DC9.

---

### D.10 UX — Restaurant configuration and usability

#### UX-001 — Restaurant profile — `VERIFIED COMPLETE` (see ADMIN-015).

#### UX-002 — Branding and logo
- **Status:** `DELIVERED` (DC10)
- **Behaviour:** an admin uploads a logo, shown on customer pages and
  printed on receipts.
- **Implementation:** `app/services/branding.py` (all the rules),
  `app/routes/branding.py` (serving), two POST routes on
  `/admin/settings/logo`, the upload form on the restaurant profile page,
  `restaurant_profile.logo_filename` (migration `b7d1f4a9c382`), and the
  header and receipt templates.
- **Acceptance, point by point:**
  - *Validated upload (type/size)* — three independent checks, because any
    one alone is weak: an **extension** from an allow-list (never the
    upload's own name), **magic bytes** that must match the type the
    extension claims (so `payload.html` renamed to `logo.png` fails), and a
    **512 KB cap** well under the global request limit, so an oversized file
    gets a useful message instead of a dropped request.
  - *Safe storage path* — the filename is **generated**
    (`logo-<32 hex>.<ext>`), so the uploaded name never reaches the
    filesystem, and the serving route takes **no path from the caller**:
    traversal and overwriting are not filtered out, they are impossible.
    Bytes live outside the application package (`LOGO_UPLOAD_DIR`,
    defaulting to the Flask instance folder) rather than in `app/static`,
    so uploads never sit in the deployed code tree and a redeploy cannot
    wipe them.
  - *Shown in header and receipts* — both, with the restaurant's name still
    printed as text beside or beneath it, so the page and the bill remain
    correct if the image fails to load, and `alt=""` so a screen reader does
    not hear the restaurant named twice.
- **SVG is refused, deliberately.** An SVG is a document that can carry
  `<script>`, and this file is served from the application's own origin
  under a CSP that allows `script-src 'self'` — so accepting one would be a
  stored-XSS vector. The upload form says so in plain words. A restaurant
  with only an SVG logo can export a PNG; that is the smaller cost.
- **No image decode.** Pillow is not a dependency and adding one for this
  feature would be a poor trade, so the file is treated as untrusted bytes
  that are **never parsed**: stored, then served with a content type taken
  from this application's own three-entry allow-list, with `nosniff`.
- **Failure behaviour:** a refused upload leaves the previous logo working
  and writes no file; a commit failure removes the orphan it just wrote;
  and a row pointing at a **missing** file (restore a database backup
  without the upload directory) reads as "no logo" so the pages keep
  working rather than failing.
- **Verification:** `tests/test_branding.py` (48), including the renamed
  file, every type/byte mismatch, the SVG refusal, the generated name, the
  size boundary, removal, the missing-file fallback, the response headers,
  and that a Manager cannot change it. **Milestone:** DC10.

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
- **Status:** `DELIVERED` (DC10)
- **Behaviour:** an admin sets the sittings customers can book and how far
  ahead the calendar opens.
- **Implementation:** `reservation_settings` (migration `a4c8e2f6b905`),
  `reservation_settings()` / `slot_starts()` / `max_days_ahead()` /
  `update_reservation_settings()` in `app/services/reservations.py`,
  `/admin/settings/reservations`.
- **Three numbers, not a list of times, and that is the point.** The
  double-booking guarantee is the unique constraint
  `(table_id, reservation_date, reservation_time, holds_slot)`, which holds
  only because bookings land on exact, non-overlapping slot starts.
  Deriving the slots from a **first sitting, a last sitting and a slot
  length** makes non-overlap true *by construction*, so an administrator
  cannot configure a schedule that quietly lets two parties hold the same
  table. An arbitrary list would have turned a guarantee into an invariant
  to police. A property test walks the whole configuration space and
  asserts the slots never overlap.
- **Acceptance, point by point:**
  - *Stored settings, validated, audited* — one row; every bound enforced
    in the service **and** as a database CHECK, so a hand-written `UPDATE`
    is held to the same rules; `reservation_settings_changed` records the
    before, the after and the resulting sittings.
  - *Existing bookings unaffected* — the settings are read when a **new**
    booking is validated and nowhere else. A reservation already taken
    keeps its time, still appears on the staff board, and can still be
    seated or cancelled, even if that sitting is no longer offered. Each of
    those is asserted separately.
  - *Double-booking guarantees preserved* — see above; the constraint is
    untouched.
- **The consequence is made visible.** Narrowing the hours strands
  bookings already taken, so the settings page lists any future confirmed
  booking whose sitting is no longer offered, and says plainly that nothing
  has been cancelled. An administrator should not have to discover that
  when a guest arrives.
- **A gap this closed:** `/reservations/new` was still offering the built-in
  constant, so a customer could have been shown a sitting the validator
  would then refuse. It now offers the configured sittings.
- **Behaviour-neutral until used:** the table is created empty and a read
  never writes a row, so an installation that configures nothing keeps the
  previous behaviour exactly (11:00–21:00, two-hour slots, 60 days).
- **Verification:** `tests/test_reservation_settings.py` (43).
  **Milestone:** DC10.

#### UX-007 — Table configuration — `VERIFIED COMPLETE` (see ADMIN-009).

#### UX-008 — Receipt formatting
- **Status:** `DELIVERED with POS-010` (DC3; paper width DC13) — was
  `BLOCKED` by POS-010 and D-POS-02, whose numbering and paper-width parts
  are now owner-approved (2026-11-20)
- **Behaviour:** the printed bill is laid out for paper — a 58 mm or an
  80 mm thermal roll.
- **Implementation:** `app/templates/staff/receipt.html` — a standalone
  page (not the operations shell) with a scoped `@media print` block, a
  `@page` box sized from `app/services/receipt.py` to the configured roll's
  printable width, and the browser's own print dialog as the mechanism. The
  logo (UX-002) prints above the restaurant's name, bounded in both
  dimensions so a large upload cannot push the bill off the paper.
- **The formatting decisions are POS-010's**, taken under the assumptions
  stated there because **D-POS-02 was never specified**: which figures
  appear, in what order, and that the order id serves as the bill number.
  Those assumptions still need the product owner's confirmation; this entry
  is delivered in the sense that there is nothing further to *build* until
  they are either confirmed or changed.
- **Not covered:** a till or thermal printer driver, and physical printer
  verification. The only hardware assumption now made is the **paper width**
  the owner approved, and the standard printable area for each roll;
  **no printer has been tested** (class E).
- **Verification:** `tests/test_pos_workflow.py` (the receipt cases),
  `tests/test_branding.py` (the logo on the bill),
  `tests/test_receipt_paper_width.py` (both layouts carry the same
  information, and the geometry that keeps a total inside the ink area).
  **Milestone:** DC3 for the work, recorded here for DC10; paper width DC13.

#### UX-009 — Language preferences
- **Status:** `PARTIALLY IMPLEMENTED — the remainder is BLOCKED on D-CUST-02`
- **Behaviour:** customers choose a language that persists.
- **Exists (verified):** a session-level switcher, `?lang=`, the browser's
  language, then the restaurant default (`tests/test_m5_catalog.py`). A
  customer who chooses Nepali keeps it for that session.
- **Why the remainder was not built in DC10:** what remains is a
  **per-account** preference, and the entry's own wording is "if wanted
  (part of D-CUST-02)". D-CUST-02 asks whether the interface itself must be
  translated to Nepali **and** whether language is a per-account
  preference; both halves are unresolved. Building the per-account column
  would also pre-empt the first half, since a stored preference that only
  changes menu text but leaves the chrome in English is a different product
  decision from one that changes everything.
- **Needs from the product owner:** D-CUST-02 resolved.
- **Depends on:** D-CUST-02. **Milestone:** DC10.

#### UX-010 — Operational settings
- **Status:** `NOT DECIDED`
- **Behaviour:** admin-editable operational settings; which ones is undecided
  (candidates already configurable only by environment, e.g.
  `RESERVATION_ACTIVE_LIMIT`).
- **Depends on:** D-CFG-03. **Milestone:** DC10.

#### UX-011 — Installation and onboarding experience
- **Status:** `PARTIALLY IMPLEMENTED — the remainder is BLOCKED on D-CFG-04`
- **Behaviour:** a restaurant gets from a fresh machine to a working,
  configured installation.
- **Exists:** `setup.ps1`, `setup.bat`, `scripts/db_setup.py`,
  `flask create-admin`, `scripts/seed_demo.py`, `HANDOFF.md` — a scripted
  path that works today.
- **Why the remainder was not built in DC10:** what remains is "a guided
  first-run experience **as decided in D-CFG-04**", and D-CFG-04 is exactly
  the question of whether that guided experience should exist in the web UI
  at all or whether scripts remain the answer. Building a first-run wizard
  would be deciding it rather than implementing it, and a wizard is not a
  small thing to withdraw once an installation has been through it.
- **Needs from the product owner:** D-CFG-04 — guided first-run onboarding
  in the web UI, or scripts only?
- **Depends on:** D-CFG-04. **Milestone:** DC10.

#### UX-012 — Responsive staff, admin and kitchen interfaces
- **Status:** `DELIVERED; RENDERED IN A BROWSER (DC15), DEVICE CHECK OUTSTANDING` (DC10, DC15)
- **Behaviour:** the staff, admin and kitchen interfaces are usable at
  tablet and phone widths.
- **What was audited, and what was found.** A sweep over **every** template
  rather than a list of pages, so a page added later is audited without
  anybody remembering to extend the list:
  - every page inherits the responsive shell — no orphans;
  - every `<table>` sits inside `.table-responsive`, so it scrolls instead
    of overflowing. **One real defect found and fixed:**
    `inventory/recipe.html` was unwrapped, so the recipe editor could push
    its card wider than a phone screen;
  - nothing is pinned to a width wider than 320px;
  - the stylesheet has a `max-width` breakpoint and keeps a side gutter;
  - no control is revealed only on `:hover`, which a touch screen cannot do.
  Each of the pages UX-012 names is also fetched and checked for the
  shell's markers, and the **rendered** output of every data-table page is
  re-checked, since that is what a reader actually receives.
- **The receipt is deliberately exempt** from the table rule: it is a
  standalone 80 mm print column, and horizontal scrolling is meaningless on
  paper.
- **DC15 — rendered in a real browser, and it found a defect.** Twenty
  staff and admin pages were opened in Chrome on 2026-11-21, in both the
  light and the dark theme, with **zero console messages of any kind**. The
  operations report's KPI tiles were rendering as **40 px slivers with
  their labels clipped** — `ORDERS PREPARED` as `OR PRI` — and the same
  latent fault sat in `/admin/payments`, the account detail page and the
  assistant page. `.qj-kpi` carries `container-type: inline-size` so a
  money value is sized against its own tile; that containment also removes
  the tile from intrinsic-width calculation, so in a bare flex row it
  collapses to its padding. **Every template rendered valid HTML and every
  test passed throughout** — the audit above asks whether a table can
  overflow and whether anything is pinned too wide, and a collapsed tile is
  neither. This is the clearest possible statement of what a structural
  audit cannot do. Fixed as `.qj-kpi-row`; known issue **#53**.
- **Outstanding, and not claimed:** no page has been laid out at 390 px,
  768 px or 1920 px. The browser pass ran at the only viewport available to
  it, 1265 x 575 CSS px; three routes to a different one were tried and all
  three failed (`docs/TECHNICAL_RISKS.md` section 6). The device check
  itself — a real tablet, a real phone — also stands, the same honest limit
  recorded for KITCHEN-007.
- **Verification:** `tests/test_responsive_and_empty_states.py` (48, two of
  them DC15's guards: every tile in a container that gives it a width, and
  that minimum kept inside a 320 px screen). **Milestone:** DC10, DC15.

#### UX-013 — Helpful errors and empty states
- **Status:** `DELIVERED` (DC10 — now verified)
- **Behaviour:** every list, form and failure says something useful rather
  than showing a blank area or a bare status code.
- **What the review found.** The implementation was already in place; what
  was missing was systematic verification, which is what DC10 added:
  - all four error pages (403, 404, 500, generic) extend the shared
    `errors/_layout.html`, carry a real sentence rather than a number, and
    **offer a way out** — a dead end is not a helpful error;
  - none of them leaks internals (no traceback, exception class or library
    name);
  - a refused action returns a *page*, not a bare 403, and a missing record
    a 404 page;
  - every list template that loops over rows has an empty state — asserted
    as a **sweep**, so a list added later is audited automatically;
  - three rendered empty lists (an order search with no matches, an audit
    filter with no events, an account search with no results) are fetched
    and checked to explain themselves, and an empty list renders no empty
    table.
- Three templates initially looked like gaps and were **not** changed after
  inspection: they loop over form errors, over a select's options, and over
  an ingredient list already inside an `{% if %}`. The sweep now
  distinguishes those from row loops rather than reporting them.
- **Verification:** `tests/test_responsive_and_empty_states.py`.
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
- **Status:** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Behaviour:** menus and links show only what the signed-in account may do,
  from the same permission source that gates the routes.
- **Implementation:** a `can("<permission>")` template helper
  (`app/__init__.py`, over `app/services/access.py::holds`, memoised per
  request) drives the operations sidebar (`app/templates/base.html`), the
  business dashboard's shortcuts (`dashboard/admin.html`) and the per-page
  admin actions (`admin/menu_list.html`, `inventory/*.html`). Hiding a link
  is not the control: every route still enforces server-side.
- **Verification:** `tests/test_service_authorization.py` — for Staff,
  Manager, Owner and Admin the sidebar shows exactly the links that account
  may open, and every link shown is then opened successfully.
- **Milestone:** DC1 (delivered there rather than DC11, with AUTH-008).

#### INT-003 — Live dashboard updates
- **Status:** `DELIVERED` (DC11)
- **Behaviour:** the operational dashboards update without a manual reload.
- **Implementation:** a 30 s meta refresh on `dashboard/staff.html`, which
  `dashboard/admin.html` extends, so one change covers both.
- **D-UX-02 is one of the few decisions the register marks as not needing
  the product owner** ("a default can be proposed at milestone planning").
  The default is the mechanism this codebase already uses for every live
  operational view: the kitchen board (KITCHEN-003), the customer's active
  order (CUST-013), the staff queue and the table board (POS-011). Using
  anything else here would mean two live-update designs in one application
  for no stated reason.
- **The customer dashboard deliberately does not refresh.** CUST-013
  already refreshes the *active order* page, which is where a customer
  watches progress; reloading the page somebody is reading, under their
  cursor, to re-render a recommendation is a cost with no benefit.
- **Verification:** `tests/test_cross_role_consistency.py` — the refresh on
  both operational dashboards, its absence on the customer one, that
  nothing scripts the reload, and that the dashboard's figures agree with
  the reports they summarise (a dashboard that refreshes but disagrees
  would be worse than a stale one). **Milestone:** DC11.

#### INT-004 — Cross-role financial and stock consistency checks
- **Status:** `DELIVERED` (DC11)
- **Behaviour:** integration tests proving the same order shows the same
  money and stock effects in every interface, and the INT-001 end-to-end
  flow extended to the behaviour added in DC2–DC8.
- **Implementation:** `tests/test_cross_role_consistency.py` (20 cases).
- **The question it answers:** *does one order look the same from every
  chair in the restaurant?* Every other test in the suite checks one
  interface. This one takes a single order through its whole life and, at
  each step, reads the same fact from every place a human could read it —
  the customer's own page, the staff order detail, the kitchen board, the
  receipt, the payments list, the sales report, the account history, the AI
  context and the inventory movements — and asserts they agree. A
  disagreement between two of those is the class of bug that destroys trust
  in a till system, and it is invisible to a test that looks at one screen.
- **What is asserted across interfaces:** one order's total in six places
  plus the report figure; a part-paid order's balance in the projection, the
  receipt, the account history, the unpaid queue filter and the sales report
  (FIN-005); a refund moving all of them together; a correction reported as
  a correction and **not** as takings (FIN-004/009); an adjustment reaching
  both report and receipt; and `amount_settled` **re-derived independently
  from the ledger rows** to prove the ledger is its only writer (FIN-001).
- **Stock:** completion moves the ingredient row, the movement rows, the
  ingredient's page and the usage report by the same amount; the deduction
  happens exactly once however the order was edited after being placed
  (POS-005 + INV-004); wastage appears identically in history and report.
- **The inverse check:** a cancelled order is absent from every figure —
  no stock moved, no revenue recognised, no movement rows — rather than
  merely marked.
- **The AI context is checked against the reports it summarises**, because
  an assistant whose figures disagreed with the owner's own reports would
  be confidently wrong; and the no-personal-data rule is re-checked after a
  full order flow rather than on an empty database.
- **Privacy is checked as part of consistency**, since agreement between
  interfaces must never mean one of them over-shares: a customer sees only
  their own orders in every view.
- **Verification:** the module itself, run as part of the full suite.
  **Milestone:** DC11.

#### INT-005 — Documentation reconciliation
- **Status:** `DELIVERED` (DC11)
- **Behaviour:** every conflict in §H corrected or explicitly marked
  historical.
- **All thirteen addressed** — see the Resolution column in §H for each.
- **Two principles, rather than correcting everything in place:**
  1. *A current-state document must be correct.* `STATUS.md`, `README.md`,
     `HANDOFF.md`, `DATABASE_SETUP_GUIDE.md` and `PRODUCTION_READINESS.md`
     were corrected directly, and figures that go stale within a week (test
     counts) now point at STATUS rather than duplicating it.
  2. *A historical document must say that it is one.* `ARCHITECTURE.md`,
     `DATABASE.md`, `PROJECT_PROGRESS.md`, `CHANGELOG.md` and the three
     handoff documents were **not rewritten**: a design document retrofitted
     to describe later work reads as though it had been designed that way,
     which destroys the record of what was actually decided when. Each
     carries a dated header stating what it covers, naming the statements
     that are no longer true, and pointing at the authoritative source.
- **The most misleading conflict was DOC-04**, which said an order is paid
  in full or not at all. That has been untrue since M7.5.2 and is the
  opposite of what FIN-005 and FIN-008 exist to handle; a reader planning
  work would have concluded partial payment still needed building.
- **DOC-09 was the one that would have wasted a developer's time**: two code
  comments named `app/services/payments.py` as the real payment writer. That
  file was deleted in M7.5.4.7, so anyone following the comment would have
  gone looking for a file that does not exist.
- **`CHANGELOG.md` was deliberately not reconstructed** from git history. A
  changelog written after the fact looks contemporaneous and invites a trust
  it has not earned; its gap is stated precisely instead, with the
  authoritative records named.
- **DOC-13 needed nothing:** FIN-008 fixed it in DC6.
  **Milestone:** DC11.

#### INT-006 — Final deferred-work list
- **Status:** `DELIVERED` (DC11)
- **Behaviour:** §I reviewed and handed to the QA, security and deployment
  phases, including the NFR-001 validation plan.
- **§I reviewed 2026-11-20.** Items the campaign closed have been struck
  through where they appear; the rest stand, with the owning phase named.
  Three changes of substance:
  - **§I.3's "unbounded queries / 200-row caps" is closed** by POS-014 and
    ADMIN-017, and the closure is now *measured* rather than asserted (see
    NFR-001 below).
  - **§I.3 gains a measured finding** — the twelve-month sales report — with
    figures, the true cause and the fix, so whoever picks it up does not
    have to re-derive any of it.
  - **§I.2 gains the Gemini security review**, which DC8 made concrete: a
    live-integration review cannot be done until a key exists, and the
    integration has never contacted the real service.
- **The NFR-001 validation plan is `scripts/capacity_probe.py`**, which is
  not a plan on paper but a runnable harness — and it has been run. See
  NFR-001 for the figures and what they do and do not show.
- **What is handed over, by phase:** QA (§I.1), security hardening (§I.2),
  performance and capacity (§I.3), deployment and operations (§I.4), backup
  and DR operationalisation (§I.5), release management (§I.6) and the
  real-world pilot (§I.7). None of it is restaurant functionality, and none
  is counted as development progress.
- **Alongside it, the decisions blocking approved scope** are listed in
  `docs/PROJECT_COMPLETION_EXECUTION.md` under "Next exact action":
  D-ORG-01/02/03, D-AI-03, D-POS-02/03, D-KIT-02, D-INV-01, D-CUST-02 and
  D-CFG-01/02/03/04. Those are product decisions, not deferred engineering,
  and each is holding up machinery that is otherwise finished.
  **Milestone:** DC11.

---

### D.12 NFR — Non-functional requirements

#### NFR-001 — Minimum customer capacity
- **Status:** `MEASURED AT SCALE ON BOTH ENGINES (DC16), ACCEPTANCE BLOCKED ON D-NFR-01`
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
- **Current evidence** *(this bullet recorded the position before any
  measurement existed; it is kept because the obstacles it names are still
  the right ones, and superseded by the MEASURED entries below)*: capacity
  had never been measured. Known obstacles recorded at the time:
  unpaginated or 200-row-capped staff and admin views (POS-014, ADMIN-017;
  PRODUCTION_READINESS C6) — **since closed with evidence**; synchronous
  CPU generation for the local LLM (STATUS known issues #20a–24, #27) —
  **still open**, and untouched by the probe, which measures database
  queries only.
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
- **MEASURED 2026-11-20 — at the approved scale, with no capacity claim.**
  `scripts/capacity_probe.py` seeds a **disposable** database (it refuses any
  other) with the approved minimum and times the queries behind every page
  whose cost grows with the restaurant's history. Run at **1,000 customers
  and 10,000 orders over 365 days**, 8,207 of them paid; medians of 5 runs,
  **local SQLite, single-threaded, no HTTP, no template rendering, no
  concurrency**:

  | Query | Median | Shape |
  | --- | --- | --- |
  | staff queue, active (page 1) | 27 ms | bounded |
  | staff queue, all orders (page 1) | 21 ms | bounded |
  | staff queue, all orders (**page 50**) | 29 ms | bounded |
  | staff queue, unpaid filter | 36 ms | bounded |
  | staff queue, order-number search | 6 ms | bounded |
  | customer's own history (page 1) | 2 ms | bounded |
  | account search by name | 6 ms | bounded |
  | one account's full history | 13 ms | bounded |
  | sales totals, this month | 20 ms | grows with range |
  | sales report, this month | 49 ms | grows with range |
  | **sales report, twelve months** | **778 ms** (DC12: 232 ms warm after the fix; see §I.3) | grows with range |
  | menu performance, twelve months | 36 ms | grows with range |
  | operations report, this month | 6 ms | grows with range |
  | inventory report, this month | 2 ms | grows with range |

- **What this does establish.** The paged queries are genuinely bounded:
  page 50 costs the same as page 1 (29 ms against 21 ms), which is the
  property POS-014 and ADMIN-017 were built for and which **could not have
  been measured before them** — the staff queue and the admin lists
  previously loaded every row, so the answer at 10,000 orders was known in
  advance and uninteresting. §I.3's "unbounded queries / 200-row caps" item
  is therefore closed with evidence rather than by assertion.
- **One real finding, with its cause** (since **addressed in DC12** — see
  §I.3; the measurement below is the original one, kept as the record of
  what was found). The **twelve-month sales report took 778 ms** — an order
  of magnitude worse than anything else behind an admin page, and growing
  with the range.
  The cause is **not** the Python-side aggregation a comment in
  `app/services/sales.py` blamed, and the threshold that comment named
  ("100k+ orders") was optimistic by an order of magnitude: `_rows()` carries
  **three correlated scalar subqueries that execute once per order**, so a
  10,000-order range runs about 30,000 of them. The fix is one grouped join
  over `payment_ledger_entries` with the aggregation in SQL. It was **not
  attempted here**: this is the most financially sensitive query in the
  application, and a change to it deserves its own milestone with the sales
  tests as the safety net. The code comment has been corrected with these
  figures and the finding recorded in §I.3. The common case — the monthly
  statement — is 49 ms.
- **RE-MEASURED 2026-11-21 (DC16) — on MySQL 8.0.46, and on SQLite again
  for comparison.** Until DC16 the probe **refused any target but SQLite**,
  so this requirement's evidence came entirely from an engine the product
  does not run on. The probe now also accepts a MySQL database whose name
  ends in `_test` (the rule `tests/conftest.py` and
  `scripts/verify_mysql.py` already enforce, plus a refusal of whatever
  `DATABASE_URL` points at), and both runs exist at the same scale, same
  seed, same machine, medians of 5:

  | Query | SQLite | MySQL 8.0.46 |
  | --- | ---: | ---: |
  | staff queue, active (page 1) | 5.18 ms | 5.26 ms |
  | staff queue, all orders (page 1) | 4.22 ms | 4.25 ms |
  | staff queue, all orders (**page 50**) | **4.42 ms** | **4.12 ms** |
  | staff queue, unpaid filter | 5.12 ms | 5.32 ms |
  | staff queue, order-number search | 1.77 ms | 1.78 ms |
  | customer's own history (page 1) | 1.34 ms | 0.61 ms |
  | account search by name | 1.34 ms | 1.34 ms |
  | one account's full history | 2.43 ms | 2.34 ms |
  | sales report, this month | 11.49 ms | 12.04 ms |
  | sales totals, this month | 5.34 ms | 5.55 ms |
  | **sales report, twelve months** | **193.80 ms** | **195.66 ms** |
  | menu performance, twelve months | 10.71 ms | 11.13 ms |
  | operations report, this month | 1.64 ms | 1.43 ms |
  | inventory report, this month | 0.63 ms | 0.62 ms |

  **The engines agree to within about 1 %.** Two consequences worth
  stating. First, it **confirms DC12's correction of its own analysis**:
  the twelve-month report's remaining cost is the ~35,000 `Totals.add`
  calls in Python, not the database — if it were the database, two
  different databases would not land within 2 ms of each other. Second,
  the assumption that has carried this requirement's SQLite figures in
  every document since — that they were representative of MySQL — is no
  longer an assumption. The 2026-11-20 figures above are higher throughout
  because that run was taken on a loaded machine; the 2026-11-21 pair were
  taken back to back under the same conditions and are the ones to compare
  with each other, not with the older column.

  The probe's safety gate is now guarded by
  `tests/test_capacity_probe_safety.py` (20 tests), and two defects in it
  were fixed on the way: it did not drop a shared MySQL schema before
  recreating it (known issue #47's trap), and **it printed the database
  password** in its first line of output — harmless on SQLite, which has no
  credentials in its URL, and not harmless on MySQL.
- **What this does NOT establish, and is not claimed.** Both runs are
  single-threaded, with no concurrency, no HTTP and no template rendering,
  on a development machine. They say nothing about a real server, about
  what a member of staff experiences under load, or about concurrent use.
  **D-NFR-01 remains undecided**, so there are no response-time,
  concurrency, throughput or resource targets to compare them against, and
  therefore **no statement that NFR-001 is met**. The requirement stays
  open pending that decision and a measurement on representative hardware.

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
| D-POS-02 | Receipt contents, numbering and printing (printer type, paper width, any legally required fields — to be supplied by the product owner). **Partly answered 2026-11-20.** *Decided and built:* the **order id is the bill number** — no separate invoice sequence, no gapless numbering; **both 58 mm and 80 mm** thermal rolls supported, chosen per installation on the restaurant profile. *Still open:* which **tax identification or other legally required fields** apply — the owner has not established them, nothing was invented, and no compliance claim is made. | A bill already handed to a customer cannot be corrected afterwards | Decided for numbering and width; the statutory field list must come from a Nepal tax authority or a qualified accountant | POS-010, UX-008 | **Yes — the statutory fields still block the pilot** |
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

**RECONCILED 2026-11-20 (INT-005).** All thirteen conflicts below have been
addressed. The table is kept as the record of what was wrong and what was
done about it; the **Resolution** column is the new one.

Two principles were applied rather than correcting every document in place:

1. **A current-state document must be correct.** `docs/STATUS.md`,
   `README.md`, `HANDOFF.md`, `docs/DATABASE_SETUP_GUIDE.md` and
   `docs/PRODUCTION_READINESS.md` were corrected directly, and figures that
   go stale within a week (test counts) now point at STATUS instead of
   duplicating it.
2. **A historical document must say that it is one.** `ARCHITECTURE.md`,
   `DATABASE.md`, `PROJECT_PROGRESS.md`, `CHANGELOG.md`,
   `TECHNICAL_HANDOFF.md`, `MYSQL_SETUP_HANDOFF.md` and
   `PHASE3_PRODUCT_IMPROVEMENTS.md` were **not rewritten** — a design
   document retrofitted to describe later work reads as though it had been
   designed that way, which destroys the record of what was actually
   decided when. Each instead carries a dated header stating what it covers,
   naming the statements that are no longer true, and pointing at the
   authoritative source.

The same reasoning is why `CHANGELOG.md` was **not** reconstructed from git
history: a changelog written after the fact looks contemporaneous and
invites a trust it has not earned. Its gap is stated precisely instead.

| Resolution |
| --- |
| **DOC-01** README: migration head updated to `b7d1f4a9c382`; the hard-coded "725 tests" replaced with a pointer to STATUS, since that figure was wrong within a week of being written. |
| **DOC-02** STATUS "What does NOT exist" rewritten from what is actually true, grouped by the decision a reader is making, with the items this campaign delivered removed and the genuinely-absent ones kept — including that **no live Gemini call has been verified**. |
| **DOC-03** STATUS Size line recounted and **dated**. Recounted again at DC13 against the working tree (the campaign is uncommitted, so these exceed committed HEAD `af7105d`): 24 blueprints, 92 routes, 21 model modules / 26 tables, 31 service modules, 71 templates, 63 audit events, 26 migrations, 5 roles, 27 permissions. |
| **DOC-04** Restated in STATUS and PROJECT_PROGRESS: per-order **partial payments have existed since M7.5.2/M7.5.3** and outstanding balances since FIN-005. The unique `payments.order_id` the original claim rested on belongs to the retired legacy table. Only split bills (D-FIN-02) and customer-level balances (D-FIN-05) remain undecided, and neither is approved. |
| **DOC-05** PRODUCTION_READINESS: review date and R3 updated (25 revisions, head `b7d1f4a9c382`); the earlier dated review notes kept as the record of each pass. |
| **DOC-06** DATABASE.md: scope note plus the **full inventory of tables added since M09**, each with the work that introduced it, and a pointer to `app/models/` as authoritative. |
| **DOC-07** ARCHITECTURE.md: marked historical, with the two untrue statements named — "no LLM, no external API" (true of the recommendation design, not of the application) and the absence of the ledger, O1–O3 and membership authorization. |
| **DOC-08** CHANGELOG.md: gap stated precisely (kept to M6.2, everything from M7.x missing) with the authoritative sources named. Deliberately **not** reconstructed. |
| **DOC-09** Code comments corrected in `app/models/payment_ledger.py` and `app/models/order.py`: they described `app/services/payments.py` as the real writer and the ledger as not route-wired. The ledger has been the sole writer since M7.5.3 and that file was deleted in M7.5.4.7 — a developer following the comment would have gone looking for a file that does not exist. |
| **DOC-10** `HANDOFF.md` and `DATABASE_SETUP_GUIDE.md` updated to the current head (they are setup guides and must be current). `TECHNICAL_HANDOFF.md`, `MYSQL_SETUP_HANDOFF.md` and `PHASE3_PRODUCT_IMPROVEMENTS.md` carry a dated-record header instead. |
| **DOC-11** `docs/SECURITY.md` and `docs/AI.md` rewritten for DC8: the **two AI paths are now described separately** — the local Qwen model keeps its offline, no-key guarantee (test 13 unchanged and passing), while the Gemini path documents its key handling (environment only, header not URL, redacted from every error), its aggregates-only data boundary, and that **no live call has been made**. |
| **DOC-12** `PROJECT_PROGRESS.md` carries a header stating it is a history and is not rewritten; STATUS is named as current. |
| **DOC-13** Needed nothing: **FIN-008 fixed it in DC6.** A ledger-only order paid then fully refunded now reads "Fully refunded" rather than "Unpaid", and the legacy "Needs reconciliation" warning was deliberately kept ahead of the new branches. |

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
- ~~`migrations/env.py` uses deprecated `get_engine()`~~ [#13] — **closed in DC17 (2026-11-21).** It would not have broken on Flask-SQLAlchemy 3.2 as recorded; what was true is that the deprecated path ran on every migration. Fixed, re-verified clean under `-W error::DeprecationWarning` on both engines, two guards in `tests/test_migrations.py`.
- Full downgrade to base fails on MySQL (pre-M10 revisions) [#32].
- Recommendation-engine limits: re-vectorised per request, cold start, coarse matching [#14–18].
- Comprehensive end-to-end and browser testing beyond the test client — **partly done.** `scripts/http_smoke.py` (DC14) makes 55 real-HTTP checks over a running server, and DC15 rendered 23 pages in Chrome across four roles -- the admin console in both the light and the dark theme -- with a clean console, finding one real layout defect (#53). **Still outstanding:** layout at phone, tablet and wall-display widths, and any automated browser test — the DC15 pass was driven by hand and leaves nothing behind that CI could re-run.

### I.2 Security hardening
- Optional AI stack: 13 known advisories in torch 2.10.0, transformers 4.57.1, accelerate 1.14.0 — report-only, unchanged since M0 [STATUS; CI `44011403083`].
- Audit-log retention job [#8; PRODUCTION_READINESS S9].
- Database privilege separation: live drill never run; pre-M7.3 installations keep DDL grants until `narrow-runtime` [S10].
- CI maintenance: GitHub Actions Node.js 20 deprecation and `ubuntu-latest` image migration notices (CI annotations, run `44011403083`).
- Penetration testing.
- **Security review of the Gemini integration (DC8 delivered; review now
  concrete).** The provider module, key handling, data boundary and
  allowance are built and tested against a stubbed transport, and
  `docs/SECURITY.md` documents them. **The review cannot be completed until
  an API key exists**, because no request has ever been made to the real
  service: what needs checking against reality is the live request/response
  shape, the provider's own error bodies, and that nothing in a real failure
  path echoes the key. Until then the integration should be treated as
  unexercised, not as working.

### I.3 Performance and capacity
- **NFR-001 — validate the approved minimum of ≥ 1,000 registered customer
  accounts** with realistic order history, after D-NFR-01 defines the
  concurrency, throughput, response-time and resource targets. Not yet
  measured; no claim is made that it is met [NFR-001; PRODUCTION_READINESS C2].
- ~~Unbounded queries / 200-row caps beyond the product pagination entries~~
  — **closed 2026-11-20** by POS-014 and ADMIN-017, and **verified by
  measurement**: at 1,000 customers / 10,000 orders, page 50 of the staff
  queue costs the same as page 1 (see NFR-001) [C6].
- **Sales report performance — ADDRESSED (DC12, 2026-11-20).** `_rows()` in
  `app/services/sales.py` now uses **one grouped aggregate** over
  `payment_ledger_entries` instead of three correlated scalar subqueries
  (about 30,000 executions per twelve-month report). Equivalence was proven
  before the change shipped — both queries run over a disposable
  10,000-order database and compared row by row across four ranges,
  identical throughout, including the NULL-versus-zero distinction on the
  1,793 orders with no payment, which decides whether an order counts as
  paid. Measured, same database, medians of five warm runs: `totals_for`
  **247 ms → 91 ms**, `_rows` 254 ms → 153 ms, `build_report` 250 ms →
  232 ms. **Two corrections:** the original 778 ms included cold
  query-compilation (warm, it was already ~250 ms), and the subqueries were
  *a* cause rather than *the* cause — `Totals.add` runs ~35,000 times
  because each completed order joins four breakdown buckets and sometimes a
  fifth. That remainder is **deliberately left in Python**: moving it to SQL
  means several more grouped queries over the most financially sensitive
  data for a bounded gain on an admin page that delays no order. Figures and
  reasoning are at the call site. Re-time on MySQL (§1 of
  `docs/MYSQL_VERIFICATION.md`), where the old shape may have been worse.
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
