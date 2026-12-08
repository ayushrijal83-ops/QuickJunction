# Release-candidate readiness report

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**Prepared 2026-11-20, at the close of the DC1–DC11 implementation
campaign. Updated 2026-11-21 after DC14 (MySQL verification) and DC15 (the
browser pass).**

## Verdict

**Quick Junction is not production-ready, and this report does not claim it
is.**

It is **feature-complete for the approved scope** and, since DC14,
**verified on the production database engine as well as the development
one**. What is missing is not code: it is evidence. Two of the four kinds
of evidence this report originally listed as absent have since been
produced — **MySQL verification** (DC14) and **a browser run** (DC15, at
one viewport, which found and closed defect #53). Three gaps remain: **a
live AI provider call**, **a layout check at phone, tablet and
wall-display sizes**, and **a pilot installation**. None of the three can
be produced from a development machine.

The defensible statement today is:

> *Feature-complete for the approved scope; the full suite passing on
> SQLite **and on MySQL 8.0.46**, locally; every page rendered in a real
> browser at one desktop viewport, with a clean console; capacity measured
> at the approved scale on both engines, with no target to judge it
> against; no narrow-width or device layout evidence; no CI run, because
> nothing is committed; no pilot evidence; one product decision (D-POS-02)
> outstanding that could affect the legality of a printed bill.*

**One candidate blocker, one near-blocker, and a decision with a deadline**
are in §1. Everything else is carryable into a supervised pilot.

---

## 1. Remaining blockers

### ~~Blocker — MySQL is unverified for the current work~~ — cleared 2026-11-21

**Run, locally, and passing end to end**: MySQL **8.0.46**, disposable
database `quick_junction_test`, head `c3a9e5d17f64`. Full suite **5,176
passed, 0 failed**; campaign migration tests 76 passed; payment-ledger
concurrency 53 passed; backup and restore drills 48 passed, real
`mysqldump` → restore round trips among them; all six CI guards at their
pinned counts.

**It was a blocker for good reason.** The run found nine genuine defects,
and **two of them meant the campaign could not be deployed on MySQL at
all**: the S1 owner-slot migration refused every MySQL database (known issue
#44), and the `ai_usage_events` downgrade was impossible there (#45). The
O3.3 precedent named here — collations and dialect-specific CHECK text — is
exactly what recurred. All nine are fixed except one, which is a product
question rather than a defect: ingredient-name uniqueness differs by engine
(#51, **D-INV-02**).

**What is still not evidenced.** This was a *local* run. CI's `test-mysql`
job has never seen the campaign, because none of it is committed — so
"verified on MySQL" here means "verified on this machine, at this head". A
sixth CI guard now covers the campaign migrations, which previously had
none. Privilege separation remains unproven: the run used a single account
with every privilege on the test database, not the `qj_app`/`qj_migrator`
split.

### Decision with a deadline — D-POS-02 (receipt contents)

The register's own wording includes *"any legally required fields — to be
supplied by the product owner"*, and that has not been supplied. The
receipt was built from what the data supports honestly, with the order id as
the bill number and the assumption recorded.

Every other open decision is a missing feature. This one could mean a bill
already handed to a customer is missing something it had to contain, and a
**gapless invoice series** — if required — is dramatically cheaper to add
*before* any real bill is printed than afterwards, because retrofitting
means deciding what number the already-printed bills had.

### Near-blocker — no capacity targets (D-NFR-01)

Measured at the approved scale; **no targets exist to compare against**, so
NFR-001 cannot be marked met and no capacity claim is possible. This does
not stop a restaurant trading. It does stop anyone saying the application
meets its capacity requirement.

### Not blockers, carried knowingly

No Redis (rate limiting degrades to per-worker); privilege separation proven
by mocked tests only; Gemini never called for real (off by default); no
layout check at phone, tablet or wall-display size — the DC15 browser pass
covered one desktop viewport only. Each is analysed in
`docs/TECHNICAL_RISKS.md`.
The twelve-month sales report that was on this list has been **addressed**
(DC12): `totals_for` 247 ms → 91 ms at 10,000 orders, with the residual
Python aggregation documented rather than hidden.

---

## 2. Database and migration state

| | |
| --- | --- |
| Revisions | **26**, linear — single base `abf997064564`, single head `c3a9e5d17f64`, no branch points (verified through Alembic) |
| Schema vs models | Matches (`tests/test_migrations.py`) |
| Engine verified | **SQLite only** for the current head |
| Last MySQL-verified head | `9a3e6c1d7b54` (CI, after O3.5) |
| Tables | 26 |
| New since the last MySQL run | 6 migrations + 1 modified (`e39e6dffcb5d`, by commit `ba946cd`) |

**Known and expected:** a full downgrade to base fails on MySQL for pre-M10
revisions (issue #32). Recorded, not a regression.

**Safety rails on the developer database, both verified:**
`tests/conftest.py` refuses any database whose name does not end in `_test`
or which matches `DATABASE_URL`'s; `scripts/verify_mysql.py` refuses the
same, demonstrated in `docs/MYSQL_VERIFICATION.md` §1. **The developer
database has not been read from or written to at any point.**

---

## 3. Test evidence

| | |
| --- | --- |
| Result | **5,146 passed, 95 skipped, 1 xfailed, 0 failed** (DC13 close; the extra skip is the MySQL-only receipt-migration case) |
| Duration | 12m 04s |
| Engine | In-memory SQLite |
| Conditions | Clean run with **no concurrent edits** |
| Test modules | 87 |

**What the 94 skips are.** Predominantly MySQL-only tests that cannot run
on SQLite — which is itself the point: they exist to run during the MySQL
verification, and the CI job has guards that **fail if they skip there**.

**The five CI guards were checked and all still match** (15 / 3 / 6 / 45 /
84 exact pass counts). This matters: a guard mismatch would fail the MySQL
job for a reason unrelated to MySQL, and the campaign touched several
guarded files. **One gap found:** the campaign's own migration tests have
**no guard**, so they could silently skip on MySQL and the job would still
pass. A recommended workflow addition is written out in
`docs/MYSQL_VERIFICATION.md` §5; **I have not edited the workflow**, since
changing CI is a decision about your pipeline and the campaign is
uncommitted.

**Honesty note.** Earlier in the campaign I edited source files while a
verification run was in flight, on the mistaken assumption that already
imported modules made it safe. It was not safe for tests that spawn fresh
interpreters or compare models against the migrated schema; three failures
in that run were artefacts of my own edits and the run was discarded. Every
run since, including the one above, was left strictly alone. Recorded in
`docs/PROJECT_COMPLETION_EXECUTION.md`.

---

## 4. Security status

**Delivered and locally verified**

* Membership-based authorization throughout: 27 permissions (9
  organization-scoped, 18 branch-scoped), a single `app/services/access.py`
  entry point both routes and services authorize through, with services
  re-authorizing their own actor so a route is not the only gate.
* An O3.1 route baseline of ~1,000 cases pinning every route against every
  account class, plus a 108-case permission matrix.
* Target-sensitive rules (R1–R3), no self-management, Owner authority
  CLI-only (at most one Owner, enforced by a unique index).
* An append-only audit log, and an append-only payment ledger as the **sole
  authoritative writer** of what an order has settled — re-derived
  independently from the ledger rows in `tests/test_cross_role_consistency.py`.
* **Audit retention** (new): dry-run default, 90-day floor, security events
  retained longer, batched, the deletion itself audited in the same
  transaction, CLI-only and unscheduled. Closes #8 and S9.
* Upload safety for the logo: allow-listed extension **and** magic bytes
  **and** a size cap; a server-generated filename so the uploaded name never
  reaches the filesystem; **SVG refused** because it can carry script and
  the file is served from the application's own origin under
  `script-src 'self'`.
* AI key handling: environment only, header never URL, redacted from every
  error, off by default, aggregates-only data boundary asserted against the
  real outbound body.
* A **token-gated, fail-closed** readiness probe: unset token means the
  endpoint is **absent** (404), as does a wrong token.

**Outstanding**

| Item | Needs |
| --- | --- |
| Penetration testing | outside help |
| Gemini integration security review | an API key — what needs reviewing against reality does not exist yet |
| Live privilege-separation drill | `QJ_MYSQL_ADMIN_PASSWORD` and a real server |
| Redis for shared rate limiting | a deployed Redis, **or** an explicit decision to accept per-worker |
| `TRUSTED_PROXY_COUNT` | setting it correctly — free, and matters more than it looks |
| AI-stack advisories (13, report-only) | upstream; only present with the optional local model |

---

## 5. Deployment configuration

**Prepared, nothing executed.** `docs/DEPLOYMENT_AND_PILOT.md` carries the
service, reverse-proxy, TLS and probe requirements, and the MySQL
verification that must come first.

| | |
| --- | --- |
| Version in code | `1.0.0-dc11`, and on the admin organization page (R1). **Not** on `/health` or any public page — asserted absent |
| Liveness | `GET /health` — public, reveals nothing |
| Readiness | `GET /readyz` — database, **migration head vs the head the code expects**, Redis when configured; 503 when not ready; token-gated (D7 **now DONE**) |
| Service config | Not produced — host-dependent; the requirements are listed |
| Monitoring and alerting | **Not started** (D9) |

**No server has been provisioned, no TLS obtained, no Redis deployed, no
restaurant installed.** Every command in the deployment document is written
for an operator and has not been run.

---

## 6. Backup and recovery

| | |
| --- | --- |
| Tooling | `scripts/backup_database.py` (`mysqldump --single-transaction`, atomic write, SHA-256 checksum, Fernet encryption by default, count-based retention) and `scripts/restore_database.py` (checksum verification, refuses a non-empty target, post-restore row-count check) |
| Drilled | Yes — in CI on MySQL 8.0, not skipped |
| **Operational** | **No.** Nothing runs a backup unattended |

**Outstanding:** scheduling (the `schtasks`/cron commands are documented but
registered nowhere), success/failure alerting, off-machine copies, key
escrow, a disaster-recovery runbook, and a restore drilled **as "this
restaurant's server died"** rather than in CI.

**Note:** `mysqldump`/`mysql` are **not on this machine's `PATH`**, so the
backup scripts could not run here even with credentials. The deployment host
needs them.

---

## 7. Monitoring and operational procedures

| | |
| --- | --- |
| Monitoring | **Not started** (D9). Uptime, error tracking, disk/CPU/memory, backup-job success, certificate expiry. Each alert should be fired once deliberately to prove it arrives |
| Readiness probe | Available for an orchestrator to consume — the one new operational hook |
| Audit retention | Operator-run; growth belongs on the watch-list |
| Operational procedures | `docs/DEPLOYMENT_AND_PILOT.md` §5; pilot checklist, smoke test, training points, first-week watch-list |
| Upgrade / rollback | **Not produced** (R-items) |
| Release artifact with hash-locked requirements | **Not produced** |

---

## 8. Pilot installation checklist

Full checklist: `docs/DEPLOYMENT_AND_PILOT.md` §5. In summary — **before**
going to the restaurant: MySQL verification complete; a backup restored onto
a *different* machine; `READINESS_TOKEN`, `SECRET_KEY` and
`TRUSTED_PROXY_COUNT` set; decisions taken on cloud AI and the local model.

**On the day:** `db_setup.py setup` → `flask db upgrade` (expect
`b7d1f4a9c382`) → `flask create-admin` → `flask installation show` →
designate the Owner (**CLI-only**, D-AUTH-06) → profile, logo, tax, booking
times → the real menu, tables, recipes → staff accounts by invitation.

**The smoke test (§5.3) deliberately includes the four things never
verified:** printing on the real printer, the kitchen board on the real wall
display, the staff queue on a real phone, and a restore onto another
machine.

---

## 9. Requirement position

From `docs/VERIFICATION_CHECKLIST.md`, all 125 requirements classified:

| Class | Count | Share |
| --- | --- | --- |
| A — implemented and locally verified | 76 | 60% |
| B — implemented, awaiting your review | 24 | 19% |
| C — blocked by an unresolved product decision | 20 | 16% |
| D — requires infrastructure or credentials | 1 | 0.8% |
| E — requires real-world pilot evidence | 4 | 3% |

**Class C is not engineering debt** — it is 20 questions only you can
answer, several of them cheap, and the application is complete and
self-consistent without any of them. Recommendations for each are in
`docs/DECISIONS_PENDING.md`.

**Every class-A row carries one caveat:** "locally verified" means *on
SQLite*. Closing §1 is what turns 60% of the register from "verified on the
development engine" into "verified".

---

## 10. Change-control state

| | |
| --- | --- |
| HEAD | `af7105d` — **unchanged** throughout |
| Commits ahead of `origin/main` | 5, unpushed |
| Modified paths | 166 |
| Untracked files | 61 |
| Staged | **Nothing** |
| Pushed / deployed | **Nothing** |

No `reset`, `stash`, `clean`, destructive checkout or history rewrite at any
point. Your two excluded untracked files are intact. **The entire campaign
is uncommitted and awaiting your approval** — roughly 220 files, which I
would suggest committing per domain rather than as one change.

---

## 11. What would change this verdict

| Action | Effect |
| --- | --- |
| MySQL verification passes | Removes the blocker; turns 60% of the register from engine-qualified to verified |
| D-POS-02 answered | Removes the one decision that could affect a printed bill's legality |
| D-NFR-01 decided and the probe re-run on MySQL | Makes a capacity statement possible at all |
| Live privilege drill run | Replaces mocked evidence with real grants |
| Pilot smoke test completed | Supplies the only evidence class E can ever have |

With the first two done, the honest statement becomes *"ready for a
supervised pilot"*. **"Production-ready" needs all five.**
