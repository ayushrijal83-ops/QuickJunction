# Quick Junction RMS — what remains before the pilot

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**Compiled 2026-11-22, at the close of the UI completion mission.**

This is a **reading** of the repository's own documentation, not a new
plan. Every line traces to a document already in `docs/`, and nothing here
has been decided, resolved or started on the owner's behalf. Where a
document and reality disagreed, this pass checked reality and says so.

**Sources.** `docs/DECISIONS_PENDING.md` (the open decisions — see the
counting note in Group 2; the documents disagree between 21 and 27, and
this one does not pick a side),
`docs/PRODUCTION_READINESS.md` (the go-live gate),
`docs/STATUS.md` (open known issues), `docs/TECHNICAL_RISKS.md`,
`docs/DEPLOYMENT_AND_PILOT.md`, `docs/MYSQL_VERIFICATION.md`,
`docs/RMS_FINAL_COMPLETION_REPORT.md` and `docs/HQ_HANDOFF.md`.

**The scope of RMS v1 is frozen.** `docs/RMS_FINAL_COMPLETION_REPORT.md`
§8 and `docs/HQ_HANDOFF.md` both say so. Nothing below is a new feature
except where an owner decision would create one, and those are marked as
the owner's call.

**The UI is also frozen** as of today —
`docs/UI_REDESIGN_FINAL_REPORT.md` Appendix A. **No item below is UI
styling work.**

---

## How to read the four groups

The brief that produced this document asked for four kinds of remaining
work to be kept apart, because conflating them is how a project convinces
itself it is nearly finished:

| Group | What it is | Can engineering clear it alone? |
| --- | --- | --- |
| **1 — Pilot blockers** | A real restaurant cannot trade until this is resolved | **No** for the first item; the rest need hardware or credentials |
| **2 — Owner decisions** | Product questions with no technical blocker | **No.** The owner decides |
| **3 — Technical verification gaps** | Code exists; proof that it works in the real environment does not | Partly — the rest needs an environment |
| **4 — Optional future scope** | Named, costed, and explicitly not approved | Not applicable |

---

# Group 1 — Pilot blockers

## 1.1 · Statutory receipt fields — **the one true blocker**

**Source:** `docs/DECISIONS_PENDING.md` D-POS-02, Group 1.
**Status: unresolved, deliberately, by the owner.**

Two of D-POS-02's three parts were answered on 2026-11-20 and are built:
the **bill number** (the order id *is* the bill number) and the **printer
paper width** (58 mm / 80 mm, configurable per installation, both verified
rendering again today). The third is open:

> **Which tax identification or other legally required fields must a
> Nepali receipt carry?**

Until that is answered, a restaurant using Quick Junction could trade on a
receipt that is missing a legally required field. **This is not an
engineering task.** The receipt template and its service layer are built
and tested; adding a field is small. Knowing *which* field is the blocker.

**Preserved exactly as the register states it — not resolved here, and no
field invented.**

## 1.2 · No production deployment exists

**Source:** `docs/STATUS.md` known issue #28; `docs/DEPLOYMENT_AND_PILOT.md`.

The deployment document was written on 2026-11-20 and carries the service
definition, reverse proxy, TLS, health probes, a pilot checklist and a
smoke test. **None of it has been executed.** No server is provisioned, no
TLS certificate obtained, no Redis deployed, no restaurant installed.

Needs: a host, a domain, a certificate and someone with access.

## 1.3 · Redis is required by the rate limiter and is deployed nowhere

**Source:** `docs/STATUS.md` known issue #5; `docs/SECURITY.md` §22.6, §22.9.

The shared Redis limiter is built and CI-verified against a real
`redis:7.4` (runs `43231240136`). Seven routes use it. **No Redis server
exists in any environment**, so every deployment would fall back to
per-worker in-memory limiting — which, with more than one worker, is not
the control the security documentation claims. `TRUSTED_PROXY_COUNT` must
also be set behind a proxy.

## 1.4 · Backups are tooling, not an operation

**Source:** `docs/STATUS.md` (backup entry); `docs/PRODUCTION_READINESS.md` P1–P6.

`scripts/backup_database.py` and `scripts/restore_database.py` exist, are
encrypted by default, checksum-verified, and their drills ran for real on
MySQL 8.0 in CI. What does **not** exist: anything that runs a backup
unattended, any success/failure alerting, any off-machine copy, any key
escrow, any disaster-recovery runbook, and any drill against a real
installation — because there is no real installation.

A pilot that cannot be restored is not a pilot.

---

# Group 2 — Owner decisions

**Source:** `docs/DECISIONS_PENDING.md`. Recommendations are reproduced
from its own summary table; **none is answered here.**

> **A counting discrepancy, reported rather than resolved.**
> `docs/DECISIONS_PENDING.md` has **27 decision sections** — 1 in Group 1,
> 6 in Group 2 and **20** in Group 3 (`grep -c "^## D-"`). But its own
> introductory table says Group 3 holds **14**, giving the total of **21**
> that `docs/STATUS.md` also quotes. The body and the summary table agree
> with each other at 27; the intro table and `STATUS.md` agree with each
> other at 21.
>
> Nothing here picks a side: the sections are real and enumerated below,
> and whether six of them were meant to be folded together, withdrawn or
> counted differently is the owner's record to correct. **It does not
> change what is blocked** — Group 1 still holds exactly one decision.

### 2.1 · Six confirmations of what is already built
`D-POS-03` (open-order editing) · `D-AI-01` (what data may reach Gemini) ·
`D-AI-02` (how the key is stored) · `D-AI-04` (model and usage limits) ·
`D-KIT-02` (kitchen alert form) · `D-FIN-04` (who may record corrections).

These cost nothing to answer and leave working code formally unapproved
until they are. **`D-FIN-04` is the one the register advises *against*
confirming as built** — it recommends restricting corrections to
Admin/Owner, which is a behaviour change, not a rubber stamp.

### 2.2 · Two that gate a claim rather than a feature
- **`D-NFR-01` — capacity targets.** `docs/PRODUCTION_READINESS.md` C2 is
  measured on *both* engines and the figures agree to within ~1 %, but
  without a target there is nothing to compare them to, so no readiness
  claim can be made. Cheapest decision with the largest documentation
  effect.
- **`D-INV-02` — is "Rice" the same ingredient as "rice"?** The register
  flags this as the exception to "nothing is blocked": unanswered, it
  risks a **failed SQLite→MySQL upgrade**, because MySQL's default
  collation is case-insensitive and SQLite's is not. Known issue #51.
  Recommendation on file: case-insensitive names.

### 2.3 · Eighteen that create new scope
`D-INV-01` · `D-FIN-02` · `D-FIN-03` · `D-FIN-05` · `D-POS-01` ·
`D-CUST-01` · `D-CUST-02` · `D-KIT-01` · `D-UX-01` · `D-AI-03` ·
`D-ORG-01` · `D-ORG-02` · `D-ORG-03` · `D-CFG-01` · `D-CFG-02` ·
`D-CFG-03` · `D-CFG-04` · `D-SCOPE-01`.

(Eighteen here plus `D-NFR-01` and `D-INV-02` in §2.2 is the 20 sections
Group 3 actually contains — see the note above.)

**Nothing is blocked by these.** The application is complete and
self-consistent without them. The register's own advice stands: *if you
answer only one thing, answer D-POS-02.*

---

# Group 3 — Technical verification gaps

Code exists; proof in the real environment does not.

### 3.1 · O3 authorization is deliberately not enforced
**Source:** `docs/STATUS.md` "Next planned milestone"; `docs/PROJECT_PROGRESS.md` O3.5.

O3.1–O3.5 are done and CI-verified. O3.6's shadow mode shipped (`e472ef0`)
and AUTH-006 landed in `af7105d` — the current HEAD. **Enforcement
(AUTH-008) is intentionally off** and must stay off until the
shadow-mode disagreement log has been reviewed and approved. Its own open
questions (the global role of an Owner or Manager, whether role grants add
to or replace compatibility grants, HTTP handling of
`WorkforceContextError`) are listed in `docs/PROJECT_PROGRESS.md` "O3.5".

**This is the largest unfinished engineering thread in the repository**,
and it is waiting on a review, not on code.

### 3.2 · Database privilege separation is proven only by mocks
**Source:** `docs/STATUS.md`; `docs/PRODUCTION_READINESS.md` S10.

M7.3 built the DML-only runtime account and the separate migrator account.
The **live drill has never run** — it was skipped in CI for want of
`QJ_MYSQL_ADMIN_PASSWORD`. Installations created before M7.3 keep their DDL
grants until an operator runs the opt-in `db_setup.py narrow-runtime`,
which nothing does automatically.

### 3.3 · MySQL coverage is local, not CI
**Source:** `docs/MYSQL_VERIFICATION.md`.

The suite was re-run against the disposable MySQL 8.0.46 in this mission
and **all steps passed** — 5,284 passed · 70 skipped · 1 xfailed · 0
failed, head `c3a9e5d17f64`, five CI guards at their exact counts. Still
outstanding from that document's own note: it is **not in CI**, it does
not exercise the `qj_app`/`qj_migrator` privilege split, and the sales
report has not been re-timed on MySQL.

Also open: **known issue #32** — a full downgrade to base still fails on
MySQL for the pre-M10 revisions.

### 3.4 · Accessibility: the half a machine cannot do
**Source:** `docs/UI_REDESIGN_FINAL_REPORT.md` §A3.

The automated audit is clean on 98 page/theme combinations. Not done, and
not claimable: **a screen-reader pass** (NVDA/JAWS/VoiceOver are not
available here), **alt-text quality**, and **text set over photography**
(150 elements). No WCAG conformance claim is made.

### 3.5 · No device, printer or wall display
**Source:** `docs/TECHNICAL_RISKS.md` §6.

The POS is measured and screenshotted at 390 and 768 px but has never been
touched by a finger; the receipt renders at both widths but has never been
through a thermal printer; the kitchen board has never been read from two
metres.

### 3.6 · Smaller open items
From `docs/STATUS.md`: checkout idempotency has no idempotency key (#4);
logout revokes every session of the account (#26a); the test fixture keeps
one app context per test, so identity can leak between simulated users
(#29); no ingredient costs (#36); recommendation-engine limits (#14–18);
local-LLM limits (#20a, #21–24, #27); 13 AI-stack dependency advisories,
unchanged and report-only, with the runtime audit clean.

### 3.7 · The POS "Create order" button after a recoverable error — **fixed (UI state only)**
*Updated 2026-11-23; this section previously said "deliberately not
fixed", which stopped being true.*

**Defect.** When `place_staff_order` raised a recoverable `CheckoutError`
(commonest case: a dine-in order with no table), the route re-rendered
with `review=False`; the quantities survived but the "Create order" button
vanished, because the template gates it on `view`.

**Fix.** `app/routes/staff_orders.py`, the `except CheckoutError` branch,
now re-renders with `review=True` (still HTTP 409). It is UI state only:
`checkout` rolls back before raising, so nothing is written to resume from
or duplicate, and `build_cart_view` is the same read-only projection the
Review path already calls. `view.has_unavailable` still hides the button
when an item has gone off the menu.

**Evidence.** `tests/test_m3_staff_orders.py` — the basket and key come
back; the refusal writes no order and no `ORDER_CREATED` audit row (exactly
one `ORDER_CREATION_FAILED`); a retry after fixing the table creates
exactly one order; an unavailable item still withholds the key. No
financial, lifecycle or server contract changed.

**Still open and separate:** checkout has no idempotency key (known issue
#4), so a double-tap on a *successful* submit is not covered by this fix.
It is measured on real devices in `docs/HARDWARE_VERIFICATION_PROCEDURE.md`
row 2.4 and is an owner/POS decision, not a UI one.

---

# Group 4 — Optional future scope (explicitly not approved)

Named so they are not mistaken for gaps: visit/table tabs and split bills
(FIN-006, D-FIN-02) · customer-level outstanding balances (D-FIN-05) ·
customer-initiated payment (CUST-016, D-FIN-03) · customer lookup at the
POS (POS-007, D-POS-01) · self-service password reset (CUST-002,
D-CUST-01) · item-level preparation status (KITCHEN-006, D-KIT-01) ·
notification channels (CUST-018, ADMIN-016, D-UX-01) · Nepali interface
and per-account language (CUST-006, UX-009, D-CUST-02) · configurable
currency (UX-003) · menu display settings (UX-005) · guided first-run
onboarding (UX-011) · ingredient costing and stock valuation (INV-007,
D-INV-01) · AI cost estimates (AI-008, D-AI-03).

**Excluded by decision, not pending** (`docs/STATUS.md`): loyalty schemes ·
delivery fleet management · procurement · payroll · accounting
integrations · a customer chatbot · **the HQ platform**.

---

# The shortest honest path to a pilot

In order, because each genuinely unblocks the next:

1. **Answer D-POS-02's statutory receipt fields.** Nothing else in Group 1
   is a decision, and no amount of engineering substitutes for it.
2. **Answer `D-INV-02`** before any installation migrates SQLite→MySQL.
3. **Review the O3 shadow-mode disagreement log** and decide whether
   AUTH-008 enforcement is switched on for the pilot or stays off.
4. **Provision the pilot host**: server, TLS, Redis, MySQL, and the
   `qj_app`/`qj_migrator` split — then run the live privilege drill that
   has only ever been mocked.
5. **Make backups an operation**: schedule, alert, copy off-machine, escrow
   the key, write the restore runbook, and rehearse it against the pilot
   installation.
6. **Set a capacity target (`D-NFR-01`)** so the measurements already taken
   can be judged.
7. **Spend one day on real hardware**: a phone, a counter tablet, a thermal
   printer and the kitchen screen. Everything about the UI has now been
   measured; none of it has been *used*.

Items 1–3 need the owner. Items 4–5 need hardware and credentials. Item 7
needs a room with the actual equipment in it.

---

## What this document deliberately does not do

- It does not resolve a single owner decision, or invent a product
  requirement.
- It does not restate the statutory receipt question as answerable by
  engineering. It is not.
- It does not call an environment limitation a completed verification.
- It does not begin any of the work above, and it does not begin HQ.

---

# Mission progress checklist — 2026-11-23

Persistent record for the post-UI-freeze completion mission. Nothing is
removed from the groups above; this table records what was *verified in
this pass* and what is still open. Status words: **DONE** (evidence cited),
**OWNER** (needs the owner's decision), **EXTERNAL** (needs infrastructure,
credentials or a professional), **HARDWARE** (needs the physical device),
**PROCEDURE** (written, not yet performed).

| Item | Class | Status | Evidence / what is needed |
| --- | --- | --- | --- |
| D-POS-02 part 3 — statutory receipt fields | Pilot blocker / OWNER+EXTERNAL | **OPEN, unchanged** | No field was added or guessed. Needs written confirmation from the Nepal Inland Revenue Department or a qualified Nepali accountant of exactly: (a) whether the seller's PAN/VAT registration number must print; (b) whether a VAT-registered restaurant must print VAT as a separate line and at what rate; (c) whether a prescribed bill format or gapless series applies to a restaurant of this size/turnover; (d) whether billing software must be registered or certified; (e) retention rules for the printed/stored bill. This project cannot answer these by inspection. |
| D-INV-02 — case-insensitive ingredient names | OWNER | **OPEN** | The decision is unanswered, so no normalisation was implemented. The read-only detector `scripts/check_mysql_upgrade_safety.py` (tests: `tests/test_mysql_upgrade_safety.py`) finds case-colliding names *before* an upgrade; it makes no choice about what to do with them. Owner must pick option 1, 2 or 3 in `docs/DECISIONS_PENDING.md`. |
| POS "Create order" button after recoverable error | Implementation | **DONE** | §3.7; `tests/test_m3_staff_orders.py`. |
| Decision-register counts (21 vs 27) | Documentation | **DONE** | 27 sections = 1 + 6 + 20, every heading has a stable `D-…` id; `tests/test_decision_register.py` pins the counts and the quoting documents. |
| O3 shadow-mode review | Verification | **DONE (code review); operational evidence EXTERNAL** | See "O3 review findings" below. Enforcement (AUTH-008) stays off; the disagreement log needs real traffic to review. |
| Privilege-separation drill | Infrastructure | **PROCEDURE** | `docs/PRIVILEGE_DRILL_PROCEDURE.md`. **Not performed**: this machine has no `TEST_DATABASE_URL` or `QJ_MYSQL_ADMIN_PASSWORD`. A defect was fixed on the way (below). |
| Backup / restore / ledger audit | Operational | **PROCEDURE + prior drill** | `docs/BACKUP_AND_RECOVERY_RUNBOOK.md` already carries the runbook and a 2026-11-22 drill record. Still missing: scheduling, alerting, off-machine copy, key escrow, a drill on a real installation. |
| Hardware (58/80 mm printers, devices, kitchen screen, LAN, power) | HARDWARE | **PROCEDURE** | `docs/HARDWARE_VERIFICATION_PROCEDURE.md`. **Nothing performed**; no hardware is available. |
| Hosting, TLS, Redis, monitoring, deployment | EXTERNAL | **OPEN** | Not provisioned; deliberately not started (no purchase, DNS or deployment). |
| Capacity target (D-NFR-01) | OWNER | **OPEN** | |
| Accessibility screen-reader pass | HARDWARE | **OPEN** | |

## Defect found and fixed in this pass

`tests/test_db_privilege_check.py::test_the_checker_contains_no_privilege_changing_statement`
**failed** in the full suite. The privilege checker (new, untracked) parses
`SHOW GRANTS` output, so `GRANT` legitimately appears in its regexes, and the
test scanned raw source text for that word. The test was replaced by a
stricter one that walks the syntax tree and asserts the script can send
**exactly two statements** — `SELECT CURRENT_USER()` and
`SHOW GRANTS FOR CURRENT_USER()` — and reaches the database no other way.
This is not a weakened check: the old one could be passed by renaming a
word; the new one cannot be passed by a script that executes a `GRANT`.
A comment in the script was also reworded.

## O3 review findings (code review of `app/services/authz_shadow.py`)

| Question | Answer, from the code |
| --- | --- |
| What does it observe? | For each workforce route (73 method/rule pairs), what the approved membership-role policy would answer vs. what `require_role` on `users.role` answered. |
| Does it change production behaviour? | No: the authoritative decision is made first and is never altered by the shadow result; the return value has no effect on authorization. |
| Does it write? | Only one `authz_shadow_disagreement` audit row per *disagreement*, committed before the view body runs. Agreement writes nothing. |
| Are comparison results trustworthy? | Fails closed on any untrusted membership state; compatibility grants are not unioned in; `HEAD` is mapped to `GET`. Caveat: for Owner/Manager accounts every workforce request is a *known, expected* disagreement (the legacy gate lists only STAFF and ADMIN), so the log must be read with that filter or it will look alarming. |
| Are errors observable? | Internal errors write no audit row and log a warning with the account id only. An empty log therefore does not by itself prove coverage; the review CLI prints the shadowed-route count beside the result to guard against that reading. |
| Operator review? | `flask authz disagreements [--days N] [--limit N]` (`app/cli.py`) groups the log and splits it by direction; it cannot switch enforcement on. |
| Duplicate-action / inconsistent-state risk? | Low: the rollback in the error path discards only shadow work because the view has not run. **Residual risk, not changed:** one audit row per disagreeing request means a busy Owner/Manager account can grow the audit table without bound; no de-duplication or retention is applied. Worth a retention decision before real traffic. |

Not done: no live traffic exists, so there is no real disagreement log to
review, and **no claim is made that enforcement is safe to enable**.

## Test evidence for this pass (2026-11-23)

| Run | Command | Result |
| --- | --- | --- |
| Full SQLite suite, after the last code edit | `.venv_new\Scripts\python -m pytest -p no:cacheprovider` | **exit 0 — 5,341 passed · 95 skipped · 1 xfailed · 0 failed** (5,437 collected, 24 m 45 s) |
| First run in this pass (before the fix above) | same, with `-x` | stopped at 1 failure: `test_db_privilege_check.py::…no_privilege_changing_statement` — fixed |
| MySQL suite | — | **NOT RUN.** No `TEST_DATABASE_URL`, no disposable MySQL reachable from this session. The last MySQL result (5,284 passed · 70 skipped · 1 xfailed, `docs/MYSQL_VERIFICATION.md`) is **historical** and predates this pass. |
| Privilege drill, hardware, backup drill on a real install | — | **NOT RUN** — see the checklist above. |

No commit, push, deployment, migration or production-data access occurred.
