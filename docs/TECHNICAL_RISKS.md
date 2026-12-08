# Outstanding technical risks

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**Reviewed 2026-11-20.** The eight areas named for review, each with what
is actually built, what is unproven, what could go wrong in a restaurant,
and what would close it.

**No verification is claimed here that has not happened.** Where something
has never been observed working, it says so.

## Severity, and what it means

| | Meaning |
| --- | --- |
| **High** | Could cause wrong money, lost data, or a restaurant unable to trade. |
| **Medium** | Could cause a degraded or confusing experience, or an unpleasant surprise. |
| **Low** | Known, bounded, and acceptable to carry into a pilot. |

| # | Risk | Severity | Blocks a pilot? |
| --- | --- | --- | --- |
| 1 | MySQL unverified for the DC-era work (**closed in DC14**; was High and pilot-blocking) | Closed | No |
| 2 | Capacity acceptance criteria undefined | **High** (for the *claim*) | No |
| 3 | Receipt hardware compatibility | **Medium–High** | **Yes, partly** |
| 4 | Privilege separation unproven live | Medium | No |
| 5 | Redis absent; rate limiting per-worker | Medium | No |
| 6 | Responsive testing at phone and tablet width | Low | No |
| 7 | Gemini never called for real | Low | No |
| 8 | Sales-report performance (**addressed, DC12**) | Low | No |
| 9 | Audit retention (reviewed; now closed) | Low | No |

---

## 1. MySQL unverified for the DC-era work — **closed 2026-11-21**

**Run, and passing end to end.** MySQL **8.0.46**, disposable database
`quick_junction_test`, migration head `c3a9e5d17f64`: **full suite 5,176
passed, 0 failed**; schema matches the models after migrating; campaign
migration tests 76 passed; payment-ledger concurrency 53 passed; backup and restore drills 48 passed — real `mysqldump` → restore round
trips among them (the O1 identity drill and the payment-ledger drill), the
rest patching the subprocess to check command construction; all six CI
guards at their exact pinned counts. The developer database was never touched — the script
refuses any target not named `*_test`.

**The risk was real, and it had already happened.** This was rated High on
the reasoning below, and the reasoning was right. The run found **nine
genuine defects, two of them in product code** — and those two meant the
entire DC campaign **could not be deployed on MySQL at all**:

* the S1 owner-slot migration **refused every MySQL database**, because
  MySQL escapes the quotes in `information_schema` CHECK text, so its guard
  never recognised a valid allow-list (known issue #44);
* the `ai_usage_events` downgrade was **impossible on MySQL**, dropping an
  index that backs a foreign key (error 1553, #45).

Both passed on SQLite indefinitely. The others were a CHECK that was
case-insensitive on MySQL (#46), test-schema leakage between modules (#47),
four `@mysql_only` tests that could never have passed (#48), a test
demonstrating a CHECK rather than the Owner slot it claimed to prove (#49),
a case-only ingredient-name collision (#50) and a flaky two-admin race
(#52). The O3.3 precedent cited below — collations and dialect-specific
CHECK text — is exactly what bit again.

**What remains.** One finding is **open** and is a product question, not a
defect: `ingredients.name` uniqueness means different things on the two
engines, so a SQLite installation holding both `'Rice'` and `'rice'` cannot
be migrated to MySQL (#51, **D-INV-02**). And this was a **local** run: CI's
`test-mysql` job has not yet run the campaign, because the campaign is still
uncommitted. A sixth CI guard now covers the campaign migrations, which had
none — which is precisely why #44 and #45 went undetected.

---

## 2. Capacity acceptance criteria undefined — **High for the claim**

**Built and measured — now on both engines (DC15).** `scripts/capacity_probe.py`,
run at the approved scale: 1,000 customers, 10,000 orders over a year.
Paged queries are genuinely bounded — page 50 of the staff queue costs the
same as page 1, which is what POS-014 and ADMIN-017 were for and could not
have been measured before them.

Until DC15 the probe **refused anything but SQLite**, so the product's own
engine had no capacity figures at all. It now accepts a MySQL database
whose name ends in `_test` (the project's existing safety rule, guarded by
`tests/test_capacity_probe_safety.py`), and both runs exist:

| Query | SQLite | MySQL 8.0.46 |
| --- | ---: | ---: |
| staff queue, active (page 1) | 5.18 ms | 5.26 ms |
| staff queue, all orders (page 1) | 4.22 ms | 4.25 ms |
| **staff queue, all orders (page 50)** | **4.42 ms** | **4.12 ms** |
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

Medians of 5 runs each, same machine, same seed, same 10,000 orders.

**The two engines agree to within about 1 %, and that is the finding.** It
confirms §8's diagnosis rather than contradicting it: the twelve-month
sales report is slow because of the ~35,000 `Totals.add` calls in Python,
not because of the database, so changing the database changes nothing. It
also means the SQLite figures quoted throughout this project were
representative after all — which was an assumption before DC15 and is now a
measurement. The one visible difference, the customer's own history, is
sub-millisecond either way.

**Unproven.** **D-NFR-01 is undecided**, so no response-time, concurrency,
throughput or resource target exists, and nothing above is a pass or a
fail. Both runs are also **single-threaded, no HTTP, no rendering, no
concurrency, on a development machine** — they say nothing about a real
server under real load, or about what a member of staff experiences.

**What could go wrong.** Not a malfunction: an unfalsifiable claim.
Without targets, "fast enough" cannot be decided, and nobody can be told
the application meets its capacity requirement.

**Closing it.** Decide D-NFR-01 — a minimum viable set is enough (see
`docs/DECISIONS_PENDING.md`). The probe already runs on MySQL, so on the
day the targets exist it becomes a pass/fail gate; re-running it on the
reference hardware is then the only step left.

---

## 3. Receipt hardware compatibility — **Medium–High**

**Built.** POS-010: a standalone print page, scoped `@media print`, figures
from the order's own snapshots and the ledger so a reprint shows what was
charged. Reprinting writes nothing. **DC13 (owner decision D-POS-02,
2026-11-20):** both 58 mm and 80 mm thermal rolls, chosen per installation,
with the `@page` box sized to each roll's *printable* width rather than the
paper width — a thermal head cannot reach the edge of the roll, and the
right-hand column of a bill is every money value on it.

**Unproven.** **No receipt has ever been printed on any printer.** The
mechanism is still the browser's print dialog; no driver and no ESC/POS.
Supporting two paper widths is page geometry the browser is given, and the
printable figures are the standard ones for each roll, taken as given
rather than measured on a device — so this risk is **narrower, not closed**.

**What could go wrong.** Two distinct problems, one of which has shrunk:
* *Mechanical* — a thermal printer that ignores CSS page sizing, a driver
  whose own margins differ from the standard printable width, a logo that
  pushes the bill onto a second slip. All discoverable in ten minutes with
  the actual printer, and now with a known-good layout to compare against.
* *Compliance* — **D-POS-02's statutory-field question is still open.** The
  owner decided numbering and paper width on 2026-11-20 and deliberately
  left this part unresolved: nothing was invented and no compliance claim is
  made anywhere. A bill missing a legally required field is a bill already
  handed to a customer, so **this remains the one open decision with a
  deadline.**

**Closing it.** Have the statutory fields confirmed by an appropriate Nepal
tax authority or a qualified accountant, then print on both real rolls
during the pilot smoke test (`docs/DEPLOYMENT_AND_PILOT.md` §5.3, where it
is already listed).

---

## 4. Privilege separation unproven live — **Medium**

**Built.** M7.3: `scripts/db_setup.py setup` creates a DML-only runtime
account (`qj_user`) and a separate `qj_migrator` used through
`MIGRATION_DATABASE_URL`.

**Unproven.** The live drill
(`tests/test_privilege_separation.py::test_live_privilege_separation_drill`)
has **never run against a real server** — it needs
`QJ_MYSQL_ADMIN_PASSWORD` and was skipped in CI. The separation is proven
by **mocked tests only**. Separately, an installation created **before**
M7.3 keeps its DDL grants until an operator runs the opt-in
`scripts/db_setup.py narrow-runtime`, which is never automatic.

**What could go wrong.** The runtime account turns out to hold DDL
privileges it was believed not to have, so a SQL-injection or
application-compromise scenario that should have been limited to data reads
can alter the schema. The mocked tests confirm the *intent*, not the
grants.

**Observed, DC16 (2026-11-21) — this is not hypothetical here.** `SHOW
GRANTS` for the account this development installation runs as returns:

```
GRANT USAGE ON *.* TO `qj_user`@`127.0.0.1`
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, DROP, REFERENCES, INDEX, ALTER
      ON `quick_junction`.* TO `qj_user`@`127.0.0.1`
GRANT ALL PRIVILEGES ON `quick_junction_test`.* …
GRANT ALL PRIVILEGES ON `quick_junction_restore_test`.* …
```

So the **runtime account holds `CREATE`, `DROP`, `ALTER` and `INDEX` on
the application database** — exactly the pre-M7.3 position the paragraph
above describes, confirmed by inspection rather than inferred. This is a
developer machine and not a finding about any deployed installation (there
is none), but it does demonstrate two things concretely: the opt-in
`narrow-runtime` step really is never run by accident, and an installation
that skips it really does keep its DDL grants.

It also **bounds what DC14 and DC16 proved**: both ran as this account,
which holds `ALL PRIVILEGES` on the `_test` databases. Nothing either of
them did exercised the separation.

**Closing it.** Run the live drill. It needs `QJ_MYSQL_ADMIN_PASSWORD` — an
account that can `CREATE USER` and `GRANT` — and the account available here
has only `USAGE ON *.*`, so it **cannot be run from this machine**:
attempted in DC16 and refused by the server, not skipped. With an admin
credential it is cheap, and the same disposable database serves it. Pair it
with `scripts/db_setup.py narrow-runtime` on this installation, which is a
one-command change and would make the grants above match the design.

---

## 5. Redis absent; rate limiting per-worker — **Medium**

**Built.** S1-A/S1-B: a shared Redis limiter on seven routes, CI-verified
against real `redis:7.4`. The readiness probe now reports whether a Redis
is configured and reachable.

**Unproven in deployment.** **No installation has ever had a Redis.**
Without one the limiter degrades to per-worker, so with N workers an
attacker gets N times the allowance. `docs/SECURITY.md` §22.6 documents
this; the degradation is by design, not a defect.

**What could go wrong.** Brute-force protection on login is weaker than
intended by exactly the worker count. On a single-restaurant deployment
with few workers the practical exposure is small — but it is a security
control that silently does less than its configuration suggests. Also:
without `TRUSTED_PROXY_COUNT` set correctly behind a proxy, the limiter and
the audit log record the *proxy's* address, so per-client limiting stops
working altogether.

**Closing it.** Deploy a Redis, or accept per-worker limiting explicitly
and record it. Either way **set `TRUSTED_PROXY_COUNT`** — that one is free
and matters more than it looks.

---

## 6. Responsive testing at phone and tablet width — **Low** (was browser testing absent; narrowed again in DC15)

**Built.** A structural audit as a sweep over every template (UX-012,
UX-013, CUST-019): every page inherits the responsive shell, every table is
inside `.table-responsive`, nothing is pinned wider than 320 px, no control
is revealed only on `:hover`, every list has an empty state, every error
page has a way out. It found and fixed one real defect — an unwrapped table
in the recipe editor.

**Also built, DC14:** `scripts/http_smoke.py`, a real-HTTP pass over a
running server — **55 checks, all passed** on 2026-11-21, with a clean
server log (no 5xx, no traceback). It covers the band the test suite cannot,
because the suite never opens a socket: response headers as actually sent
(CSP, anti-framing, `nosniff`), a real sign-in POST with a real CSRF token
and cookie jar, 38 pages across anonymous/customer/staff/admin, static files
served from disk including the vendored Bootstrap, the four guarded pages
correctly redirecting an anonymous client, `/readyz`'s deliberate 404, and
the receipt rendered at **both** paper widths over HTTP.

**Done, DC15 (2026-11-21): the browser pass.** Chrome, against a throwaway
SQLite database seeded by `scripts/seed_demo.py`, at the browser's own
viewport of **1265 × 575 CSS px**. A customer signed in, browsed the menu,
added an item, checked out and placed order #1; staff signed in and worked
the queue, the kitchen board, the floor plan and the order page; the receipt
was rendered at **both** paper widths; an admin opened sales, operations,
inventory, payments, audit, menu, accounts, organization, assistant and the
restaurant profile, in **both** the light and the dark theme. **Zero console
messages of any kind** across the whole pass — not one error, not one
warning.

It found the defect this risk existed for. The operations report's four
"Kitchen preparation" tiles, and five more below them, were rendering as
**40 px slivers with their labels clipped** — `ORDERS PREPARED` showing as
`OR PRI`. `.qj-kpi` carries `container-type: inline-size` so a money value is
sized against its tile; that containment also removes the tile from
intrinsic-width calculation, so in a bare flex row it collapses to its
padding. The stylesheet had the cure, but scoped to two page regions only.
Every template rendered correct HTML; every test passed; only a browser
showed it. Fixed with `.qj-kpi-row` and guarded by
`tests/test_responsive_and_empty_states.py::test_every_kpi_tile_sits_in_a_container_that_gives_it_a_width`,
which walks each template's nesting rather than a text window — known issue
**#53**.

**Still unproven: narrow widths.** No page has been laid out at 390 px or
768 px. Three routes to a narrow viewport were tried in DC15 and all three
failed, for reasons worth recording because they will recur:

1. `resize_window` reports success and changes nothing — the window stays at
   the screen's 1280 px, which is also its maximum here. The screen is
   1280 × 800 CSS px, so **1920 px could not be tested either**.
2. Rendering a page inside a 390 px same-origin iframe is blocked by **the
   application's own anti-framing header**. The probe's failure is itself a
   small piece of evidence that the header works in a real browser.
3. `window.open` with a 390 px feature string is blocked without a user
   gesture.

**What could still go wrong.** The structural rules are necessary, not
sufficient — and #53 is the proof: a page can satisfy every one of them and
still be unreadable. What a narrow-width pass would catch is the same class
of defect at a width the desktop pass never exercises: a touch target too
small for a thumb, a modal taller than a phone screen, a tile row that wraps
into a column of slivers. The kitchen board matters most, because a cook
reads it from two metres away while holding a pan.

**Closing it.** Two steps, in order:

1. **A narrow-width pass**, which needs only a browser window that can be
   made small — a hand on the window edge is enough, or a device-emulation
   mode. Migrate and seed a throwaway database and start the dev server
   (the commands are in `scripts/http_smoke.py`'s docstring), then open the
   home page, menu, cart, checkout, staff queue, kitchen board, tables, a
   receipt at each paper width and the admin reports at **390 px, 768 px and
   1920 px**, checking the console and the layout at each. Prioritise the
   kitchen board and the staff queue. The desktop half of this procedure is
   done; this is the remainder.
2. **The devices themselves during the pilot** — a real phone, a real
   tablet and the wall display. Already called out in the pilot smoke test.
---

## 7. Gemini never called for real — **Low**

**Built.** The provider module with bounded timeouts; the key in a header
and never a URL, redacted from every error; off by default; Owner/Admin
only via an organization-scoped permission; aggregates-only context with no
personal data, asserted against the real outbound body; a hard monthly
allowance pausing at 100%; per-attempt metering with token counts never
estimated; every failure mode mapped to a short reason. 56 tests.

**Unproven.** **No request has ever reached Google.** The HTTP layer is
tested against a stubbed transport. The real response shape, real error
bodies and real token accounting are unobserved.

**What could go wrong.** Bounded, which is why this is Low: the feature is
**off by default**, needs a key, is restricted to two roles, and every
failure renders the page with a message. The realistic failures are *that
the feature does not work* (a response field named differently, a rejected
request shape) rather than that anything else breaks. An outage check
confirms the staff queue, kitchen board and reports still serve 200 during
a provider failure.

**Closing it.** A key, then one real question asked. Then the security
review in §I.2 — which cannot be done before that, since what needs
checking against reality does not exist yet.

---

## 8. Sales-report performance — **Low (addressed in DC12)**

**Was.** A twelve-month sales statement was recorded at **778 ms** at 10,000
orders, blamed on three **correlated scalar subqueries** in `_rows()` running
once per order — about 30,000 executions per report.

**Done.** The three subqueries are now **one grouped aggregate** over
`payment_ledger_entries`, outer-joined to the order and restricted to the
report's own date range. Equivalence was proven before the change shipped:
both queries were run over a disposable 10,000-order database and compared
row by row across four ranges — identical on every row, including the
NULL-versus-zero distinction on all 1,793 orders with no payment, which is
load-bearing (a zero there would count an unpaid order as paid).

| | before | after |
| --- | --- | --- |
| `_rows`, twelve months | 254 ms | 153 ms |
| `totals_for`, twelve months | 247 ms | **91 ms** |
| `build_report`, twelve months | 250 ms | 232 ms |

**Two corrections to the original finding, stated plainly.** The 778 ms
included cold query-compilation; warm, the same report was already ~250 ms.
And the subqueries were *a* cause, not *the* cause — `Totals.add` runs about
35,000 times because every completed order is added to four buckets
(overall, day, source, hour) and sometimes a fifth (table). That is why the
end-to-end report improved only modestly while the query itself improved
2.7x.

**What remains, deliberately.** The Python breakdown aggregation is not
pushed into SQL. It would take several more grouped queries over the most
financially sensitive data in the application for a bounded gain, and the
report is an admin page, not a service path: no order is delayed and no
money is affected. Recorded at the call site with these figures.

**Timed on MySQL — DC15.** The twelve-month report costs **195.66 ms on
MySQL 8.0.46** against **193.80 ms on SQLite**, the same seed and the same
10,000 orders (§2 has the full table). **The engines agree to within 1 %,
which confirms the correction above rather than the original finding:** if
the remaining cost were in the database, two different databases would not
land on the same number. It is the ~35,000 `Totals.add` calls in Python,
exactly as stated.

One expectation recorded here was **not** borne out, and is corrected
rather than quietly dropped: the *old* correlated-subquery shape was
predicted to be considerably worse on MySQL than on SQLite, and so the gain
larger. The old shape was not re-timed on MySQL — it no longer exists in
the code — so that prediction is now untestable without reverting the fix,
which is not worth doing. What **is** measured is that the shape the
application actually runs costs the same on both engines.

---

## 9. Audit retention — **reviewed; closed**

**Built.** `flask audit retention`: a dry run by default, a 90-day floor
however it is asked for, security events kept longer than operational ones
(classified from the event names, so a security event added later is
covered without anybody remembering), batched deletion, a ceiling that
refuses an oversized run rather than grinding, and **the deletion itself
audited in the same transaction** — there can be no deletion without its
explanation. CLI-only and unscheduled, both asserted by grep. 43 tests.
Closes STATUS #8 and PRODUCTION_READINESS S9.

**Residual risk, named.** **There is no archive step.** The honest options
are "keep" and "delete"; a half-archive would leave somebody believing they
had one. A backup is the only way back, and the CLI says so before
deleting. If audit rows must be retained off-system, that is a new
requirement and needs a destination decided first.

**Also residual.** Nothing runs it, so on a long-lived installation the
table still grows until an operator remembers. That is deliberate — a
scheduler that deletes evidence unattended is worse than a table that grows
— but it means the growth should be on the operational watch-list
(`docs/DEPLOYMENT_AND_PILOT.md` §5.5).

---

## What closing these in order would look like

1. ~~**MySQL verification**~~ (§1) — **done 2026-11-21**, locally, at head
   `c3a9e5d17f64`. It did **not** carry §4 with it: that run used one
   account holding every privilege on the test database, so privilege
   separation is still unproven. It also left the sales report (§8) untimed
   on MySQL, because the probe accepted SQLite only — **closed in DC15**,
   which taught the probe MySQL and ran both: the two engines agree to
   within 1 % (§2).
2. **Confirm D-POS-02's statutory receipt fields** (§3) — now the only
   decision with a deadline; its numbering and paper-width parts are
   answered and built.
3. **Set `TRUSTED_PROXY_COUNT`; decide on Redis** (§5) — one is free.
4. **The pilot smoke test on real devices and the real printer** (§3, §6).
5. **Decide D-NFR-01, re-run the probe on MySQL** (§2) — this is what makes
   a readiness statement possible at all.
6. **A Gemini key, one real call, then the security review** (§7).
7. ~~The sales-report query~~ — **done in DC12** (§8); re-timing it on MySQL
   is still outstanding, see item 1.
8. **Commit the campaign, then let CI's `test-mysql` job run it.** The
   verification above was local; CI has never seen this work, because none
   of it is committed. The new campaign-migration guard means CI would now
   catch the two migration defects §1 describes.

Items 2–5 are what stand between the current state and a defensible
production-readiness position. **None of them is feature work.**
