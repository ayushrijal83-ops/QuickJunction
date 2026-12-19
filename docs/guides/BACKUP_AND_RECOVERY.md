# Backups and recovery

## What runs by itself

The scheduled task **TAVORA Backup** runs `scripts\scheduled_backup.py`
every night at 23:30 (as SYSTEM). Each run:

1. Dumps the database with `mysqldump --single-transaction` (consistent, no
   locking of the live tills), verifies the dump is complete, **encrypts** it
   (Fernet: AES-128-CBC + HMAC-SHA256) and records its SHA-256 and every
   table's row count. A failed run never leaves a file under a final name.
2. Keeps the newest `QJ_BACKUP_RETENTION_COUNT` backups (installer default
   14), deleting older ones only after a successful backup. The newest is
   never deleted.
3. If `QJ_BACKUP_OFFSITE_DIR` is set, copies the backup there, **reads the
   copy back and checks its checksum**, and applies the same retention.
4. Writes the outcome to `instance\backup_status.json` and `logs\backup.log`.

**Alerts:** the admin dashboard shows a red *Backups* banner when the last
run failed, when no backup has succeeded for 26 hours, or (in production)
when none has ever run. With HQ linked, the HQ dashboard shows each branch's
last backup as OK / Failed / Overdue.

| Setting (`.env`) | Meaning |
|---|---|
| `QJ_BACKUP_DIR` | Local backup folder (installer: `%ProgramData%\TAVORA\backups`) |
| `QJ_BACKUP_ENCRYPTION_KEY_FILE` | The key (installer: `%ProgramData%\TAVORA\keys\tavora-backup.key`) |
| `QJ_BACKUP_RETENTION_COUNT` | How many backups to keep |
| `QJ_BACKUP_OFFSITE_DIR` | Optional second copy: USB drive, NAS share, or a synced folder |

To change the time: Task Scheduler > *TAVORA Backup* > Triggers.
To run one now: `runtime\python\python.exe scripts\scheduled_backup.py` in an administrator console.

## The key: without it no backup can be restored

Copy `tavora-backup.key` to **two** USB sticks kept away from the
restaurant (the owner's home, a safe). Do not keep it in the backup folder.
The backup metadata records the key's fingerprint so you can tell which key
a backup needs.

## Restoring

Always restore into an **empty** database first, check it, then switch.
`scripts\restore_database.py` refuses a target that is not empty, refuses a
target whose name does not end in `_test` unless you pass
`--allow-production-target --confirm "RESTORE <name>"`, verifies the
checksum before touching anything, and compares every table's row count with
the backup's record afterwards.

```bat
cd "C:\Program Files\TAVORA"
runtime\python\python.exe scripts\restore_database.py ^
  --backup "%ProgramData%\TAVORA\backups\quick_junction_20261219T173000Z.sql.enc" ^
  --target quick_junction_restore_test ^
  --key-file "%ProgramData%\TAVORA\keys\tavora-backup.key"
```

### Disaster: the server PC is dead

1. Install TAVORA on the replacement PC (`INSTALLATION.md`), but stop at the
   first-run setup (close the window).
2. Copy the latest backup (from `QJ_BACKUP_OFFSITE_DIR` or the USB copy) and
   the key to the new PC.
3. Stop the service: `TavoraService.exe stop`.
4. In MySQL, drop and recreate the empty `quick_junction` database
   (`docs/MYSQL_SETUP_HANDOFF.md` §4), then restore into it with
   `--target quick_junction --allow-production-target --confirm "RESTORE quick_junction"`.
5. Run Start > TAVORA > *Repair or reconfigure TAVORA* (applies any newer
   migrations), then start the service and sign in.
6. Re-install the new server's certificate on each device (new PC, new CA).

### An interrupted backup or restore

- A backup interrupted (power cut, full disk) leaves no file under its final
  name; the next run simply runs again. The dashboard shows the failure.
- A restore interrupted half-way leaves a partly filled target. Drop that
  target database and restore again; the backup file is never modified.

## Verified (2026-12-19, disposable MySQL 8.0.46)

A real scheduled backup with the DML-only runtime account, encrypted, copied
off-machine and checksum-verified; a deliberately corrupted copy refused
before restore ("checksum mismatch"); a restore of the off-machine copy into
an empty `_test` database with every table's row count matching. Failure,
corrupt-copy, unreachable-folder and status/alert logic are covered by
`tests/test_scheduled_backup.py`. **Not yet done:** a restore drill on the
pilot's real installation (`PILOT_CHECKLIST.md`).
