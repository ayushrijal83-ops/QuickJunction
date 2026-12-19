# Quick Junction RMS v1 — final completion report

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**2026-11-21**, updated the same day after DC15 (the browser pass).
Phase 1 (RMS) only. HQ was not started. Nothing was committed, pushed or
deployed; no production data was touched.

**Repository state:** HEAD `af7105d`, branch `main`, **0 staged**, working
tree **189 changed paths** (114 modified, 75 untracked — including this
report, the HQ handoff, `scripts/http_smoke.py` and
`tests/test_capacity_probe_safety.py`). Migration head `c3a9e5d17f64`, 26
revisions, linear, single base `abf997064564`.

---

## 1. The answer, stated plainly

**RMS v1 development is complete for every requirement that does not depend
on an owner decision, and it is now verified on the production database
engine.** It is **not** 100 % of the register, and it is **not**
production-ready. Those are three separate claims and this report keeps them
separate.

| Claim | Status |
| --- | --- |
| **Development complete** (approved, non-blocked scope) | **Yes** — 105 of 125 requirements built; the other 20 are open decisions, not unfinished code |
| **Technically verified** (automated, both engines) | **Yes, locally** — SQLite **5,175 passed** on the current tree, MySQL 8.0.46 **5,176 passed** as of DC14, 0 failed on either. The MySQL suite has not been re-run since DC15–DC17; the migration chain on MySQL has (§3) |
| **Verified in CI** | **No** — nothing is committed, so CI has never run this work |
| **Pilot-ready** | **No** — D-POS-02's statutory receipt fields are unresolved |
| **Production-ready** | **No** — see §6 |
| **Rendered in a browser** | **Yes, at one viewport** — Chrome, 1265 x 575 CSS px, 23 pages across four roles, the admin console in both themes, console clean throughout. It found one real defect (#53), now fixed. **Not** at 390 px, 768 px or 1920 px |
| **Physically hardware-tested** | **No** — no printer, no device, no wall display |

---

## 2. What changed since the last report

The previous report (`docs/RMS_DEVELOPMENT_COMPLETION_REPORT.md`, DC12)
closed development for all non-blocked scope on SQLite. Two milestones
followed.

### DC13 — D-POS-02, in part (owner decision, 2026-11-20)

The owner decided two of its three questions. **The order id is the bill
number** — no invoice sequence, no gapless numbering; tests assert that no
table, column or sequence anywhere allocates one, so the declined option is
proven absent rather than assumed absent. **Both 58 mm and 80 mm thermal
rolls** are supported, chosen per installation, with the print page box sized
to each roll's *printable* width rather than the paper width — a thermal head
cannot reach the edge of the roll, and the right-hand column of a bill is
every money value on it. A parametrised test renders both widths and asserts
the same information appears in each.

**Its third question was deliberately left open** and is the pilot blocker:
which tax identification or other statutory fields a Nepali bill must carry.
Nothing was invented and no compliance claim is made anywhere.

### DC14 — MySQL 8.0 verification (2026-11-21)

The largest standing risk in the project, closed. **It was runnable all
along:** the previous session recorded it as "blocked on credentials" after
checking for a MySQL service and for client binaries on `PATH`. Both checks
were too narrow — a disposable `quick_junction_test` database already existed
with full privileges for the application account, and the backup tooling
already looks for `mysqldump` in the MySQL install folder. Nothing had to be
installed or provisioned.

**The run found nine genuine defects. Two were in product code, and meant
the entire campaign could not be deployed on MySQL at all:**

* **#44 — the S1 owner-slot migration refused every MySQL database.** MySQL
  returns `information_schema` CHECK text with its string literals escaped,
  so the migration's quoted-token regex never matched its own allow-list and
  it aborted, reporting a schema it "does not recognise", on correct
  databases. This revision is the first after the last MySQL-verified head:
  it had never run there once.
* **#45 — `ai_usage_events` could not be downgraded on MySQL.** It dropped an
  index that backs a foreign key; MySQL refuses (error 1553).

Both had passed on SQLite indefinitely. Seven further findings are recorded
as known issues #46–#50 and #52, including a DC13 CHECK that was
case-insensitive on MySQL, test-schema leakage between modules, four
`@mysql_only` tests that could never have passed, and — the one worth
singling out — **a test that was demonstrating a CHECK rather than the Owner
slot it claimed to prove** (#49), a false positive rather than a failure.

**One finding is left open because it is a product question, not a defect:**
`ingredients.name` uniqueness means different things on the two engines, so a
SQLite installation holding both `'Rice'` and `'rice'` cannot be migrated to
MySQL (#51, **D-INV-02**).

### DC15 — the browser pass (2026-11-21)

The last gap that needed neither hardware, credentials nor an owner
decision. DC14 recorded a browser run as attempted and impossible — the
extension was not connected. It was connected here, so it was run: Chrome,
a throwaway seeded SQLite database, the development server, at the
browser's own viewport of **1265 x 575 CSS px**.

A customer signed in, browsed, added to the cart, checked out and **placed
order #1**; staff worked the queue, the kitchen board, the floor plan and
the order page; the **receipt rendered at both paper widths**; an admin
opened ten pages in **both** themes. **Zero console messages of any kind**
across the whole pass.

**It found the defect it existed to find.** Nine KPI tiles on
`/admin/reports/operations` were rendering as **40 px slivers with their
labels clipped** — `ORDERS PREPARED` as `OR PRI` — with the same latent
fault in three more templates. `.qj-kpi` carries `container-type:
inline-size` so a money value is sized against its own tile; that
containment also removes the tile from intrinsic-width calculation, so in a
bare flex row it collapses to its padding. The stylesheet already carried
the cure, scoped to two page regions only.

**Every template rendered valid HTML and every test passed throughout.**
The DC10 structural audit asks whether a table can overflow and whether
anything is pinned too wide; a collapsed tile is neither. `http_smoke.py`
got HTTP 200 and the right title, because the markup was never wrong. This
is the clearest answer available to the question of what a structural audit
cannot do, and it is why "no browser run" was worth carrying as a risk.

Fixed as `.qj-kpi-row` and guarded by a test that walks each template's
nesting (known issue **#53**, closed the day it was found).

**What it did not establish:** no page has been laid out at 390 px, 768 px
or 1920 px. Three routes to another viewport were tried and all three
failed — the window will not resize, a same-origin iframe is blocked by the
application's own anti-framing header, and a sized `window.open` is blocked
without a user gesture. Recorded, with the procedure, in
`docs/TECHNICAL_RISKS.md` section 6.

### DC16 — capacity measured on the production engine (2026-11-21)

`scripts/capacity_probe.py` **refused any target but SQLite**, so NFR-001's
evidence came entirely from an engine the product does not run on — and
D-NFR-01, when the owner answers it, would have been answered against the
wrong database. The probe now also accepts a MySQL database whose name ends
in `_test`, the rule the rest of the project already enforces, and both
runs exist at the approved scale.

**The two engines agree to within about 1 %.** The twelve-month sales
report costs **193.80 ms on SQLite and 195.66 ms on MySQL 8.0.46**; page 50
of the staff queue costs the same as page 1 on both; everything else is
single-digit or low-double-digit milliseconds. Full table in
`docs/TECHNICAL_RISKS.md` §2.

That agreement is the useful part. It **confirms DC12's correction of its
own performance analysis** — the report's remaining cost is the ~35,000
`Totals.add` calls in Python, not the database, because two different
databases do not land within 2 ms of each other by accident. And it retires
an assumption this project's documents have leaned on for weeks: that
SQLite figures stood in for MySQL ones. They did. That is now measured
rather than hoped.

The MySQL run found **two defects in the probe itself**: it did not drop a
shared `*_test` schema before recreating it, and **it printed the database
password** in its first line of output — harmless on SQLite, whose URL
carries no credentials, and not harmless in a script whose whole output is
written to be pasted into a report. Both fixed, with
`tests/test_capacity_probe_safety.py` (20 tests) now guarding the gate of
the most destructive script in the repository.

**It is still not a capacity claim.** D-NFR-01 is undecided, so there is no
target to compare any of it against.

### DC17 — known issue #13 (2026-11-21)

The last open known issue that needed neither a decision, nor credentials,
nor hardware. `migrations/env.py` took Flask-SQLAlchemy's **deprecated**
`get_engine()` on every migration, which the pinned 3.1.1 reports and 3.2
removes.

**The issue as recorded was half wrong, and the correction is the useful
part.** It would *not* have broken on 3.2: the Flask-Migrate template's own
fallback catches the `AttributeError` the removal raises. What was true is
narrower — the deprecated path ran every time, emitting a warning that
hides the next one. Established by running the chain under
`-W error::DeprecationWarning` rather than by reading the code.

Fixed by preferring `db.engine`, keeping the legacy call as the fallback.
Re-verified clean under `-W error` on **both engines**, including the full
26-revision chain from empty on MySQL 8.0.46, plus downgrade and
re-upgrade. Two guards, both mutation-checked. Flask-SQLAlchemy 3.2 itself
is still not installed and not tested; the pin is unchanged.

---

## 3. Test evidence

| Run | Result |
| --- | --- |
| **Full suite, SQLite** (Python 3.10) — **the current tree** | **5,175 passed, 95 skipped, 1 xfailed, 0 failed**, exit 0. 5,271 collected, which is DC14's 5,151 passed plus exactly the **24 tests DC15–DC17 added** (2 + 20 + 2), plus the unchanged 95 skips and 1 xfail. *(pytest's one-line summary was lost from the captured output; the counts here are from the per-test progress characters, one per test, cross-checked against `--collect-only`, with exit 0 confirming no failure.)* |
| Full suite, SQLite — DC14 | 5,151 passed, 95 skipped, 1 xfailed, 0 failed (10 m 56 s) |
| **Full suite, MySQL 8.0.46** — DC14 | **5,176 passed, 70 skipped, 1 xfailed, 0 failed** (1 h 06 m). **Not re-run after DC15–DC17**, whose changes are a stylesheet rule, five templates, `migrations/env.py` and three test modules; the migration chain *was* re-run on MySQL (below) |
| Schema matches the models after migrating | 3 passed |
| Campaign migration tests (MySQL) | 76 passed, 22 skipped, 1 xfailed |
| Payment-ledger concurrency, real row locks (MySQL) | 53 passed |
| Backup and restore drills (MySQL) | 48 passed — real `mysqldump` → restore round trips among them |
| CI guards (MySQL) | concurrency 15 · collation 3 · O1 6 · O2 45 · O3.3 84 · **campaign migrations 76/22/1 (new)** |
| **Real HTTP over a running server** | **55 checks, all passed** (`scripts/http_smoke.py`), clean server log — re-run on the DC17 tree, still 55/55 |
| **Browser, Chrome** (DC15) | 23 pages, four roles, admin console in both themes, **zero console messages**; found defect #53 |
| **Migration chain under `-W error::DeprecationWarning`** (DC17) | SQLite upgrade · downgrade · re-upgrade, and the full 26-revision chain from empty on **MySQL 8.0.46** — all clean |
| **Capacity probe** (DC16) | 1,000 customers / 10,000 orders / 365 days, medians of 5, on **SQLite and MySQL 8.0.46**; engines agree to within ~1 % |

Every skip carries a stated reason and is listed with `-rs`: SQLite-only
cases and known issue #32 (full downgrade to base on MySQL). The campaign
migrations previously had **no CI guard at all** — which is precisely why
#44 and #45 survived — and now have one.

**Migration paths exercised:** upgrade, downgrade and re-upgrade, on both
engines, including partial-failure injection and rerun-to-clean-schema for
the owner-slot revision.

---

## 4. Definition of done, item by item

| # | Criterion | Verdict |
| --- | --- | --- |
| 1 | All approved RMS v1 requirements implemented | **Met** for non-blocked scope: 105/125. The 20 remaining are open decisions |
| 2 | Every requirement has traceable evidence | **Met** — `docs/RMS_FEATURE_INVENTORY.md`, reconciled row-for-row with `docs/VERIFICATION_CHECKLIST.md` |
| 3 | All required regression tests pass | **Met** — 0 failed on both engines |
| 4 | Migrations verified in supported environments | **Met** — SQLite and MySQL 8.0.46, locally. **Not** in CI |
| 5 | No known critical or high-severity defect unresolved | **Met** — #44 and #45 were exactly that, and are fixed. **#53** (DC15, the collapsed KPI tiles) and **#13** (DC17, the deprecated migration engine) were found and closed after that line was first written: neither is critical, and both are listed rather than absorbed. #51 is open but is a product question, not a defect |
| 6 | Security and financial invariants verified | **Met at the application level** — ledger concurrency under real MySQL row locks (53), 27 permissions, every route in the authorization baseline. DC15 added browser-level evidence for the headers: the CSP breaks no page (zero console messages anywhere) and the anti-framing header was confirmed by being hit. **Privilege separation is still not verified**, and DC16's `SHOW GRANTS` shows this installation's runtime account does hold DDL — attempted and refused for want of an admin credential, not skipped |
| 7 | Installation, backup and restore documented and tested | **Partly** — real dump→restore round trips pass on MySQL; a full operator drill on a deployed installation has not been done |
| 8 | Outstanding decisions resolved or formally deferred | **Met** — 37 open decisions (27 until 2026-12-19, when Group 4 added six legal and operations decisions, then four QR-ordering decisions), each with question, options, recommendation and consequences in `docs/DECISIONS_PENDING.md` (the figure read 21 until 2026-11-22; see that document's dated correction — the count was wrong, no decision changed) |
| 9 | Hardware, legal, deployment and pilot dependencies distinguished | **Met** — classes C/D/E in the checklist; §6 below |
| 10 | All authoritative documents agree | **Met** — register, checklist, inventory, status, progress, risks, readiness, deployment and the HQ handoff updated together. DC15–DC17 also reconciled four that had drifted: `TECHNICAL_RISKS.md` rated MySQL verification High in its summary table while the section below said closed; `RELEASE_READINESS.md` still listed it among the missing evidence; NFR-001 carried a "capacity has never been measured" bullet above two measurement sections; and the earlier `RMS_DEVELOPMENT_COMPLETION_REPORT.md` now carries a superseded-by banner naming exactly which of its statements are out of date |

---

## 5. What is deliberately not built

**20 requirements**, each blocked on a named decision, listed in
`docs/VERIFICATION_CHECKLIST.md` class C: ADMIN-016 · AI-008 · CUST-002 ·
CUST-006 · CUST-016 · CUST-018 · FIN-006 · FIN-007 · INV-007 · KITCHEN-006 ·
NFR-001 · ORG-005 · ORG-006 · ORG-007 · POS-007 · UX-003 · UX-005 · UX-009 ·
UX-010 · UX-011.

Each was re-checked: none can be built without choosing on the owner's
behalf — a currency, a notification channel, a valuation method, a price
table, a capacity target, a branch-scoping rule.

---

## 6. Production readiness — not established

**Quick Junction is not production-ready, and this report does not claim it
is.** What is now true is narrower and worth stating precisely: the software
is development-complete for approved scope and passes its own tests on the
engine it will run on.

Missing, and each is evidence rather than code:

* **D-POS-02's statutory receipt fields** — the one decision with a deadline.
  Needs a Nepal tax authority or a qualified accountant. A bill already
  handed to a customer cannot be corrected.
* **CI has never run this work** — nothing is committed.
* **No privilege-separation run** — the MySQL verification used a single
  account holding every privilege.
* **No capacity claim** — D-NFR-01 is undecided. The figures themselves are
  no longer the gap: DC16 taught the probe MySQL and measured both engines
  at the approved scale, and they agree to within 1 %. What is missing is a
  target to compare them against, and a run on representative hardware
  under real concurrency.
* **No narrow-width run.** The browser pass is done — and it was worth
  doing, since it found #53 — but at one viewport only, the browser's own
  1265 px. Nothing has been laid out at 390 px, 768 px or 1920 px, and the
  three routes to another viewport that were tried all failed
  (`docs/TECHNICAL_RISKS.md` §6). A phone is the display most of the
  customer journey will actually use.
* **No live Gemini call, no device, no printer, no deployed installation, no
  pilot.**

With D-POS-02's statutory fields confirmed and the campaign committed and
green in CI, the honest description becomes **"ready for a supervised
pilot"**.

---

## 7. Exact actions that need the owner

1. **Approve or decline the commit.** 189 paths, nothing staged;
   `docs/PROPOSED_COMMITS.md` has the breakdown with exact paths. Until this
   happens CI cannot verify anything, and the MySQL evidence above stays
   local.
2. **D-POS-02, part 3** — the statutory receipt fields. The pilot blocker.
3. **D-INV-02** (new) — is `'Rice'` the same ingredient as `'rice'`? Cheap
   now; risks a failed SQLite→MySQL upgrade if left.
4. **The other 19 decisions** in `docs/DECISIONS_PENDING.md`; several are
   confirmations of what is already built and cost nothing.
5. **D-NFR-01** — without it no capacity or readiness claim is possible.
6. **A Gemini API key** (AI-002) and **devices/printer** for the four class-E
   requirements, when a pilot is scheduled.
7. **A MySQL administrator credential** (`QJ_MYSQL_ADMIN_PASSWORD`), which
   would close risk §4 in one run. The live privilege-separation drill was
   **attempted in DC16 and refused by the server**: the account available
   here holds only `USAGE ON *.*` and cannot `CREATE USER`. While there,
   running `scripts/db_setup.py narrow-runtime` would also strip the
   `CREATE`/`DROP`/`ALTER` grants that `SHOW GRANTS` shows the runtime
   account still has on the application database.
8. **A browser window that can be made narrow** — nothing more. The DC15
   pass covered one desktop viewport because this environment's window
   would not resize, iframes are refused by the application's own
   anti-framing header, and sized popups are blocked. Someone dragging a
   window edge on their own machine closes the last software-only gap in
   `docs/TECHNICAL_RISKS.md` §6.

---

## 8. RMS v1 scope is frozen

No further RMS feature work is proposed. HQ was not started and must not be
built inside this codebase; the boundary, the prerequisites and what HQ owns
versus what each installation owns are in `docs/HQ_HANDOFF.md`.
