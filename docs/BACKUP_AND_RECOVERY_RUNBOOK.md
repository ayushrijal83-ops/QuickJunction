# Backup and recovery runbook

**Written 2026-11-22, from a drill that was actually run**, not from
reading the scripts. Every command below was executed end to end against
a disposable MySQL 8.0.46 database and the output is recorded in §6.

**Who this is for:** the person responsible for a TAVORA
installation at a restaurant. It assumes you can open a terminal on the
machine the database runs on, and nothing else.

> **A backup you have never restored is not a backup.** The scripts have
> existed since M7.2 and their drills pass in CI. What did not exist
> until today was a written procedure a human could follow at 23:00 with
> the restaurant closed and the database broken. That is this document.

---

## 1. What is still missing, stated first

So that nobody reads this and concludes backups are handled. They are
**not**, operationally:

| Missing | Consequence |
| --- | --- |
| **Nothing runs a backup unattended** | A backup happens only when someone remembers. §3 gives the scheduler command; it has been registered nowhere |
| **No alerting** | A backup that starts failing fails silently until someone needs it |
| **No off-machine copy** | The disk that holds the database holds the backups. One hardware failure loses both |
| **No key escrow** | The Fernet key is on that same machine. Lose it and every encrypted backup is permanently unreadable — there is no recovery path, by design |
| **Never drilled on a real installation** | There is no real installation yet |

These are infrastructure and process, not code. They are tracked in
`docs/PRODUCTION_READINESS.md` P1–P6 and
`docs/RMS_FINAL_REMAINING_WORK.md` §1.4.

---

## 2. Before you start: the three things you need

1. **`DATABASE_URL`** for the installation — the application's own.
2. **The encryption key file.** Backups are encrypted by default and the
   script refuses to run without a key unless you pass `--no-encryption`.
   Generate one *once*, at install time:
   ```
   python scripts/backup_database.py --generate-key /secure/path/qj_backup.key
   ```
   **Store it somewhere other than the backup directory and other than
   this repository.** The script says so too. A key sitting beside the
   backups protects against nothing.
3. **`mysqldump` and `mysql`.** The scripts find them inside the MySQL
   install folder when they are not on `PATH`; override with
   `QJ_MYSQLDUMP_PATH` if needed.

Set these once in the operator's environment:

```
export DATABASE_URL="mysql+pymysql://qj_user:...@127.0.0.1:3306/quick_junction"
export QJ_BACKUP_DIR="/var/backups/quickjunction"          # NOT inside the repo
export QJ_BACKUP_ENCRYPTION_KEY_FILE="/secure/path/qj_backup.key"
export QJ_BACKUP_RETENTION_COUNT=7
```

---

## 3. Taking a backup

```
python scripts/backup_database.py
```

It runs `mysqldump --single-transaction`, so it is **consistent without
locking the live application** — safe during service.

What a good run looks like (abridged from the real drill):

```
==> Backing up database 'quick_junction_test' on 127.0.0.1:3306
    [OK] Using C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe
==> Running mysqldump (--single-transaction, consistent snapshot)
    [OK] Dump verified complete: 57,597 bytes
==> Encrypting backup at rest (Fernet / AES-128-CBC + HMAC-SHA256)
==> Recording table row counts for later restore verification
==> Backup complete
    [OK] quick_junction_test_20261122T141330Z.sql.enc (76,876 bytes, sha256 f36313c7a1d6674a...)
```

**Check three things, every time:**

1. The last line says **Backup complete**. A failed backup never leaves a
   file under its final name, so a half-written dump cannot be mistaken
   for a good one.
2. A `.json` sidecar was written beside the `.sql.enc`. It holds the
   checksum and the per-table row counts the restore verifies against.
   Without it a restore cannot be verified.
3. The size is plausible against yesterday's. A backup that suddenly
   shrinks is the shape data loss takes.

### Scheduling it (not yet done anywhere)

Windows, daily at 03:00:

```
schtasks /Create /SC DAILY /ST 03:00 /TN "QuickJunction backup" ^
  /TR "C:\path\to\python.exe C:\path\to\scripts\backup_database.py"
```

Linux cron:

```
0 3 * * *  cd /opt/quickjunction && /usr/bin/python3 scripts/backup_database.py >> /var/log/qj-backup.log 2>&1
```

Registering this is step one of making backups real. **Then check the
next morning that it ran** — an unverified schedule is not a schedule.

---

## 4. Restoring — the part that matters

> **Never restore over a live database to "try it".** The tool refuses a
> target that already has tables, and that refusal is a feature. If you
> are tempted to force it, stop and make a fresh database instead.

### 4.1 Rehearsal (do this quarterly, into a scratch database)

```sql
CREATE DATABASE quick_junction_restore_test
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

```
python scripts/restore_database.py \
    --backup /var/backups/quickjunction/quick_junction_20261122T141330Z.sql.enc \
    --target quick_junction_restore_test
```

The tool, in order:

1. **Verifies the SHA-256 checksum** against the sidecar *before touching
   the target*.
2. **Verifies the encryption key** matches the backup's fingerprint —
   so a wrong key fails immediately rather than half-way.
3. Checks the target is reachable **and empty**. It refuses otherwise:
   > `Target database '...' already has 19 table(s) ... Restore targets
   > must be completely empty`
4. Decrypts, replays through `mysql`.
5. **Verifies every table's row count** against what backup time
   recorded, and prints each one.

A good run ends with `Restore complete and verified`.

### 4.2 Verify the data, not just the row counts

Row counts prove nothing was dropped. They do not prove the money is
right. Run the standing integrity audit **against the restored database**:

```
python scripts/audit_payment_ledger.py \
    --database-url "mysql+pymysql://.../quick_junction_restore_test"
```

Expected:

```
==> Integrity findings
    [OK] none -- the ledger is internally consistent with Order.amount_settled
         and the legacy payments table
```

It is read-only and exits 1 on any finding, so it works as a health check
in a script. **A restore with ledger findings is not a successful
restore** — stop and escalate rather than putting it into service.

Then spot-check one real order by hand: its total, its settled amount and
its ledger entries should match the source exactly.

### 4.3 A real recovery

Same procedure, with three differences:

1. **Stop the application first.** A restore replays `CREATE TABLE`; a
   running app writing into a half-restored schema is a second incident.
2. The target is the production database, so the tool demands you mean
   it:
   ```
   python scripts/restore_database.py --backup <path> \
       --target quick_junction \
       --allow-production-target --confirm "RESTORE quick_junction"
   ```
   It still refuses unless the target is empty — so you must consciously
   drop or rename the broken database first. **Rename rather than drop**
   if you have the disk: the broken copy is evidence.
3. **If the runtime account's DDL has been revoked** (M7.3
   `narrow-runtime`), it cannot create tables. Add
   `--rotate-migration-credentials`, which mints a one-time `qj_migrator`
   password, restores with it, and rotates it away afterwards whether the
   restore succeeded or not.

Afterwards: run §4.2's audit, start the application, and check the
kitchen board and the order queue before taking a single order.

---

## 5. What you lose

Everything written since the last backup. With a nightly 03:00 schedule
that is **up to one full trading day**, which for a restaurant means a
day of orders, payments and stock movements.

There is no point-of-failure recovery, no binlog replay and no replica.
If a trading day is too much to lose, that is a decision to raise before
the pilot, not after an incident.

---

## 6. Drill evidence — 2026-11-22

Run end to end against disposable databases. The developer database
`quick_junction` was never touched.

| Step | Result |
| --- | --- |
| Engine | MySQL **8.0.46**, collation `utf8mb4_unicode_ci` |
| Source | `quick_junction_test`, migrated to head `c3a9e5d17f64` and seeded, plus one takeaway order **part-paid** (total 562.74, settled 100.00, one `cash` ledger entry) |
| Backup | **OK** — 57,597-byte dump, encrypted to 76,876 bytes, `sha256 f36313c7a1d6674a…`, `.json` sidecar written |
| Integrity before restore | **OK** — checksum verified, key fingerprint matched |
| Refusal on a non-empty target | **Correctly refused** `quick_junction_restore_test` while it held 19 tables from an earlier drill |
| Restore | **OK** into the emptied `quick_junction_restore_test` |
| Row-count verification | **OK** — all 19 tables matched, including `orders: 1`, `payment_ledger_entries: 1`, `users: 3`, `menu_items: 18` |
| Ledger audit after restore | **OK — 0 findings**, exit 0 |
| Business-data equivalence | **Exact.** Source and restored both: order `1`, total `562.74`, settled `100.00`, ledger `payment / 100.00 / cash`, head `c3a9e5d17f64` |

**What this drill does not prove:** that a restore works on the pilot's
hardware, at production data volume, under time pressure, by someone who
has not done it before. Rehearse it on the real installation before the
restaurant depends on it.
