# Quick Junction HQ — handoff from RMS v1

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**2026-11-21, revised the same day after DC15–DC17. RMS v1 is frozen; HQ
is the next project.** This document is
the boundary: what HQ must own centrally, what each restaurant installation
keeps, and the seams RMS already has for it.

**HQ must not be built inside this codebase.** RMS is a local-first,
single-branch application and that property is load-bearing, not incidental
(§4). HQ is a separate service with its own repository, database and release
cycle.

---

## 1. The one invariant HQ must not break

**A restaurant must keep trading with no internet.** Taking orders, printing
a bill, recording a payment, deducting stock, seating a table and signing in
all work today with the network unplugged, because the database is local and
nothing in a request path calls out.

This is the constraint every HQ design decision has to be checked against.
Concretely, HQ must never become a dependency of:

* authentication or authorization — permissions resolve from local
  membership rows (`app/utils/permissions.py`, `AuthContext`);
* order, payment or inventory writes — the payment ledger is the local
  authority for money and nothing else may write it;
* receipt printing;
* any page a customer or staff member loads during service.

Anything HQ needs must therefore be **asynchronous and recoverable**: the
installation keeps working while disconnected, and reconciles later. The AI
assistant is the existing model for this — it is the only internet-dependent
feature, it is optional, and the application degrades to "AI unavailable"
rather than failing.

---

## 2. The seams that already exist

These were built for the local organization/branch model (O1/O2). They are
not HQ features, and nothing in RMS anticipates HQ behaviour — but they are
where HQ attaches.

| Seam | Where | What HQ can rely on |
| --- | --- | --- |
| **Installation identity** | `app/models/installation.py` — `organizations`, `branches`, `installation` (one row, id = 1) | Each installation already knows its organization and its branch, offline, from first migration |
| **Stable public identifiers** | `public_id` on organization and branch — a locally generated UUID, set once on insert | A durable identifier HQ can key on that does not change and does not need HQ to exist |
| **A reserved HQ identifier** | `hq_id` on both `organizations` and `branches`: nullable, unique, opaque string, **NULL until a branch is linked** | The link field is already in the schema. Its format was deliberately left undecided — HQ defines it |
| **Membership-based authorization** | `organization_memberships`, `branch_assignments`, 27 permissions (9 organization-scoped, 18 branch-scoped) | A central actor should be modelled as a **membership**, not a new access path or a bypass |
| **The Owner slot** | `uq_organization_memberships_one_owner` — at most one Owner per organization, enforced by a unique index on a generated column | Ownership is already a first-class, enforced concept |
| **Append-only evidence** | `payment_ledger_entries`, `audit_logs`, `ai_usage_events` | Three records designed to be read and shipped, never mutated — the natural basis for any upload |

**What is deliberately absent:** no operational table carries a branch id,
and nothing references the identity tables. The whole database belongs to one
branch. **This is not multi-tenancy and must not be retrofitted into one**
inside RMS; a multi-branch query model belongs in HQ, over data HQ has
collected.

---

## 3. What HQ owns, and what the installation owns

| Concern | Owner | Notes |
| --- | --- | --- |
| Menu, prices, tax rate, discounts | **Installation** | Orders snapshot price and tax at the time of sale; a central price push must never rewrite history |
| Orders, payments, refunds, the ledger | **Installation** | The local ledger is authoritative. HQ may *read* copies; HQ must never write money |
| Inventory and stock movements | **Installation** | Exactly-once deduction at completion is a local invariant |
| Staff accounts, roles, memberships | **Installation**, with HQ able to propose | An HQ-initiated change must arrive as a membership change, subject to the same permissions |
| Restaurant profile, receipt paper width | **Installation** | Hardware and local identity |
| Organization and branch registry | **HQ** | Which branches exist, their `hq_id`, their status |
| Subscriptions, licensing, entitlements | **HQ** | Must fail *open* for core operations — an expired subscription may not stop a restaurant trading mid-service. Decide what it *does* gate |
| AI provider keys, plans and quotas | **HQ** (issuing), **installation** (enforcing) | `ai_usage_events` already records every attempt locally, with no prompt text. HQ can meter from it |
| Updates and release channels | **HQ** | Migrations must stay forward-only and idempotent; see §5 |
| Monitoring and health | **HQ** | Pull or push summaries, never a liveness dependency |
| Backups | **Installation**, HQ may verify | Local `mysqldump`-based tooling exists |

---

## 4. Integration requirements

1. **Outbound-only, store-and-forward.** The installation initiates; HQ does
   not need to reach in. This survives NAT, dynamic IPs and domestic
   broadband, which is what a restaurant has.
2. **Idempotent uploads keyed on `public_id` plus a local row id.** The three
   append-only tables make this natural; retries must be safe.
3. **Authenticated per installation**, with a credential that can be rotated
   and revoked without a redeploy, and whose absence degrades gracefully.
4. **Clock scepticism.** Local timestamps come from the local database
   (`app/utils/clock.py`); HQ must not assume synchronised clocks when
   ordering events across branches.
5. **Schema version negotiation.** An installation may be several releases
   behind. HQ must accept older payload shapes or refuse clearly, never
   half-apply.
6. **No prompt or answer text, ever**, in anything AI-related — that rule
   exists in `app/models/ai_usage.py` for a reason and HQ inherits it.
7. **Privacy.** `audit_logs` holds IP addresses and `customers` hold personal
   data. Decide what may leave the premises *before* building the upload.
   Audit retention **exists** as `flask audit retention` (known issue #8,
   closed 2026-11-20) but is deliberately **CLI-only and unscheduled**, so
   on an installation where nobody runs it the log grows without bound --
   HQ should assume an arbitrarily long local history rather than a
   90-day one.

---

## 5. Prerequisites before HQ development starts

**Decisions (in `docs/DECISIONS_PENDING.md`):**

* **D-ORG-01 (ORG-005)** — branch-scoped data separation. The single
  biggest one: it determines whether anything ever needs a branch id.
* **D-ORG-02 (ORG-006)** — shared customer identity across branches.
* **D-ORG-03 (ORG-007)** — shared menu templates and what a local override
  means.

These three are exactly what HQ depends on, which is why they were not
guessed during RMS. Answering them is the first HQ task, not an RMS one.

**Engineering state:**

* **The RMS campaign must be committed and green in CI.** As of this
  document it is uncommitted (**189 changed paths** at HEAD `af7105d`), so CI
  has never run it. HQ should not be built against an unverified base.
* **A pilot should have happened.** HQ designed against a system that has
  actually traded will be a different and better design. D-POS-02's statutory
  receipt fields block the pilot.
* **D-INV-02** should be answered before any central menu or ingredient
  sharing is designed — ingredient-name uniqueness currently means different
  things on SQLite and MySQL (known issue #51).

---

## 6. What RMS v1 leaves HQ, concretely

* A local-first application that is development-complete for approved scope
  and passes its full suite on SQLite **and** on MySQL 8.0.46 — the exact
  counts are in `docs/RMS_FINAL_COMPLETION_REPORT.md` §3, which is kept
  current; they rose again in DC15–DC17.
* Every page **rendered in a real browser** (DC15), at one desktop viewport,
  with a clean console. Narrow-width and device layout are still unproven,
  which matters to HQ only if it ever serves a page of its own.
* 26 linear migrations, head `c3a9e5d17f64`, verified on both engines.
* An enforced permission model with 27 permissions and four membership roles,
  and an acceptance matrix of 108 cases.
* Identity, `public_id` and a reserved, unused `hq_id` on both organization
  and branch — the link field, waiting.
* Three append-only records suitable for upload.
* 21 open product decisions, each written up with options, a recommendation
  and consequences, so none has been silently resolved.

**RMS v1 is closed. HQ is the next project, in its own repository.**
