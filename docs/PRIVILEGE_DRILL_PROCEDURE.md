# Database privilege-separation drill — procedure

**Status: NOT PERFORMED against a real MySQL server.** Until a dated entry
exists in section 6, `docs/PRODUCTION_READINESS.md` S10 stays IN PROGRESS.
The drill is proven today only by mocked tests, and by the mocks' own
description of what MySQL would do.

M7.3 split the database accounts: a **runtime** account
(`SELECT, INSERT, UPDATE, DELETE`) that the application connects as, and a
separate **migrator** account that also holds `CREATE, ALTER, DROP, INDEX,
REFERENCES`, used only through `MIGRATION_DATABASE_URL`. The claim to prove
is that MySQL itself — not convention — refuses DDL to the runtime account.

## Two different checks — do not confuse them

| Check | Needs | Proves | Where |
| --- | --- | --- | --- |
| **Shape check** | Only the app's own `DATABASE_URL` | The account the app connects as holds no DDL grants | `scripts/check_db_privileges.py` |
| **Live drill** | An administrator credential on a **disposable** server | The separation actually works: migrator migrates, runtime does DML, runtime is denied DDL | `tests/test_privilege_separation.py::test_live_privilege_separation_drill` |

The shape check is read-only (`SHOW GRANTS FOR CURRENT_USER()`) and safe on
a pilot host. The live drill creates and drops accounts and **must never be
pointed at a real installation's server schema**.

## A. Live drill (disposable environment only)

Preconditions — all must hold, otherwise stop:

1. A MySQL 8.0 server that holds **no real data** (a laptop container or a
   scratch VM). Not the pilot server.
2. A database whose name ends in `_test`; the test helper refuses any other.
3. An administrator login able to `CREATE USER` / `GRANT` / `REVOKE`.

Steps (PowerShell; set the password in the session only — never write it to
a file or the repository):

```powershell
$env:TEST_DATABASE_URL = "mysql+pymysql://<user>:<pw>@127.0.0.1:3306/quickjunction_test"
$env:QJ_MYSQL_ADMIN_USER = "root"
$env:QJ_MYSQL_ADMIN_PASSWORD = Read-Host -MaskInput "admin password"
.\.venv_new\Scripts\python -m pytest tests/test_privilege_separation.py -k live_privilege -v -rs
```

What the test does: creates two randomly-named accounts on the disposable
database, runs the **real migration chain** as the migrator, proves the
runtime account can `SELECT`/`INSERT`, proves it is **denied** `CREATE`/
`ALTER`/`DROP`, then drops both accounts and every table.

**Pass** = `1 passed`, **not** `1 skipped`. A skip (missing variable,
failed admin login) is *not* a pass; the `-rs` flag prints the reason. Record
the exact output.

Then exercise the credential-rotation path the mocks cover:

```powershell
# into a scratch database only
.\.venv_new\Scripts\python scripts\restore_database.py --help
# follow docs/BACKUP_AND_RECOVERY_RUNBOOK.md section 4.1 with --rotate-migration-credentials
```

## B. Shape check on the pilot host (read-only, safe)

```powershell
.\.venv_new\Scripts\python scripts\check_db_privileges.py
```

Exit codes: **0** narrowed (good) · **1** the runtime account still holds
DDL · **2** the check could not run. Exit 1 on an installation created
before M7.3 is expected until an operator deliberately runs
`python scripts\db_setup.py narrow-runtime`; nothing runs it automatically.
Take a backup first (`docs/BACKUP_AND_RECOVERY_RUNBOOK.md` section 3).

## C. After narrowing, prove the application still works

1. `GET /readyz` is ready.
2. Take, pay and refund a demo order; print its receipt.
3. Run `scripts/audit_payment_ledger.py` — exit 0.
4. Apply a no-op migration check (`flask db current`) **as the migrator**
   (`MIGRATION_DATABASE_URL`), not as the runtime account.

## 5. What this procedure does not cover

- The migrator's password is intentionally never persisted; how the
  operator stores or re-mints it is an operational decision for the pilot.
- MySQL account `host` patterns (`localhost` vs `127.0.0.1` vs a LAN
  address) must match how the app connects; the drill creates both.
- It says nothing about network exposure of port 3306 — keep it bound to
  the loopback or a private LAN.

## 6. Drill evidence

| Date | Environment | Command | Result | Operator |
| --- | --- | --- | --- | --- |
| *none yet* | | | | |
