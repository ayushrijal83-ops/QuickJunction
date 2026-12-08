# Quick Junction RMS — development completion report

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**2026-11-20. Phase 1 (RMS development) only.** HQ was not started and no
production action was taken. Nothing was staged, committed, pushed or
deployed; HEAD is still `af7105d`.

> **Superseded by `docs/RMS_FINAL_COMPLETION_REPORT.md`.** This report
> closed development on SQLite at DC12 and is kept as the record of that
> position; one row (§5, gate 8) was later amended with DC14's MySQL
> result. Four milestones have happened since and are **not** reflected in
> the text below: **DC13** (D-POS-02 in part), **DC14** (MySQL 8.0
> verification), **DC15** (the browser pass) and **DC16–DC17** (capacity on
> MySQL; known issue #13). Where this document and the final report
> disagree, the final report is current. In particular §7's "no MySQL
> verification at this head, no browser or device check" is **out of
> date**: MySQL was verified in DC14 and a browser pass was run in DC15.
> No printer, no device, no deployment and no pilot remain correct.

---

## 1. The headline, stated plainly

**RMS development is complete for every requirement that is not waiting on a
product decision.** It is **not** 100% of the register, and saying otherwise
would mean either guessing at 20 open decisions or marking unbuilt things
done.

| | Count | |
| --- | ---: | --- |
| Requirements with their own register entry | **125** | plus 5 cross-referenced ids = 130 |
| **Implemented in the working tree** | **105** | classes A, B, D, E |
| — locally verified (SQLite) | 76 | class A |
| — implemented, awaiting your review / CI | 24 | class B |
| — implemented, needs a credential to verify | 1 | class D — AI-002 |
| — implemented, needs a device or printer | 4 | class E |
| **Deliberately not built: decision open** | **20** | class C |

**105 of 125 are built. The other 20 are questions, not unfinished code.**
No feature is half-built and reported as finished.

Per-feature evidence: `docs/RMS_FEATURE_INVENTORY.md` (generated from the
register, agrees with `docs/VERIFICATION_CHECKLIST.md` row for row).

---

## 2. What this campaign (DC12) actually changed

The instruction was not to treat the 125-row register as a ceiling, so this
was a **code-level sweep**, not another checklist pass.

**First, the negative result, which is itself evidence.** The whole
application greps clean for `TODO`, `FIXME`, `XXX`, `HACK`, "not
implemented", "coming soon" and "stub" (one hit: a comment about how tests
stub the AI transport). No `href="#"`, no empty `href`, no `onclick`. No
orphan template, no unused form, no unreferenced script, no unregistered
blueprint — all 24 are registered and all 71 templates are referenced.
**There is no half-written code hiding in the tree**, so the findings below
came from comparing intent against behaviour, not from finding abandoned
work.

### 2.1 Sales-report performance — addressed (this was mandated)

`app/services/sales.py::_rows` replaced **three correlated scalar
subqueries** (~30,000 executions per twelve-month report) with **one grouped
aggregate** over `payment_ledger_entries`.

Equivalence was proven **before** the production code was touched: both
queries were run over a disposable 10,000-order database and compared row by
row across four ranges — identical throughout, including the
NULL-versus-zero distinction on all 1,793 orders with no payment, which is
what decides whether an order counts as paid.

| | before | after |
| --- | --- | --- |
| `_rows`, twelve months | 254 ms | 153 ms |
| `totals_for`, twelve months | 247 ms | **91 ms** |
| `build_report`, twelve months | 250 ms | 232 ms |

**Two corrections to my own earlier finding.** The 778 ms figure included
cold query-compilation — warm, the report was already ~250 ms. And the
subqueries were *a* cause, not *the* cause: `Totals.add` runs ~35,000 times
because each completed order joins four breakdown buckets and sometimes a
fifth. That remainder is deliberately left in Python, with the reasoning
recorded at the call site rather than hidden.

### 2.2 Customer order history was unbounded — fixed

`orders.history` called `list_orders_for_user`, whose own docstring reserves
it for internally-capped reads and names `list_orders_for_user_page` for
pages that grow with history. The paged function had been built for this
page in POS-014/NFR-001; the route was never switched to it. A long-standing
customer's history therefore rendered **every order they had ever placed**.
Nothing failed — the page just grew.

### 2.3 `?page=` overflow returned HTTP 500 on every paged list

Surfaced by the new tests. `coerce_page` promises in its own docstring that
it never raises; it returned whatever integer the query string held, and
`paged` multiplied it into an OFFSET. `?page=99999999999999999999` overflowed
the driver and **500'd the audit trail, payments, inventory, the staff queue
and the customer's history** — from a URL anyone can type. Now clamped to
`MAX_PAGE = 1_000_000`. The existing "never raises" parametrisation had not
covered the case; it does now.

### 2.4 CUST-014 completed, CUST-015 found already complete

The register listed two remainders for these. Inspection showed **both the
ledger refund entries and the "Still to pay" balance were already rendered**
to the customer — delivered with FIN-005/DC6 once D-FIN-01 was approved. The
entries were stale; they have been corrected rather than re-implemented.

The one real remainder, the cross-order payment history, is now built:
`payment_history_for_user` and `GET /orders/payments`, reachable from the
navigation and from the orders page, with three deliberate limits, each
tested — ownership enforced inside the query; payments and refunds only
(FIN-004 corrections are staff-side bookkeeping); and **no customer-level
total**, because that is FIN-007 and depends on the undecided **D-FIN-05**.

### 2.5 D-POS-02 answered in part, and implemented (DC13)

The owner decided two of D-POS-02's three questions on 2026-11-20 and
deliberately left the third open. Implemented: **the order id is the bill
number** (no invoice sequence, no gapless numbering — and tests assert no
such sequence exists anywhere in the schema), and **both 58 mm and 80 mm
thermal rolls**, chosen per installation on the restaurant profile
(migration `c3a9e5d17f64`, default `80mm`, so no existing installation
changes). The receipt's page box is sized to each roll's *printable* width
rather than the paper width, because a thermal head cannot reach the edge
and the right-hand column is every money value on the bill; a parametrised
test asserts both widths print the same information.

**Left open, on purpose:** which tax identification or other statutory
fields a Nepali bill must carry. Nothing was invented, no compliance claim
is made, and **D-POS-02 remains the pilot blocker** pending verification by
a Nepal tax authority or a qualified accountant. Full detail in
`docs/PROJECT_COMPLETION_EXECUTION.md` (DC13).

### 2.6 Documentation corrected against the code

- The register claimed **26 permissions (8 organization-scoped)**. The code
  has **27 (9 organization-scoped)** — `ai.use` was added in DC8 and the
  count was never updated. The acceptance matrix is 108 cases, not 104.
- The 778 ms figure was corrected in six places, with its provenance.

---

## 3. The twelve completion gates, answered honestly

| Gate | Verdict |
| --- | --- |
| 1 — Product scope | **Met.** 130 ids accounted for; the inventory is generated from the register. |
| 2 — Functional implementation | **Met for all non-blocked scope** (105/125). 20 await decisions. |
| 3 — Workflow integration | **Met.** INT-001…006 delivered; cross-role consistency tested. |
| 4 — Database | **Met.** 26 migrations, linear, single base `abf997064564`, single head `c3a9e5d17f64`, no branch points, no dangling revisions. DC12 needed no migration; DC13 added one (`c3a9e5d17f64`, the receipt paper width), exercised upgrade → downgrade → re-upgrade. |
| 5 — Backend | **Met.** 92 routes, every one pinned in the authorization baseline. |
| 6 — Frontend | **Met** for approved scope; no dead controls, no orphan templates. |
| 7 — Authorization and security | **Met at the application level.** 27 permissions; every route in the baseline matrix. |
| 8 — Testing | **Met on SQLite and on MySQL 8.0.46** (DC14): 5,151 and 5,176 passed, 0 failed. The MySQL gap that was this gate's one honest asterisk is closed; it found nine real defects, two of them deployment-blocking. Still local rather than CI, and no privilege-separation run. |
| 9 — Defects | **Met.** Three found this campaign, all fixed, all recorded as known issues 41–43 rather than quietly closed. |
| 10 — Documentation | **Met.** Register, checklist, inventory, status, progress, risks and deployment docs reconciled. |
| 11 — Scope | **Met.** Nothing was pushed into the production phase to avoid doing it. |
| 12 — Final inventory | **Met.** Every feature classified with evidence. |

---

## 4. Test evidence

All figures are **local SQLite**, `.venv_new`, Python 3.10.

| Run | Result |
| --- | --- |
| Sales / ledger / refunds / payments selection | **459 passed**, 13 skipped, 1 xfailed |
| Customer / orders / checkout selection | **934 passed**, 6 skipped |
| Authorization baseline + final audit | **1,031 passed** |
| `tests/test_admin_operations.py` | **50 passed** |
| `tests/test_customer_payment_history.py` (new) | **8 passed** |
| `tests/test_receipt_paper_width.py` (new, DC13) | **47 passed** |
| `tests/test_receipt_paper_width_migration.py` (new, DC13) | **12 passed** (the MySQL case skips without `TEST_DATABASE_URL`) |
| **Full suite** (DC12 close) | **5,088 passed, 94 skipped, 1 xfailed, 0 failed** (20m54s) |
| **Full suite** (DC13 close) | **5,146 passed, 95 skipped, 1 xfailed, 0 failed** (12m04s) — the extra skip is the MySQL-only receipt-migration case |

New and changed tests this campaign: `tests/test_customer_payment_history.py`
(8, new), `tests/test_orders.py` (+4), `tests/test_admin_operations.py` (+2),
`tests/test_authz_baseline_routes.py` (one route row; pinned count 91 → 92).

**The asterisk that applied to all of it is gone** (DC14, 2026-11-21). The
suite now runs on **MySQL 8.0.46**, the production engine: **5,176 passed, 0
failed**, with the campaign migrations, ledger concurrency and the
backup/restore drills covered -- real `mysqldump` round trips among them --
and all six CI guards exact. See §8 of this
report, `docs/STATUS.md` for the figures and `docs/TECHNICAL_RISKS.md` §1,
now closed.

Two caveats that remain, stated rather than buried: the run was **local**,
not CI (nothing is committed, so CI has never seen this work), and it did
not exercise the `qj_app`/`qj_migrator` privilege split.

---

## 5. What is deliberately not built, and why

20 requirements, each blocked on a named decision. The question, options,
recommendation and consequences for each are in `docs/DECISIONS_PENDING.md`.

ADMIN-016 · AI-008 · CUST-002 · CUST-006 · CUST-016 · CUST-018 · FIN-006 ·
FIN-007 · INV-007 · KITCHEN-006 · NFR-001 · ORG-005 · ORG-006 · ORG-007 ·
POS-007 · UX-003 · UX-005 · UX-009 · UX-010 · UX-011

Each was re-checked this campaign to confirm it is **genuinely**
decision-blocked rather than merely unfinished. None could be built without
choosing on your behalf — a currency, a notification channel, a valuation
method, a price table, a capacity target, a branch-scoping rule.

---

## 6. Boundary for the future HQ phase

RMS does not depend on HQ, and nothing here anticipates it. The seams that
already exist, created for the local organization/branch model (O1, O2), are
where HQ would attach later:

- **Installation and organization identity** (`app/models/organization.py`,
  O1/O2) — an installation already knows its organization and branch.
- **Membership and roles** — organization- and branch-scoped permissions
  exist and are enforced, so a central actor would be a membership rather
  than a new access path.
- **ORG-005/006/007 are unbuilt and undecided** (branch data scoping, shared
  customer identity, shared menu templates). These are precisely the
  decisions HQ would depend on, which is why guessing them now would be the
  expensive mistake.

**Prerequisites before HQ starts:** D-ORG-01, D-ORG-02 and D-ORG-03 answered;
the MySQL verification done; the pilot run, so HQ is designed against a
system that has actually traded.

---

## 7. Production readiness

**Quick Junction is not production-ready, and this report does not claim it
is.** Development completeness and production readiness are different
things, and the evidence for the second does not exist yet: no MySQL
verification at this head, no live Gemini call, no browser or device check,
no printer, no deployed installation, no pilot. `docs/RELEASE_READINESS.md`
holds the full position and `docs/TECHNICAL_RISKS.md` the nine risks.

Two of those are now sharper rather than closed. D-POS-02's numbering and
paper width are decided and built, so the remaining receipt question is
exactly one thing: **which statutory fields a Nepali bill must carry**,
which needs a tax authority or a qualified accountant and nothing else. And
supporting both roll sizes is page geometry, **not** printer verification —
no physical printer has been tested, so POS-010 stays class E.

With the MySQL verification run and D-POS-02's statutory fields confirmed,
the honest description becomes **"ready for a supervised pilot"**.

---

## Addendum — 2026-11-22, UI completion mission

Three things in this report need an update, and one of them is a
correction rather than an addition.

**1. The interface is finished and frozen.** The three gaps the UI
redesign left open on 2026-11-21 — responsive rendering, accessibility,
and a MySQL re-run — are closed or explicitly bounded in
`docs/UI_REDESIGN_FINAL_REPORT.md` Appendix A. 490 responsive
combinations and 98 accessibility audits, both clean, after 13 defects
were found and fixed.

**2. A correction: the suite was not green.** This report and
`docs/PRODUCTION_READINESS.md` both rested on a full-suite run that
pre-dated the redesign's final edit. That edit —
`{{ form.csrf_token }}` → `{{ form.csrf_token(id=False) }}` in 14
templates — makes every affected route return HTTP 500 whenever CSRF is
disabled, which is how the whole suite runs. **121 tests were failing**
when this mission began. They are fixed, the cause is pinned by two new
regression tests, and the suite is now **5,259 passed · 95 skipped ·
1 xfailed · 0 failed** (5,355 collected), exit 0.

Nothing in this report's *functional* conclusions changes: the failures
were a rendering guard, not business logic, and the POS server contract,
the payment ledger and the order lifecycle were all re-exercised end to
end in a real browser (Appendix A §A4).

**3. What remains is now a single document.** The prioritised list of
everything outstanding before a pilot — separated into pilot blockers,
owner decisions, technical verification gaps and optional future scope —
is **`docs/RMS_FINAL_REMAINING_WORK.md`**. It is a reading of the
existing documentation; it resolves nothing on the owner's behalf, and it
preserves D-POS-02's statutory receipt fields as the one true blocker.

The sentence this report closes on still stands, unchanged and for the
same reason: *with the MySQL verification run and D-POS-02's statutory
fields confirmed, the honest description becomes "ready for a supervised
pilot".*
