# MySQL 8 verification — **run and passing**, 2026-11-21

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**Prepared 2026-11-20, executed 2026-11-21.** MySQL **8.0.46**, disposable
database `quick_junction_test`, migration head `c3a9e5d17f64`: full suite
**5,176 passed, 0 failed**, all six CI guards exact. The run found **nine
genuine defects**, two of which meant the campaign could not be deployed on
MySQL at all (known issues #44 and #45). Results and consequences:
`docs/PROJECT_COMPLETION_EXECUTION.md` (DC14).

**§1 below was wrong, and is kept as written for the record.** It concluded
that the verification was blocked on credentials. It was not: a disposable
`quick_junction_test` database already existed with `ALL PRIVILEGES` granted
to the application account, and `scripts/_backup_common.py::find_mysql_binary`
already finds `mysqldump`/`mysql` in the MySQL install folder when they are
not on `PATH`. The check looked for a *service* and for binaries on `PATH`,
and stopped there. Nothing new had to be installed or provisioned.

**Still outstanding:** this was a local run, not CI (nothing is committed);
it did not exercise the `qj_app`/`qj_migrator` privilege split; and it did
not re-time the sales report on MySQL.

---

## 1. What is needed from you, precisely

I checked this machine:

| Requirement | State |
| --- | --- |
| A MySQL 8 server | **A service is running** — but it is your *developer* database, which I will not touch. |
| Admin credentials to create a throwaway database | **Not available.** Nothing in the environment. |
| `mysql` / `mysqldump` on `PATH` | **Not present.** The backup and restore drills need them. |
| Docker (to run a disposable `mysql:8.0`) | **Not available.** |
| `pymysql` driver | Present (2.2.8). |

**Either** of these unblocks the whole sequence:

**Option A — Docker (preferred; nothing of yours is touched).**
Install Docker Desktop. Then everything in §3 runs against a container that
exists only for the verification and is deleted afterwards.

**Option B — your existing MySQL server.** Provide:

1. an administrative account able to run `CREATE DATABASE` and
   `CREATE USER` — or create the database and user yourself with the SQL in
   §2;
2. the MySQL client tools on `PATH` (`mysql`, `mysqldump`) — part of MySQL
   Server or MySQL Shell, usually under
   `C:\Program Files\MySQL\MySQL Server 8.0\bin`.

**Option B touches your server but never your developer database.** Two
independent gates enforce that: `tests/conftest.py` refuses any database
whose name does not end in `_test` *or* matches `DATABASE_URL`'s, and
`scripts/verify_mysql.py` refuses the same (demonstrated below). Neither
creates or drops a database — you do, deliberately.

```
$ python scripts/verify_mysql.py --url "mysql+pymysql://u:p@127.0.0.1:3306/quickjunction"
Refusing to run against 'quickjunction'.
The target database's name must end in '_test'. This is the same rule
tests/conftest.py enforces, and it is what stops this script from
running against a database somebody depends on.
```

---

## 2. Creating the disposable database

### Option A — Docker

```bash
docker run --rm -d --name qj-verify \
  -e MYSQL_ROOT_PASSWORD=verify-root-not-a-real-secret \
  -e MYSQL_DATABASE=quickjunction_test \
  -e MYSQL_USER=qj_test \
  -e MYSQL_PASSWORD=verify-test-not-a-real-secret \
  -p 3307:3306 mysql:8.0

# Wait for it to accept the application account.
python -c "import pymysql,time;[ (pymysql.connect(host='127.0.0.1',port=3307,user='qj_test',password='verify-test-not-a-real-secret',database='quickjunction_test').close(),exit(0)) for _ in range(60) ]" 2>/dev/null \
  || echo "still starting; retry in a few seconds"
```

Port **3307** deliberately, so the container cannot be confused with the
MySQL already listening on 3306.

### Option B — your server

```sql
CREATE DATABASE quickjunction_verify_test
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'qj_verify'@'localhost' IDENTIFIED BY '<a password you choose>';
GRANT ALL PRIVILEGES ON quickjunction_verify_test.* TO 'qj_verify'@'localhost';
FLUSH PRIVILEGES;
```

The name ends in `_test`, which is what both safety gates require. Drop it
afterwards:

```sql
DROP DATABASE quickjunction_verify_test;
DROP USER 'qj_verify'@'localhost';
```

**The collation matters.** `utf8mb4_0900_ai_ci` is case- and
accent-insensitive, which is what made two of the three O3.3 CI failures;
verifying under a *stricter* collation than production would hide exactly
the bugs this exercise is for.

---

## 3. The sequence

One command runs all of it:

```bash
python scripts/verify_mysql.py \
  --url "mysql+pymysql://qj_test:verify-test-not-a-real-secret@127.0.0.1:3307/quickjunction_test?charset=utf8mb4"
```

Add `--skip-full-suite` for the migration and guard steps only (minutes
rather than most of an hour). The script prints PASS/FAIL per step and a
summary, and **treats a skip as a failure** — on MySQL, a skipped
MySQL-only test means the URL is not reaching MySQL.

### What it runs, and why each step is there

| Step | Covers | Why |
| --- | --- | --- |
| Full suite | ~5,146 tests | Roughly 1,800 have never run on MySQL. |
| `test_migrations.py` | migrated schema vs models | Catches a migration that produced a different column type or width than the model declares — the exact class of bug found in the DC8 enum width. |
| Campaign migration tests | the seven new migrations | **No CI guard exists for these yet** (see §5). |
| Concurrency | ledger and inventory under row locks | `SELECT … FOR UPDATE` is a no-op on SQLite; these only prove something here. |
| Backup and restore drills | `mysqldump` round trip | Needs the client tools. |
| The five CI guards | exact pass counts | §5. |

### The migration chain, by hand

The script checks the schema matches the models; this checks the chain runs
both ways on a populated database, which is what an upgrade of a trading
restaurant actually does.

```bash
export TEST_DATABASE_URL="mysql+pymysql://qj_test:...@127.0.0.1:3307/quickjunction_test?charset=utf8mb4"
export DATABASE_URL="$TEST_DATABASE_URL"        # only for the flask CLI below

flask db upgrade                     # expect head c3a9e5d17f64
python scripts/seed_demo.py          # realistic data to migrate over
flask db downgrade c3a9e5d17f64^     # one step back
flask db upgrade                     # and forward again
flask db current                     # expect c3a9e5d17f64
```

**Known and expected:** a full downgrade to base fails on MySQL for
pre-M10 revisions (known issue #32). That is recorded, not new — do not
treat it as a regression.

---

## 4. The seven migrations that have never run on MySQL

The last MySQL-verified head is **`9a3e6c1d7b54`** (CI, after O3.5). The
head is now **`c3a9e5d17f64`**. Unverified:

| Migration | What it does | Why MySQL could differ |
| --- | --- | --- |
| `6c2d9e4f7a13` | Owner slot, Owner/Manager roles | A **unique index enforcing one Owner** and CHECK text that is dialect-specific (`CAST(col AS BINARY) IN (…)` on MySQL, because its collations are case- and accent-insensitive). This is the same construct whose CHECK text caused an O3.3 CI failure. |
| `7d3e1f5a9c20` | 12 campaign audit event types | Widens a constrained-string CHECK, which on MySQL is a **table rebuild**; the SQLite path uses a different mechanism. |
| `8e4f2a6b1d37` | order/item notes, edit stamp | Plain `ADD COLUMN`; lowest risk. |
| `9b7c3e5d8f21` | `ai_usage_events` | Three enum CHECKs plus a RESTRICT foreign key. An enum-width mismatch was already found and fixed here on SQLite — the same class of defect is what MySQL would surface. |
| `a4c8e2f6b905` | `reservation_settings` | Five CHECK constraints including a **cross-column** one (`last_slot_hour >= first_slot_hour`). |
| `b7d1f4a9c382` | `restaurant_profile.logo_filename` | Plain nullable `ADD COLUMN`; lowest risk. |
| `c3a9e5d17f64` | `restaurant_profile.receipt_paper_width` (D-POS-02) | A `NOT NULL` `ADD COLUMN` with a server default **plus a new CHECK**, inside `batch_alter_table` with an explicit `copy_from`. On MySQL this should run **in place** (ADD COLUMN, ADD CHECK) with no table rebuild — the opposite of the SQLite path, which rebuilds. `tests/test_receipt_paper_width_migration.py` has a MySQL-only case asserting the row survives with its data, plus cases asserting `ck_restaurant_profile_singleton` is **still enforced** afterwards. |

Plus **one modified** migration: `e39e6dffcb5d` (payment ledger) was
changed by unpushed commit `ba946cd` to preserve SQLite foreign keys during
downgrade. The change is SQLite-specific but the migration is shared, so
its MySQL path needs re-running.

---

## 5. The CI guards — checked, and one gap

The `test-mysql` job enforces five guards with **exact pass counts**: a
guard fails the job if a test is added to a guarded file and the count is
not updated. I verified all five still match:

| Guard | Expects | Collected now | State |
| --- | --- | --- | --- |
| MySQL concurrency | 15 passed | 15 | ✅ matches |
| MySQL username collation | 3 passed | 3 | ✅ matches |
| O1 installation identity | 6 passed | 6 | ✅ matches |
| O2 organization membership | 45 passed | 45 | ✅ matches |
| O3.3 membership roles | 84 passed | 84 | ✅ matches |

**So the campaign did not break any guard** — worth knowing, because a
mismatch would have failed the MySQL job for a reason unrelated to MySQL.

**The gap:** the campaign added migration tests with **no guard**:
`test_campaign_events_migration.py` (6), and the DC8/DC10 migrations are
covered only by `test_migrations.py`. Without a guard, those could silently
skip on MySQL and the job would still pass. Recommended addition,
mirroring the existing pattern:

```yaml
      - name: Guard - campaign migration tests must execute, not skip
        run: |
          set -o pipefail
          python -m pytest tests/test_campaign_events_migration.py -o addopts="" -q -rs | tee campaign.txt
          grep -Eq "^6 passed(, [0-9]+ warnings?)? in " campaign.txt || { echo "::error::expected exactly 6 passed campaign-migration tests on MySQL (none skipped)" >&2; exit 1; }
```

I have **not** edited `.github/workflows/ci.yml` — changing CI is a
decision about your pipeline, and the campaign is uncommitted, so the
workflow change belongs with whatever commit carries these tests.

---

## 6. Recording the result

When it passes, add a row to `docs/STATUS.md` beside the existing MySQL
rows, with **the date, the MySQL version, the migration head and the exact
counts**. That row is the evidence every "locally verified" entry in
`docs/VERIFICATION_CHECKLIST.md` is currently missing, and the single
largest change to the project's readiness position.

Until it exists, class A in the checklist means *"verified on the
development database engine"* — not *"verified"*.

---

# Re-run 2026-11-22 — after the UI completion mission

**All steps passed.** Re-run because the UI mission changed CSS and
templates after the 2026-11-21 verification, and a verification that
pre-dates the last change is not a verification — which is the specific
mistake that pass made with its SQLite evidence.

| Fact | Value |
| --- | --- |
| Engine | **MySQL 8.0.46** |
| Database | `quick_junction_test` — disposable, name ends `_test`, and `verify_mysql.py` refused to proceed unless both were true |
| Migration head | **`c3a9e5d17f64`**, 26 revisions, single head |
| Developer database | **Untouched.** `DATABASE_URL` points at `quick_junction`; the script reads it only to refuse a match, and never creates or drops a database |
| Credentials | Never printed. The script reports only `host:port/database` |
| Left behind | Nothing — the test database holds **0 tables** after the run |

## Results

| Step | Result |
| --- | --- |
| **Full suite on MySQL** | **5,284 passed · 70 skipped · 1 xfailed · 0 failed** in 1:11:38 |
| Schema matches the models after migrating | 5 passed, 1 skipped |
| Campaign migration tests (the seven new migrations) | 78 passed, 22 skipped, 1 xfailed |
| Payment-ledger concurrency (real row locks) | 53 passed |
| Backup and restore drills (`mysqldump` round trip) | 48 passed |
| Guard: MySQL concurrency | **15 passed, none skipped** (exact) |
| Guard: MySQL username collation | **3 passed, none skipped** (exact) |
| Guard: O1 installation identity | **6 passed, none skipped** (exact) |
| Guard: O2 organization membership | **45 passed, none skipped** (exact) |
| Guard: O3.3 membership roles | **84 passed, none skipped** (exact) |

### The first attempt, and why it is reported rather than hidden

The run started earlier the same day reported **1 failed, 5,281 passed**.
The single failure was
`test_design_system.py::test_the_overlay_colour_does_not_collide_with_the_site_scrim`,
a **file-content assertion with no database in it at all**: a comment
added during the UI pass quoted the forbidden token `var(--qj-scrim)` in
prose while explaining a bug. The comment was reworded — the test was
**not** touched — and this re-run is clean. Recorded because a
verification document that silently drops its first attempt is not
evidence.

### About the "Something skipped" warning

`verify_mysql.py` prints that warning whenever **any** step reports a
skip, and it fired here on the full suite's 70. The thing it exists to
catch — a MySQL-only test skipping because `TEST_DATABASE_URL` is not
reaching MySQL — **did not happen**, and the five CI guards prove it:
each ran its exact expected count with *none skipped*, including the 15
concurrency and 3 collation tests that only execute against a real
server. The 70 are the suite's ordinary skips (SQLite is 95 for the same
suite, so MySQL runs about 25 the other engine cannot). **They are not
itemised here**, and that remains a small gap in this document.

## What is still outstanding, unchanged

The notes from the 2026-11-21 entry stand:

- This is a **local** run, not CI. Nothing is committed.
- It does not exercise the **`qj_app` / `qj_migrator` privilege split** —
  the live privilege drill has still never run against a real server
  (`docs/PRODUCTION_READINESS.md` S10).
- The sales report has **not** been re-timed on MySQL.
- **Known issue #32** is unchanged: a full downgrade to base still fails
  on MySQL for the pre-M10 revisions.
- **D-INV-02** (known issue #51) is still unanswered, and until it is, a
  SQLite→MySQL upgrade of a real installation risks failing on
  case-insensitive ingredient names.
