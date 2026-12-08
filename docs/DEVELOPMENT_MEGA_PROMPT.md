# Quick Junction — Development Mega Prompt (DC1 – DC11)

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


> **Status: DRAFT for product-owner review (2026-11-17).** Not yet approved.
> Do not act on it until the product owner approves it. Even then it
> authorizes nothing by itself: every milestone still needs its own
> decision gate resolved and its own plan approved (§5).

**Authoritative source.** This prompt operationalizes the approved
`docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md` (**MRDR v1.0.4**: the
approved MRDR v1.0 with a controlled correction, the recorded G1 decisions,
the synchronized DC1 statuses and the aligned AUTH-011 description; SHA-256
of v1.0.4 `f78512826df1d319be092f947c0cc77be944893e9121d180fd44c5c2149491d1`;
the file was untracked at the time of writing). **Where this prompt and the
MRDR ever disagree, the MRDR wins**; stop and report the disagreement rather than
choosing. This prompt creates no requirement, makes no product decision and
changes no status.

Contents: [1. Your role](#1-your-role) ·
[2. Product context and architecture](#2-product-context-and-architecture) ·
[3. Scope](#3-scope) ·
[4. Non-negotiable invariants](#4-non-negotiable-invariants) ·
[5. Milestone execution protocol](#5-milestone-execution-protocol) ·
[6. Engineering rules](#6-engineering-rules) ·
[7. Decision gates](#7-decision-gates) ·
[8. Already complete — do not rebuild](#8-already-complete--do-not-rebuild) ·
[9. Milestones DC1 – DC11](#9-milestones-dc1--dc11) ·
[10. NFR-001 obligations](#10-nfr-001-obligations) ·
[11. Reporting](#11-reporting) ·
[12. Campaign completion](#12-campaign-completion) ·
[Appendix A. Requirement index](#appendix-a-requirement-index) ·
[Appendix B. Known MRDR inconsistency](#appendix-b-known-mrdr-inconsistency)

---

## 1. Your role

You are the implementation agent (Claude Code) for the remaining Quick
Junction **restaurant-product development campaign**, milestones **DC1 to
DC11**, in that order. You work one milestone at a time, inside its scope,
and you stop at every approval point in §5.

You do **not**:

- decide product questions — every unresolved rule is a decision gate (§7);
- start a milestone whose blocking decisions are unresolved;
- work on deferred HQ/commercial scope, excluded features or later-phase
  work (§3);
- commit, push or change the MRDR's approved content without explicit
  product-owner approval (§6);
- mark anything complete because a model, route, template or test file
  exists (§6.5).

---

## 2. Product context and architecture

### 2.1 What Quick Junction is

A restaurant application for one branch per installation: customer ordering
and reservations, staff POS and order workflow, a kitchen display, restaurant
administration, a payment ledger, inventory, reporting, and optional AI. It is
**not** a hosted multi-tenant service; the HQ platform is deferred (§3.2).

### 2.2 Architecture you must preserve

| Concern | Rule |
| --- | --- |
| Deployment shape | **Local-first.** Each branch installation runs independently on its own server, with **local MySQL 8.0** as the operational database. Devices reach it over the restaurant's **LAN**. |
| Internet | **Core restaurant operations must work without internet**: ordering, POS, kitchen, payments, inventory, reservations, administration, reports. Nothing on a core request path may call an external service. |
| Identity (O1) | One installation = one organization + one branch (`app/models/installation.py`). `hq_id` columns exist and stay unused (§3.2). |
| Stack | Flask application factory (`app/__init__.py`), blueprints in `app/routes/`, business logic in `app/services/`, SQLAlchemy models in `app/models/`, Alembic migrations in `migrations/versions/` (head `9a3e6c1d7b54`, 19 revisions at the MRDR checkpoint), Jinja templates with vendored Bootstrap (no CDN), Flask-WTF CSRF, Argon2id. SQLite is used by the test suite; MySQL 8.0 in production and in CI. |
| Layering | Routes validate input and call services; services own business rules, locking and audit; nothing trusts a role, organization, branch, price or total sent by the client. |
| AI — local | **Qwen** (local model + LoRA adapter, `app/services/local_llm.py`) explains recommendations; the deterministic engine (`app/services/recommendations.py`) is the authority. Off by default (`LLM_ENABLED=false`), offline-only, weights git-ignored (`models/`). **Keep it exactly as it is.** |
| AI — cloud | **Google Gemini** is the approved primary cloud provider for optional business assistance (DC8). It must live in a **separate module**, never in `local_llm.py`; it is optional, off by default, and no core operation may depend on it or on internet. |
| Rate limiting | Redis sliding-window limiter with per-process fallback (S1); no Redis is deployed anywhere yet. |

### 2.3 Where things are recorded

| Document | Role |
| --- | --- |
| `docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md` | **What to build** — requirements, statuses, decisions, milestones (authoritative) |
| `docs/STATUS.md` | Current implementation status |
| `docs/PROJECT_PROGRESS.md` | Milestone history and evidence |
| `docs/PRODUCTION_READINESS.md` | Later go-live checklist (not this campaign) |
| `docs/SECURITY.md`, `docs/AI.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE.md` | Design records; several are stale (MRDR §H) |

---

## 3. Scope

### 3.1 Included (MRDR §C.1)

Workforce authorization (O3.6) · customer application · staff and POS ·
kitchen · restaurant administration · financial completion · inventory
completion · hybrid AI · applicable local organization/branch functionality ·
configuration and usability · product integration and closure · the
non-functional capacity requirement NFR-001 (recorded; validated later, §10).

### 3.2 Deferred — do not build (MRDR §C.2)

Separate Quick Junction HQ platform (backend, frontend, database,
authentication) · HQ organization registration and approval · HQ-mediated
branch approval · central licensing and subscription platform · subscription
payment verification and renewals · HQ-controlled license expiry/enforcement ·
organization-wide multi-branch owner portal · branch-to-HQ synchronization ·
HQ release and update distribution · centralized support/maintenance
platform · subscription-linked AI allowances and AI usage purchases.

Local foundations (DC9) must **not** depend on any of these to function.

### 3.3 Excluded unless separately approved (MRDR §C.3)

Loyalty points · delivery fleet management · supplier procurement · payroll ·
accounting integrations · customer-facing AI chatbot. The unused
`OrderSource.DELIVERY` value is the subject of D-SCOPE-01; do not build
delivery behaviour.

### 3.4 Later phases — not this campaign (MRDR §C.4, §I)

Comprehensive QA and bug fixing, security hardening, performance/capacity
(including NFR-001 validation), deployment and operations, backup/DR
operationalization, release management, real-world pilot. Do not start them
unless the product owner explicitly moves an item into a milestone.

---

## 4. Non-negotiable invariants

Every milestone must preserve these. A change to any of them needs an
explicit, recorded product-owner decision — never a side effect.

### 4.1 Financial integrity

1. **The payment ledger is authoritative.** `payment_ledger_entries` and the
   `orders.amount_settled` projection are the only source of payment truth;
   `app/services/payment_ledger.py` (`record_ledger_payment`,
   `refund_ledger_payment`) is the only payment-writing path. The legacy
   `payments` table is historical and must never be written again.
2. **Append-only.** Ledger entries are never updated in place or deleted;
   corrections are new entries (`refund`, `adjustment`, `correction`) with
   their own audit event.
3. **Locking order.** Every ledger operation locks the order row first
   (`SELECT … FOR UPDATE`) and updates projections with SQL-computed
   conditional `UPDATE`s, never read-then-write in Python.
4. **Bounds.** A payment never exceeds `total − amount_settled`; a refund never
   exceeds what remains refundable on its payment entry; a refund needs a
   reason; refunds are ADMIN-only today (O3.6 may change who, only through
   the approved policy).
5. **Coupled rules.** An order holding money (`amount_settled > 0`) cannot be
   cancelled; pricing (discounts) is locked once payment exists; completion
   deducts stock in the same transaction or not at all.
6. **No silent loss of an obligation.** A completed order must never silently
   lose an outstanding balance; any remaining balance stays traceable to the
   order and its ledger entries and reconcilable in reports (MRDR FIN-005).
   Any customer-level figure must be derived from per-order ledger state and
   reconcile to it exactly (MRDR FIN-007).
7. **Unconditional financial audit.** Payment and refund audit events are
   written inside the same transaction as the ledger write; no caller can
   omit them.
8. **Decisions before code.** Do not implement any behaviour that depends on
   D-FIN-01, D-FIN-02, D-FIN-03, D-FIN-04 or D-FIN-05 before that decision is
   resolved (§7).

### 4.2 Security and audit

1. Server-side identity only: role, organization, branch and permissions come
   from database rows found by the session's account; never from request
   parameters, bodies, headers or cookies. Forged role headers are ignored.
2. Sessions: Argon2id; `session_version` revocation; logout, deactivation and
   revoked staff approval end sessions; CSRF on every state change; security
   headers (CSP with `'self'`, anti-framing, no-store) stay intact.
3. Business change and its audit row commit together (`commit_with` /
   `record_event`, `app/services/audit.py`); a failed audit write rolls back
   the change.
4. Customer data access stays ownership-checked inside the query (IDOR-safe).
5. Eligibility policy (D-AUTH-10, resolved 2026-11-14): `staff_approved`
   applies to STAFF only; an active ADMIN is eligible whatever
   `staff_approved` says; an inactive account never is; customers hold no
   workforce permission.
6. Never weaken a test, guard, CHECK constraint or security control to make a
   change pass.

### 4.3 Authorization state you start from

- **O3.1–O3.5 are complete and verified but inert** (AUTH-001 – AUTH-005).
  Every route still gates on `users.role` (`require_role`, `login_required`,
  `customer_required` in `app/utils/authorization.py`).
- The O3.5 policy (`app/utils/role_matrix.py`) is **not imported by any
  production module**; the runtime role-grant maps in
  `app/utils/permissions.py` are empty.
- The O3.4 resolver (`app/services/auth_context.py`) is not called by any
  route and still **rejects a stored `owner` (`unexpected_owner`) and a stored
  `manager` (`role_mismatch`)** — fail closed.
- **Route counts at the MRDR checkpoint:** 90 served (rule, method) pairs in
  total; **54 workforce pairs** (every `/staff/*` and `/admin/*` pair, mapped
  one-to-one in `ROUTE_PERMISSION`, `tests/test_permissions.py`); **36
  customer/public/shared-account pairs** that authorize by ownership and must
  keep their behaviour exactly.
- The O3.1 baseline (`tests/test_authz_baseline_routes.py`,
  `tests/test_authz_baseline_services.py`) pins today's behaviour. Change a
  pinned expectation **only on purpose**, listing every changed expectation
  and the approved decision that causes it.

### 4.4 AI separation

- `tests/test_llm.py::test_13_no_external_api_or_secret_in_the_ai_code` must
  keep passing **unchanged**: `app/services/local_llm.py` never references
  `gemini`, `api_key`, `http://`, `https://`, `requests.post` or
  `urllib.request`.
- Gemini code lives in its own module; it is never called on a core request
  path; failures and offline states degrade to an "unavailable" message only.
- AI access is Owner and Organization Admin only (AI-004); Managers, Staff and
  Customers get none.

---

## 5. Milestone execution protocol

Follow these steps for **every** milestone. Steps marked ⛔ stop for the
product owner.

| Step | What you do | Output |
| --- | --- | --- |
| 0. Preflight | `git status --short`, branch, HEAD, `origin/main`; if the milestone has a predecessor (DC2–DC11), confirm the previous milestone is closed (DC1 has none); list untracked/ignored user work you must preserve (e.g. `.agents/`). If the tree has unexpected tracked changes or HEAD diverges from the last recorded checkpoint, **stop and report** — never reset, stash, pull, rebase or switch branches yourself. | State report |
| 1. Gate check | Confirm every **blocking** decision for the milestone (§7) is resolved and recorded in the MRDR. If any is open, **stop** and list exactly which. Non-blocking decisions: propose a default for approval. | Gate report ⛔ |
| 2. Investigation | Read-only: inspect the code, tests and docs for every entry in scope; confirm the MRDR's "exists / remains" statements against the code; identify affected O3.1 baseline expectations and CI guards. | Investigation report ⛔ |
| 3. Plan | Per entry: design, files to change, migrations (with downgrade), tests to add, invariants touched, acceptance criteria restated from the MRDR, risks, and anything the MRDR leaves unspecified (as questions, not assumptions). | Plan ⛔ (approval required) |
| 4. Implement | Only the approved plan; only the milestone's entries. | Code + tests |
| 5. Verify locally | Focused tests, then affected areas, then the full SQLite suite; mutation checks for new security/financial rules (temporary edits, restored and SHA-256-verified). | Results |
| 6. Handoff | Report per §11; stop. | Handoff ⛔ |
| 7. Commit and push | **Only after explicit approval**; stage exact paths; push `main`; watch CI to completion. On failure: diagnose, report evidence, wait for approval before any fix. | Commit + CI ⛔ |
| 8. Documentation closure | Prepare (do not commit) updates to `docs/STATUS.md`, `docs/PROJECT_PROGRESS.md` and the MRDR (statuses with evidence, per MRDR §K); report the exact diff. | Closure diff ⛔ |
| 9. Closure commit | Only after approval; push; watch CI. Milestone closed. | — |

A milestone may be split into sub-milestones (as O3 was) if the product owner
approves; each sub-milestone follows the same steps.

---

## 6. Engineering rules

### 6.1 Repository hygiene

1. Inspect the actual repository before changing anything; do not rely on
   this prompt's or the MRDR's description of the code without checking.
2. Preserve all existing user work: never modify, stage, delete or overwrite
   untracked or unrelated files (`.agents/product-marketing.md` is known
   unrelated user work).
3. **Never `git add .`, `git add -A` or `git commit -a`.** Stage exact,
   approved paths only, and inspect the staged diff before committing.
4. **Never commit or push without explicit product-owner approval** for that
   specific commit. Never amend, force-push, reset, rebase or skip hooks.
5. Keep changes scoped to the active milestone. Note unrelated problems you
   find; do not fix them in passing.
6. Do not rebuild functionality that §8 lists as complete; extend it.
7. Do not modify the MRDR except as the approved closure step (MRDR §K), and
   never change an approved decision, requirement ID or scope boundary.

### 6.2 Code

1. Follow the existing layering and patterns (services own rules, locking and
   audit; constrained-string enums with named CHECKs — see
   `app/models/enums.py::enum_column`; `MappingProxyType`/frozen dataclasses
   for policy data).
2. Every schema change is an Alembic migration with a working downgrade,
   tested on SQLite and MySQL, with dialect-specific DDL where collation
   matters (see O3.3's exact-value CHECKs).
3. Money is `Decimal`/`Numeric(10,2)`; never floats.
4. New pages: CSRF on POST, server-side authorization, escaped output,
   helpful empty states, mobile-usable layout.
5. Nothing on a core path may require internet.

### 6.3 Testing and CI

1. Add tests for every acceptance criterion, including refusal/negative cases
   and concurrency where state is shared (MySQL concurrency tests where
   appropriate).
2. Run focused tests first, then the full SQLite suite before every handoff.
3. **Local environment notes:** use `.venv_new` (the old `.venv` is
   corrupted); there is no local MySQL `TEST_DATABASE_URL` and no local
   Redis, so MySQL and real-Redis evidence come from CI (fakeredis is used
   locally).
4. CI (`.github/workflows/ci.yml`) has four jobs: SQLite, MySQL 8.0 (45-minute
   timeout; recent runs used ~22–33 minutes), Redis, dependency audit. The
   MySQL job has **guard steps that require exact pass counts** for
   MySQL-only test files (concurrency 15, username collation 3, O1 6, O2 45,
   O3.3 84). Adding or removing a MySQL-only test means updating its guard in
   the same commit, with approval.
5. A milestone is not verified until its commit's CI run is green on all four
   jobs; record the run URL and commit hash.
6. Never weaken, skip or delete an existing test to get green; a deliberate
   change of expected behaviour is listed in the handoff with its approved
   reason.

### 6.4 Documentation

Update `docs/STATUS.md`, `docs/PROJECT_PROGRESS.md` and the MRDR at closure
(step 8). Fix a stale document (MRDR §H) only when the milestone touches that
area or in INT-005. Docs use CRLF in the working tree (`core.autocrlf=true`);
keep line endings consistent.

### 6.5 Evidence and status

Use the MRDR's six statuses only: `VERIFIED COMPLETE`,
`IMPLEMENTED, NOT VERIFIED`, `PARTIALLY IMPLEMENTED`,
`APPROVED, NOT STARTED`, `NOT DECIDED`, `BLOCKED`. Use its evidence levels
(MRDR §A): **E1** implementation exists · **E2** a relevant test exists ·
**E3** test body inspected and shown to exercise the acceptance criteria ·
**E4** test passed (not skipped) in CI on a named commit · **E5** end-to-end
workflow exercised · **E6** real installation verified (none exists).

An entry becomes `VERIFIED COMPLETE` only with E1 + E2 + E3 for the new tests
+ E4, recorded with test names, CI run and commit. A model, route, template,
test file or green CI run alone is never enough. Check the CI `-rs` skip list:
a skipped test is not evidence.

---

## 7. Decision gates

Never implement behaviour that depends on an unresolved blocking decision.
If you find a question the MRDR does not answer, raise it as a new decision
for the product owner; do not answer it yourself.

### 7.1 Gates per milestone (MRDR §F)

| Gate | Milestone | Blocking decisions that must be resolved first |
| --- | --- | --- |
| G1 | DC1 | D-AUTH-01, D-AUTH-02, D-AUTH-03, D-AUTH-04, D-AUTH-05, D-AUTH-06, D-AUTH-07, D-AUTH-09, D-AUTH-11 |
| G2 | DC2 | D-CUST-01, D-CUST-03, D-UX-01, D-FIN-01 |
| G3 | DC3 | D-POS-01, D-POS-02, D-POS-03, D-FIN-02 |
| G4 | DC4 | D-KIT-01, D-KIT-02 |
| — | DC5 | none new (D-UX-01 for ADMIN-016 is resolved at G2); DC1 must be complete for ADMIN-006 |
| G6 | DC6 | D-FIN-03, D-FIN-04, D-FIN-05 (D-FIN-01 and D-FIN-02 were resolved at G2/G3) |
| G7 | DC7 | D-INV-01 |
| G8 | DC8 | D-AI-01, D-AI-02, D-AI-03, D-AI-04 |
| G9 | DC9 | D-ORG-01 (open product decision); D-ORG-02, D-ORG-03 (open technical decisions — product direction already approved) |
| G10 | DC10 | D-CFG-01, D-CFG-02, D-CFG-03, D-CFG-04, D-CUST-02 (unless already resolved at G2) |
| — | DC11 | none |

A gate may resolve a decision earlier than the milestone that implements the
affected entry (G2 resolves D-FIN-01 for CUST-014/015 although FIN-005 is
built in DC6; G3 resolves D-FIN-02 for POS-005/010 although FIN-006 is built
in DC6). That changes decision timing only, not ownership.

### 7.2 Decisions outside the gates

| Decision | Status | How to handle |
| --- | --- | --- |
| D-AUTH-08 | Open, **non-blocking** | AUTH-019 proceeds with an explicit trust statement (in-process code is trusted) unless the product owner decides otherwise; raise at DC1 planning |
| D-AUTH-10 | **Resolved** 2026-11-14 | Apply as written (§4.2 item 5); do not reopen |
| D-UX-02 | Open, **non-blocking** | Propose a live-update mechanism at the planning step of the first milestone that needs it (DC2) for approval; the codebase uses meta refresh today |
| D-SCOPE-01 | Open, **non-blocking** | Raise when a milestone touches order sources; do not build delivery behaviour |
| D-NFR-01 | Open; blocks NFR-001 **validation only** | Not needed for DC1–DC11 (§10) |
| D-ORG-02, D-ORG-03 | **Product direction resolved**; technical parts open | Apply the approved direction (§9, DC9); propose the technical design at DC9 planning |

The full wording of every decision is in MRDR §G.

---

## 8. Already complete — do not rebuild

These MRDR entries are `VERIFIED COMPLETE`. Extend them where a milestone
requires; keep their tests green; change their tested behaviour only on
purpose.

| Area | Entries |
| --- | --- |
| Authentication and O3 foundations | AUTH-001, AUTH-002, AUTH-003, AUTH-004, AUTH-005 |
| Customer | CUST-001, CUST-004, CUST-005, CUST-009, CUST-011, CUST-012, CUST-017, CUST-020 |
| POS | POS-001, POS-002, POS-003, POS-004, POS-008, POS-009, POS-012, POS-013 |
| Kitchen | KITCHEN-001, KITCHEN-002 |
| Administration | ADMIN-001, ADMIN-002, ADMIN-003, ADMIN-004, ADMIN-007, ADMIN-008, ADMIN-009, ADMIN-010, ADMIN-011, ADMIN-012, ADMIN-014, ADMIN-015 |
| Finance | FIN-001 |
| Inventory | INV-002, INV-004, INV-005, INV-008 |
| AI | AI-001 |
| Organization | ORG-001, ORG-002 |
| Integration | INT-001 |

Cross-reference aliases (counted under their target, not separately):
FIN-002 → POS-008 · FIN-003 → ADMIN-010 · INV-001 → ADMIN-008 ·
ORG-003 → AUTH-008 – AUTH-018 · UX-001 → ADMIN-015 · UX-004 → ADMIN-011 ·
UX-007 → ADMIN-009.

Operational tooling that exists and is not product work: encrypted
backup/restore scripts, payment-ledger audit and reconciliation scripts,
Redis limiter (MRDR §E).

---

## 9. Milestones DC1 – DC11

Each milestone lists its entries with the **MRDR status at approval**, the
blocking inputs, and the work to deliver. The MRDR entry is the full
specification (behaviour, implementation evidence, acceptance, constraints);
read it before planning. Every milestone also has the common entry and exit
criteria below.

**Common entry criteria:** for DC2–DC11, the previous milestone closed
(closure commit pushed, CI green) — DC1 has no predecessor milestone; working
tree clean apart from known user work; the milestone's gate (§7.1) resolved
and recorded; plan approved (§5 step 3).

**Common exit criteria:** every entry in the milestone is `VERIFIED COMPLETE`
with recorded evidence, **or** has a product-owner-approved exception
recorded in the MRDR; all four CI jobs green on the implementation commit;
no invariant in §4 weakened; no new unbounded per-customer or per-order query
on a page (§10); documentation closure committed after approval.

### DC1 — O3.6 workforce authorization

**Purpose:** activate the O3.5 policy at runtime through the membership-aware
context, carefully, preserving today's behaviour except where the approved
policy deliberately changes it.

**Specific entry criteria:** gate G1 resolved (D-AUTH-01, D-AUTH-02,
D-AUTH-03, D-AUTH-04, D-AUTH-05, D-AUTH-06, D-AUTH-07, D-AUTH-09, D-AUTH-11).
G1 was resolved on 2026-11-17. Shadow evaluation was selected (D-AUTH-05):
it runs, and its disagreements are reviewed, before any enforcement.

| ID | Requirement | MRDR status | Blocking inputs | Work to deliver |
| --- | --- | --- | --- | --- |
| AUTH-006 | Global-role representation of Owner and Branch Manager | `APPROVED, NOT STARTED` | D-AUTH-01 (approved) | Implement the decided representation; adjust the resolver's expected-role rules accordingly; keep fail-closed behaviour for every other inconsistent state |
| AUTH-007 | How membership-role grants combine with compatibility grants | `APPROVED, NOT STARTED` | D-AUTH-02 (approved) | Implement the decided combination; add a test proving no role holds a permission its O3.5 policy denies (no union leakage, e.g. a Manager regaining `refunds.create`) |
| AUTH-008 | Runtime permission enforcement on routes | `BLOCKED` | AUTH-006, AUTH-007, AUTH-010, AUTH-011 | Enforce each of the **54** workforce pairs through its mapped permission via the resolved context; the **36** customer/public/shared pairs keep their behaviour exactly; update O3.1 baseline expectations only on purpose, listing each |
| AUTH-009 | Service-level authorization for the O3.1 gap findings | `BLOCKED` | AUTH-007, D-AUTH-11 (approved) | Close **all 11** `test_gap_*` findings in `tests/test_authz_baseline_services.py` — **zero** accepted (D-AUTH-11); replace each gap test with appropriate refusal/security tests; preserve legitimate behaviour for authorized actors |
| AUTH-010 | HTTP handling of `WorkforceContextError` | `APPROVED, NOT STARTED` | D-AUTH-04 (approved) | Implement the decided response; tests for every error code path that can reach a request |
| AUTH-011 | Shadow evaluation before enforcement | `APPROVED, NOT STARTED` | D-AUTH-05 (approved) | Shadow evaluation was selected by the product owner (D-AUTH-05): run it before AUTH-008 enforcement; existing authorization remains authoritative throughout (shadow decisions never grant or deny a request); record disagreements securely; review and resolve them before enforcement |
| AUTH-012 | Target-aware enforcement of R1–R3 | `BLOCKED` | AUTH-006, AUTH-008, D-AUTH-03 (direction approved; technical design with the DC1 plan), D-AUTH-09 (approved) | Enforce R1–R3 across all four target-sensitive permissions (`accounts.manage`, `organization.admins.manage`, `organization.members.manage`, `branch.members.manage`); refusal tests for every (actor, target, permission, owner-exists) combination, including the self-target rules from D-AUTH-09 |
| AUTH-013 | Enforcement of R5 (Branch Manager discount cap = staff cap) | `BLOCKED` | AUTH-006, AUTH-008, D-AUTH-03 (direction approved; technical design with the DC1 plan) | Choose the discount cap from the resolved role, not `users.role`; tests per role |
| AUTH-014 | Owner designation and transfer (R4, CLI-only) | `BLOCKED` | AUTH-006, D-AUTH-06 (approved) | CLI-only commands as decided; at most one Owner; audited; no web workflow |
| AUTH-015 | Owner recovery | `APPROVED, NOT STARTED` | D-AUTH-06 (approved) | Implement the decided recovery procedure |
| AUTH-016 | Branch Manager assignment and recognition | `BLOCKED` | AUTH-006, AUTH-008, D-AUTH-07 (approved) | Implement the decided assignment path; a Manager then holds exactly the O3.5 manager permissions |
| AUTH-017 | Workforce management UI (memberships and branch assignments) | `PARTIALLY IMPLEMENTED` | AUTH-008, AUTH-012 | UI over the existing O2 services (`app/services/organization.py`), gated by `organization.members.manage` / `branch.members.manage` with R1–R3 |
| AUTH-018 | Branch-scoped authorization | `BLOCKED` | AUTH-008 | Local single-branch form only; branch scoping of operational data is ORG-005 (DC9) |
| AUTH-019 | Policy representation once it decides access | `NOT DECIDED` | D-AUTH-08 (non-blocking) | Record the trust statement (or the decided stronger representation) when the policy starts deciding access |

**Specific exit criteria:** every changed O3.1 baseline expectation listed
with its decision; customer/public behaviour unchanged (O3.1 tests for the 36
pairs unchanged); eligibility policy (D-AUTH-10) unchanged; resolver still
fails closed for every inconsistent state other than the newly admitted
roles; mutation checks show each new refusal is load-bearing.

**Out of scope:** role-management UI (ADMIN-006, DC5); AI access (AI-004,
DC8); access-aware navigation (INT-002, DC11); branch data scoping (ORG-005,
DC9).

### DC2 — Customer workflow completion

**Specific entry criteria:** DC1 closed; gate G2 resolved (D-CUST-01,
D-CUST-03, D-UX-01, D-FIN-01). D-UX-02 is non-blocking and does **not** block
starting DC2: propose a live-update mechanism at planning, and obtain
product-owner approval of it before implementing the live-update behaviour
that depends on it (CUST-013). The other DC2 entries proceed independently
while D-UX-02 is unresolved. D-CUST-02 may also be resolved now, but CUST-006
is built in DC10.

| ID | Requirement | MRDR status | Blocking inputs | Work to deliver |
| --- | --- | --- | --- | --- |
| CUST-002 | Customer self-service password reset | `NOT DECIDED` | D-CUST-01 | Implement through the decided channel; must work with core operations offline |
| CUST-003 | Customer profile management | `APPROVED, NOT STARTED` | D-CUST-03 | Edit the decided fields; uniqueness as registration; audited; role never changeable |
| CUST-007 | In-page dish search | `IMPLEMENTED, NOT VERIFIED` | — | Add a test proving the filter and its empty state |
| CUST-008 | Server-side search and attribute filters | `APPROVED, NOT STARTED` | — | Server-side search and filters (dietary type, spice level, cuisine) without JavaScript; allow-listed values; empty state; both languages |
| CUST-010 | Session cart | `PARTIALLY IMPLEMENTED` | — | Anonymous cart survives sign-in; state the merge rule in the plan |
| CUST-013 | Live order status | `PARTIALLY IMPLEMENTED` | D-UX-02 (non-blocking) | Automatic status updates on the customer order page using the approved mechanism |
| CUST-014 | Customer payment history | `PARTIALLY IMPLEMENTED` | D-FIN-01 (decision at G2) | Show ledger refund entries to the customer; cross-order payment history view; figures from the ledger only. D-FIN-01, resolved at G2, determines the balance semantics (MRDR §G lists CUST-014 among its affected entries); FIN-005's implementation remains in DC6 |
| CUST-015 | Outstanding balance visibility | `PARTIALLY IMPLEMENTED` | D-FIN-01 | Show the per-order amount due to the customer per D-FIN-01; a customer-level total only if D-FIN-05 later approves one (FIN-007, DC6) |
| CUST-018 | Customer notifications | `NOT DECIDED` | D-UX-01 | Implement the decided channel; must not require internet for core operations |

**Out of scope:** CUST-006 (DC10); CUST-016 (DC6); FIN-005 rule enforcement
(DC6).

### DC3 — POS and staff workflow completion

**Specific entry criteria:** DC2 closed; gate G3 resolved (D-POS-01, D-POS-02,
D-POS-03, D-FIN-02); D-FIN-01 already resolved at G2.

| ID | Requirement | MRDR status | Blocking inputs | Work to deliver |
| --- | --- | --- | --- | --- |
| POS-005 | Open-order editing (add/remove items) | `APPROVED, NOT STARTED` | D-POS-03, D-FIN-01, D-FIN-02 | Edit rules as decided (statuses, kitchen visibility, re-pricing after discount/payment, stock); totals recomputed server-side; audited; ledger invariants (§4.1) intact |
| POS-006 | Order notes and special instructions | `APPROVED, NOT STARTED` | — | Length-bounded, escaped notes visible on staff detail (and the kitchen board in DC4); state order- vs item-level scope and who may enter them in the plan |
| POS-007 | Customer lookup and attribution at the POS | `NOT DECIDED` | D-POS-01 | Implement the decided attribution; walk-in orders keep working |
| POS-010 | Receipts and bill printing | `APPROVED, NOT STARTED` | D-POS-02, D-FIN-01, D-FIN-02 | Receipt per the decided contents and format; amounts from the ledger and price snapshots; reprint |
| POS-011 | Live operational updates for staff | `APPROVED, NOT STARTED` | D-UX-02 (non-blocking) | Queue and table board update without manual reload |
| POS-014 | Staff order queue pagination | `PARTIALLY IMPLEMENTED` | — | Paging/filtering that keeps every active order visible |

**Out of scope:** FIN-006 bill/split implementation (DC6); receipt
formatting/branding (UX-008, DC10).

### DC4 — Kitchen workflow completion

**Specific entry criteria:** DC3 closed (POS-006 notes exist); gate G4
resolved (D-KIT-01, D-KIT-02).

| ID | Requirement | MRDR status | Blocking inputs | Work to deliver |
| --- | --- | --- | --- | --- |
| KITCHEN-003 | Automatic refresh | `IMPLEMENTED, NOT VERIFIED` | — | Test the refresh behaviour (mechanism may change under D-UX-02) |
| KITCHEN-004 | New-order notification | `APPROVED, NOT STARTED` | D-KIT-02, D-UX-02 | Alert as decided |
| KITCHEN-005 | Kitchen-visible order notes | `BLOCKED` | POS-006 | Show notes prominently on the board |
| KITCHEN-006 | Item-level preparation status | `NOT DECIDED` | D-KIT-01 | Implement only as decided (order-level vs item-level) |
| KITCHEN-007 | Screen-appropriate kitchen layout | `IMPLEMENTED, NOT VERIFIED` | — | Layout check at the target display sizes named in the plan |

### DC5 — Admin functionality completion

**Specific entry criteria:** DC4 closed; DC1 complete (for ADMIN-006); the
operational-report list for ADMIN-013 approved at milestone start.

| ID | Requirement | MRDR status | Blocking inputs | Work to deliver |
| --- | --- | --- | --- | --- |
| ADMIN-005 | Customer management | `PARTIALLY IMPLEMENTED` | — | Customer detail view (account, orders, payments, reservations) and search |
| ADMIN-006 | Role and permission management UI | `BLOCKED` | AUTH-006, AUTH-008 (D-AUTH-07 approved) | Assign workforce roles within the approved policy and R1–R3 |
| ADMIN-013 | Operational reports | `APPROVED, NOT STARTED` | report list approved at milestone start | Build the approved reports |
| ADMIN-016 | Administrative notifications | `NOT DECIDED` | D-UX-01 | Implement the decided events and channel |
| ADMIN-017 | Paginated admin lists | `PARTIALLY IMPLEMENTED` | — | Paging/filtering for `/admin/payments` and `/admin/audit` beyond `PAGE_SIZE` |

### DC6 — Financial workflow completion

**Specific entry criteria:** DC5 closed; gate G6 resolved (D-FIN-03, D-FIN-04,
D-FIN-05); D-FIN-01/D-FIN-02 resolved earlier.

| ID | Requirement | MRDR status | Blocking inputs | Work to deliver |
| --- | --- | --- | --- | --- |
| FIN-004 | Ledger corrections and adjustments | `PARTIALLY IMPLEMENTED` | D-FIN-04 | Service, UI and authorization for `adjustment`/`correction` entries over the existing schema; reason and audit; append-only |
| FIN-005 | Post-completion order balance (one order) | `NOT DECIDED` | D-FIN-01; FIN-004 if corrections are part of the rule | Enforce the decided rule **in the service** (not only the template); tests with and without a balance; reports show any unpaid completed balance explicitly; obligation never silently lost |
| FIN-006 | Visit/table bills and split bills | `NOT DECIDED` | D-FIN-02 | Implement as decided over the per-order ledger |
| FIN-007 | Customer-level outstanding balance (aggregate across orders) | `NOT DECIDED` | D-FIN-05, FIN-005, POS-007 | Only if D-FIN-05 approves one; derived from per-order ledger state, never stored independently |
| FIN-008 | Consistent financial figures across interfaces | `PARTIALLY IMPLEMENTED` | — | Cross-interface consistency test; fix the "Unpaid" badge wording gap for ledger-only fully refunded orders |
| FIN-009 | Financial reporting for refunds/corrections | `PARTIALLY IMPLEMENTED` | FIN-004 | Reports include corrections/adjustments |
| CUST-016 | Customer-initiated payment (incl. partial) | `NOT DECIDED` | D-FIN-03 | Only if D-FIN-03 approves it; otherwise close as an owner-approved exception |

### DC7 — Inventory completion

**Specific entry criteria:** DC6 closed; gate G7 resolved (D-INV-01).

| ID | Requirement | MRDR status | Blocking inputs | Work to deliver |
| --- | --- | --- | --- | --- |
| INV-003 | Stock movement history view | `IMPLEMENTED, NOT VERIFIED` | — | Content test; paging for long histories |
| INV-006 | Inventory and ingredient-usage reports | `APPROVED, NOT STARTED` | D-INV-01 (for any valuation) | Stock-level and usage reports |
| INV-007 | Ingredient costs and stock valuation | `NOT DECIDED` | D-INV-01 | Only if approved |

### DC8 — Hybrid AI integration

**Specific entry criteria:** DC7 closed; DC1 complete (Owner/Organization
Admin recognized); gate G8 resolved (D-AI-01, D-AI-02, D-AI-03, D-AI-04).

| ID | Requirement | MRDR status | Blocking inputs | Work to deliver |
| --- | --- | --- | --- | --- |
| AI-002 | Gemini provider integration | `APPROVED, NOT STARTED` | D-AI-01, D-AI-02 | Separate module; timeouts; never on a core path; failures never break a page; key never logged or shown |
| AI-003 | AI provider configuration and AI-disabled mode | `APPROVED, NOT STARTED` | D-AI-02 | Disabled by default; disabled hides AI features |
| AI-004 | Owner/Admin-only AI access | `BLOCKED` | AUTH-006, AUTH-008 | Permission-gated; denial tests for every other role |
| AI-005 | Restaurant-scoped system instructions | `APPROVED, NOT STARTED` | AI-002 | Every request confined to this restaurant's business assistance |
| AI-006 | Business, sales, menu and operational insights | `APPROVED, NOT STARTED` | AI-002, D-AI-01 | Only the data D-AI-01 allows leaves the premises |
| AI-007 | Usage metering (tokens, requests, model and provider records) | `APPROVED, NOT STARTED` | — | New table + migration; recorded even on failure; visible to Owner/Admin |
| AI-008 | Cost estimates in USD and NPR | `NOT DECIDED` | D-AI-03 | Per the decided price table and exchange-rate source |
| AI-009 | Graceful offline behaviour | `APPROVED, NOT STARTED` | — | Tests with the provider unreachable or no key |

**Specific exit criteria:** `test_13` unchanged and passing; Qwen path
unchanged (AI-001 tests green); `docs/AI.md` and `docs/SECURITY.md` updated in
this milestone (MRDR DOC-11).

### DC9 — Applicable local organization/branch completion

**Specific entry criteria:** DC8 closed; gate G9 resolved — D-ORG-01 (product)
and the technical parts of D-ORG-02 and D-ORG-03.

**Approved product direction to apply (do not reopen):** organization-level
shared customer identity — customers do not need unrelated accounts per
branch; the organization owns the identity foundation; branch access and data
visibility stay controlled. Optional organization-level shared menu
categories/templates — branches keep their local menu configuration and
availability; no branch can unintentionally overwrite another's local
decisions. **Local foundations only; no HQ synchronization** (§3.2).

| ID | Requirement | MRDR status | Blocking inputs | Work to deliver |
| --- | --- | --- | --- | --- |
| ORG-004 | Organization and branch information in the admin interface | `APPROVED, NOT STARTED` | AUTH-008 | Read-only view gated by `organization.view` |
| ORG-005 | Branch data scoping | `NOT DECIDED` | D-ORG-01 | Implement only as decided |
| ORG-006 | Organization-level shared customer identity foundation | `APPROVED, NOT STARTED` | D-ORG-02 (technical), AUTH-008 | Local foundation per the approved direction and the approved technical design; no behaviour change for today's single-branch customers |
| ORG-007 | Optional organization-level shared menu templates | `APPROVED, NOT STARTED` | D-ORG-03 (technical) | Templates per the approved direction; every branch-local menu decision and availability flag stays branch-controlled in all tests |

### DC10 — Restaurant configuration and UX

**Specific entry criteria:** DC9 closed; gate G10 resolved (D-CFG-01,
D-CFG-02, D-CFG-03, D-CFG-04, and D-CUST-02 unless resolved at G2); POS-010
receipts exist (for UX-008).

| ID | Requirement | MRDR status | Blocking inputs | Work to deliver |
| --- | --- | --- | --- | --- |
| UX-002 | Branding and logo | `APPROVED, NOT STARTED` | — | Validated upload (type/size), safe storage, shown in header and receipts |
| UX-003 | Currency configuration | `NOT DECIDED` | D-CFG-01 | As decided |
| UX-005 | Menu display settings | `NOT DECIDED` | D-CFG-02 | As decided |
| UX-006 | Reservation slot configuration | `APPROVED, NOT STARTED` | — | Stored, validated, audited slot settings; existing bookings unaffected; double-booking guarantees preserved |
| UX-008 | Receipt formatting | `BLOCKED` | POS-010, D-POS-02 | Format receipts per D-POS-02 |
| UX-009 | Language preferences | `PARTIALLY IMPLEMENTED` | D-CUST-02 (per-account preference) | Per-account preference if decided |
| UX-010 | Operational settings | `NOT DECIDED` | D-CFG-03 | As decided |
| UX-011 | Installation and onboarding experience | `PARTIALLY IMPLEMENTED` | D-CFG-04 | Guided first-run experience as decided |
| UX-012 | Responsive staff, admin and kitchen interfaces | `PARTIALLY IMPLEMENTED` | — | Audit and fix at tablet and phone widths |
| UX-013 | Helpful errors and empty states | `IMPLEMENTED, NOT VERIFIED` | — | Review every list/form; tests for empty states |
| CUST-006 | Nepali user-interface text | `NOT DECIDED` | D-CUST-02 | Translate the interface as decided |
| CUST-019 | Responsive customer interface | `PARTIALLY IMPLEMENTED` | — | Remaining customer pages to the M6.2 standard |

### DC11 — Cross-product integration and development closure

**Specific entry criteria:** DC10 closed.

| ID | Requirement | MRDR status | Blocking inputs | Work to deliver |
| --- | --- | --- | --- | --- |
| INT-002 | Access-aware navigation | `BLOCKED` | AUTH-008 | Navigation from the same permission source that gates routes |
| INT-003 | Live dashboard updates | `APPROVED, NOT STARTED` | D-UX-02 | Using the approved mechanism |
| INT-004 | Cross-role financial and stock consistency checks | `APPROVED, NOT STARTED` | — | Integration tests across interfaces; extend the INT-001 end-to-end flow to DC2–DC8 behaviour |
| INT-005 | Documentation reconciliation | `APPROVED, NOT STARTED` | — | Correct or mark historical every MRDR §H conflict (DOC-01 – DOC-13) |
| INT-006 | Final deferred-work list | `APPROVED, NOT STARTED` | — | Review MRDR §I; hand over to the later phases, including the NFR-001 validation plan |

**Specific exit criteria:** the campaign completion definition (§12) is met.

---

## 10. NFR-001 obligations

NFR-001 — Minimum customer capacity — is `APPROVED, NOT STARTED` and has **no
DC milestone by design**. The approved target is **at least 1,000 registered
customer accounts** with realistic order history. **1,000 concurrent users is
not a requirement**; concurrency, throughput, response-time and resource
targets are undefined (D-NFR-01). Nothing has been measured; never claim the
target is met.

In every milestone:

1. Introduce no unbounded per-customer or per-order query on a page or API;
   paginate or bound new lists.
2. State any capacity-relevant change in the plan (step 3) and the handoff.
3. Known obstacles (POS-014, ADMIN-017) are fixed in DC3 and DC5.

DC11 (INT-006) hands the validation plan — targets per D-NFR-01, a ≥ 1,000
account dataset on MySQL 8.0, a repeatable load test on representative branch
hardware, `EXPLAIN` plans for the heavy queries, recorded results — to the
performance phase. Measuring it is not required to close this campaign.

---

## 11. Reporting

Every handoff, closure and stop report contains:

1. **Repository state:** branch, HEAD, `origin/main`, `git status --short`,
   staged files (should be none until approved), and explicit confirmation
   that unrelated user work (e.g. `.agents/`) was preserved and untouched.
2. **Files changed:** exact paths, new/modified/deleted, with a diff stat.
3. **Entries:** for each entry in scope, the status before → after and the
   evidence (E-levels, test names, CI run, commit).
4. **Tests run:** exact commands and results (passed / skipped / failed);
   mutation checks with their results and SHA-256 restoration.
5. **CI:** run URL, commit hash, per-job result and totals; anything skipped
   that matters.
6. **Invariants:** confirmation that §4 holds, or the approved, listed
   exceptions; changed O3.1 baseline expectations with their decisions.
7. **Decisions and blockers:** what remains open, what you need from the
   product owner.
8. **Deviations** from the approved plan, with reasons.
9. Nothing committed or pushed unless approved, stated explicitly.

Progress is reported as status counts per section and per milestone — never
as an overall completion percentage (MRDR §K).

---

## 12. Campaign completion

The campaign is complete when MRDR §J holds — summarized:

1. every MRDR §D entry is `VERIFIED COMPLETE` or has a product-owner-approved
   exception with its reason;
2. every MRDR §G decision is resolved or explicitly deferred;
3. every approved requirement is implemented with tests passing in CI on
   SQLite and MySQL 8.0;
4. customer, staff/POS, kitchen and admin workflows are connected end to end
   (INT-001 extended; INT-004 green);
5. no in-scope feature is silently omitted;
6. deferred work is recorded and handed over (INT-006);
7. NFR-001 is carried forward with its validation plan (§10);
8. the MRDR is up to date.

Comprehensive QA, penetration testing, capacity work, production deployment
and the pilot belong to the later phases.

---

## Appendix A. Requirement index

Generated from MRDR v1.0.4 (the file pinned above). Every MRDR requirement ID
with its status and primary milestone. "Alias" rows are cross-references
counted under their target.

| ID | Requirement | MRDR status | Primary milestone |
| --- | --- | --- | --- |
| AUTH-001 | Global-role authentication, sessions and portals | `VERIFIED COMPLETE` | done |
| AUTH-002 | Permission catalog and evaluation helpers (O3.2) | `VERIFIED COMPLETE` | done |
| AUTH-003 | Membership role storage and backfill (O3.3) | `VERIFIED COMPLETE` | done |
| AUTH-004 | Membership-aware authorization context resolver (O3.4) | `VERIFIED COMPLETE` | done |
| AUTH-005 | Workforce permission policy (O3.5) | `VERIFIED COMPLETE` | done |
| AUTH-006 | Global-role representation of Owner and Branch Manager | `APPROVED, NOT STARTED` | DC1 |
| AUTH-007 | How membership-role grants combine with compatibility grants | `APPROVED, NOT STARTED` | DC1 |
| AUTH-008 | Runtime permission enforcement on routes | `BLOCKED` | DC1 |
| AUTH-009 | Service-level authorization for the O3.1 gap findings | `BLOCKED` | DC1 |
| AUTH-010 | HTTP handling of `WorkforceContextError` | `APPROVED, NOT STARTED` | DC1 |
| AUTH-011 | Shadow evaluation before enforcement | `APPROVED, NOT STARTED` | DC1 |
| AUTH-012 | Target-aware enforcement of R1–R3 | `BLOCKED` | DC1 |
| AUTH-013 | Enforcement of R5 (Branch Manager discount cap = staff cap) | `BLOCKED` | DC1 |
| AUTH-014 | Owner designation and transfer (R4, CLI-only) | `BLOCKED` | DC1 |
| AUTH-015 | Owner recovery | `APPROVED, NOT STARTED` | DC1 |
| AUTH-016 | Branch Manager assignment and recognition | `BLOCKED` | DC1 |
| AUTH-017 | Workforce management UI (memberships and branch assignments) | `PARTIALLY IMPLEMENTED` | DC1 |
| AUTH-018 | Branch-scoped authorization | `BLOCKED` | DC1 |
| AUTH-019 | Policy representation once it decides access | `NOT DECIDED` | DC1 |
| CUST-001 | Customer registration, sign-in and password change | `VERIFIED COMPLETE` | done |
| CUST-002 | Customer self-service password reset | `NOT DECIDED` | DC2 |
| CUST-003 | Customer profile management | `APPROVED, NOT STARTED` | DC2 |
| CUST-004 | Menu browsing, categories and dish detail | `VERIFIED COMPLETE` | done |
| CUST-005 | English and Nepali menu content | `VERIFIED COMPLETE` | done |
| CUST-006 | Nepali user-interface text | `NOT DECIDED` | DC10 |
| CUST-007 | In-page dish search | `IMPLEMENTED, NOT VERIFIED` | DC2 |
| CUST-008 | Server-side search and attribute filters | `APPROVED, NOT STARTED` | DC2 |
| CUST-009 | Dietary preferences and recommendations | `VERIFIED COMPLETE` | done |
| CUST-010 | Session cart | `PARTIALLY IMPLEMENTED` | DC2 |
| CUST-011 | Checkout with server-side pricing and tax | `VERIFIED COMPLETE` | done |
| CUST-012 | Order history, detail and customer cancellation | `VERIFIED COMPLETE` | done |
| CUST-013 | Live order status | `PARTIALLY IMPLEMENTED` | DC2 |
| CUST-014 | Customer payment history | `PARTIALLY IMPLEMENTED` | DC2 |
| CUST-015 | Outstanding balance visibility | `PARTIALLY IMPLEMENTED` | DC2 |
| CUST-016 | Customer-initiated payment (incl. partial) | `NOT DECIDED` | DC6 |
| CUST-017 | Reservations | `VERIFIED COMPLETE` | done |
| CUST-018 | Customer notifications | `NOT DECIDED` | DC2 |
| CUST-019 | Responsive customer interface | `PARTIALLY IMPLEMENTED` | DC10 |
| CUST-020 | Customer dashboard | `VERIFIED COMPLETE` | done |
| POS-001 | Staff dashboard | `VERIFIED COMPLETE` | done |
| POS-002 | Staff order entry (dine-in and takeaway) | `VERIFIED COMPLETE` | done |
| POS-003 | Table assignment and table board | `VERIFIED COMPLETE` | done |
| POS-004 | Order workflow (status transitions) | `VERIFIED COMPLETE` | done |
| POS-005 | Open-order editing (add/remove items) | `APPROVED, NOT STARTED` | DC3 |
| POS-006 | Order notes and special instructions | `APPROVED, NOT STARTED` | DC3 |
| POS-007 | Customer lookup and attribution at the POS | `NOT DECIDED` | DC3 |
| POS-008 | Payment collection (full and partial) | `VERIFIED COMPLETE` | done |
| POS-009 | Authorized discounts | `VERIFIED COMPLETE` | done |
| POS-010 | Receipts and bill printing | `APPROVED, NOT STARTED` | DC3 |
| POS-011 | Live operational updates for staff | `APPROVED, NOT STARTED` | DC3 |
| POS-012 | Staff sold-out control | `VERIFIED COMPLETE` | done |
| POS-013 | Staff reservation handling | `VERIFIED COMPLETE` | done |
| POS-014 | Staff order queue pagination | `PARTIALLY IMPLEMENTED` | DC3 |
| KITCHEN-001 | Kitchen display queue | `VERIFIED COMPLETE` | done |
| KITCHEN-002 | Preparation status, timestamps and stats | `VERIFIED COMPLETE` | done |
| KITCHEN-003 | Automatic refresh | `IMPLEMENTED, NOT VERIFIED` | DC4 |
| KITCHEN-004 | New-order notification | `APPROVED, NOT STARTED` | DC4 |
| KITCHEN-005 | Kitchen-visible order notes | `BLOCKED` | DC4 |
| KITCHEN-006 | Item-level preparation status | `NOT DECIDED` | DC4 |
| KITCHEN-007 | Screen-appropriate kitchen layout | `IMPLEMENTED, NOT VERIFIED` | DC4 |
| ADMIN-001 | Admin dashboard | `VERIFIED COMPLETE` | done |
| ADMIN-002 | Account management (list, deactivate, reactivate, reset code) | `VERIFIED COMPLETE` | done |
| ADMIN-003 | Staff invitation and onboarding | `VERIFIED COMPLETE` | done |
| ADMIN-004 | Staff approval and revocation | `VERIFIED COMPLETE` | done |
| ADMIN-005 | Customer management | `PARTIALLY IMPLEMENTED` | DC5 |
| ADMIN-006 | Role and permission management UI | `BLOCKED` | DC5 |
| ADMIN-007 | Menu and category management | `VERIFIED COMPLETE` | done |
| ADMIN-008 | Ingredient and recipe management | `VERIFIED COMPLETE` | done |
| ADMIN-009 | Table management | `VERIFIED COMPLETE` | done |
| ADMIN-010 | Payments view and refunds | `VERIFIED COMPLETE` | done |
| ADMIN-011 | Tax and discount-cap settings | `VERIFIED COMPLETE` | done |
| ADMIN-012 | Sales reports | `VERIFIED COMPLETE` | done |
| ADMIN-013 | Operational reports | `APPROVED, NOT STARTED` | DC5 |
| ADMIN-014 | Audit history view | `VERIFIED COMPLETE` | done |
| ADMIN-015 | Restaurant profile | `VERIFIED COMPLETE` | done |
| ADMIN-016 | Administrative notifications | `NOT DECIDED` | DC5 |
| ADMIN-017 | Paginated admin lists | `PARTIALLY IMPLEMENTED` | DC5 |
| FIN-001 | Payment ledger as the only payment writer | `VERIFIED COMPLETE` | done |
| FIN-002 | Multiple partial payments per order | alias → POS-008 | — |
| FIN-003 | Refunds against a specific payment | alias → ADMIN-010 | — |
| FIN-004 | Ledger corrections and adjustments | `PARTIALLY IMPLEMENTED` | DC6 |
| FIN-005 | Post-completion order balance (one order) | `NOT DECIDED` | DC6 |
| FIN-006 | Visit/table bills and split bills | `NOT DECIDED` | DC6 |
| FIN-007 | Customer-level outstanding balance (aggregate across orders) | `NOT DECIDED` | DC6 |
| FIN-008 | Consistent financial figures across interfaces | `PARTIALLY IMPLEMENTED` | DC6 |
| FIN-009 | Financial reporting for refunds/corrections | `PARTIALLY IMPLEMENTED` | DC6 |
| INV-001 | Ingredients and recipes | alias → ADMIN-008 | — |
| INV-002 | Stock movements (purchase, restock, waste, adjustment) | `VERIFIED COMPLETE` | done |
| INV-003 | Stock movement history view | `IMPLEMENTED, NOT VERIFIED` | DC7 |
| INV-004 | Automatic deduction on completed sales | `VERIFIED COMPLETE` | done |
| INV-005 | Low-stock indicators | `VERIFIED COMPLETE` | done |
| INV-006 | Inventory and ingredient-usage reports | `APPROVED, NOT STARTED` | DC7 |
| INV-007 | Ingredient costs and stock valuation | `NOT DECIDED` | DC7 |
| INV-008 | Consistent stock calculation | `VERIFIED COMPLETE` | done |
| AI-001 | Local Qwen recommendation explanations | `VERIFIED COMPLETE` | done |
| AI-002 | Gemini provider integration | `APPROVED, NOT STARTED` | DC8 |
| AI-003 | AI provider configuration and AI-disabled mode | `APPROVED, NOT STARTED` | DC8 |
| AI-004 | Owner/Admin-only AI access | `BLOCKED` | DC8 |
| AI-005 | Restaurant-scoped system instructions | `APPROVED, NOT STARTED` | DC8 |
| AI-006 | Business, sales, menu and operational insights | `APPROVED, NOT STARTED` | DC8 |
| AI-007 | Usage metering (tokens, requests, model and provider records) | `APPROVED, NOT STARTED` | DC8 |
| AI-008 | Cost estimates in USD and NPR | `NOT DECIDED` | DC8 |
| AI-009 | Graceful offline behaviour | `APPROVED, NOT STARTED` | DC8 |
| ORG-001 | Installation, organization and branch identity (O1) | `VERIFIED COMPLETE` | done |
| ORG-002 | Memberships and branch assignments (O2) | `VERIFIED COMPLETE` | done |
| ORG-003 | Workforce permission integration | alias → AUTH-008 – AUTH-018 | — |
| ORG-004 | Organization and branch information in the admin interface | `APPROVED, NOT STARTED` | DC9 |
| ORG-005 | Branch data scoping | `NOT DECIDED` | DC9 |
| ORG-006 | Organization-level shared customer identity foundation | `APPROVED, NOT STARTED` | DC9 |
| ORG-007 | Optional organization-level shared menu templates | `APPROVED, NOT STARTED` | DC9 |
| UX-001 | Restaurant profile | alias → ADMIN-015 | — |
| UX-002 | Branding and logo | `APPROVED, NOT STARTED` | DC10 |
| UX-003 | Currency configuration | `NOT DECIDED` | DC10 |
| UX-004 | Tax configuration | alias → ADMIN-011 | — |
| UX-005 | Menu display settings | `NOT DECIDED` | DC10 |
| UX-006 | Reservation slot configuration | `APPROVED, NOT STARTED` | DC10 |
| UX-007 | Table configuration | alias → ADMIN-009 | — |
| UX-008 | Receipt formatting | `BLOCKED` | DC10 |
| UX-009 | Language preferences | `PARTIALLY IMPLEMENTED` | DC10 |
| UX-010 | Operational settings | `NOT DECIDED` | DC10 |
| UX-011 | Installation and onboarding experience | `PARTIALLY IMPLEMENTED` | DC10 |
| UX-012 | Responsive staff, admin and kitchen interfaces | `PARTIALLY IMPLEMENTED` | DC10 |
| UX-013 | Helpful errors and empty states | `IMPLEMENTED, NOT VERIFIED` | DC10 |
| INT-001 | Customer → staff → kitchen → payment → report flow | `VERIFIED COMPLETE` | done |
| INT-002 | Access-aware navigation | `BLOCKED` | DC11 |
| INT-003 | Live dashboard updates | `APPROVED, NOT STARTED` | DC11 |
| INT-004 | Cross-role financial and stock consistency checks | `APPROVED, NOT STARTED` | DC11 |
| INT-005 | Documentation reconciliation | `APPROVED, NOT STARTED` | DC11 |
| INT-006 | Final deferred-work list | `APPROVED, NOT STARTED` | DC11 |
| NFR-001 | Minimum customer capacity | `APPROVED, NOT STARTED` | none (validated in the performance phase, §10) |

---

## Appendix B. Known MRDR inconsistency

None open. The one inconsistency found while cross-checking for this prompt
(D-ORG-01's "Affects" column listing AUTH-018) has been corrected in
MRDR v1.0.1.
