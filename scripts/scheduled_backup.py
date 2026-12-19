"""TAVORA -- unattended backup, run daily by the Windows scheduled task
"TAVORA Backup" (created by installer/install.ps1).

    python scripts/scheduled_backup.py

1. Runs the normal encrypted, checksummed backup (backup_database.py),
   including its retention policy.
2. When QJ_BACKUP_OFFSITE_DIR is set (a USB drive, a NAS share or a synced
   folder on another disk), copies the backup and its metadata there, reads
   the copy back and checks its SHA-256, and applies the same retention.
3. Records the outcome in instance/backup_status.json, which the admin
   dashboard reads to warn when backups fail or stop (and which the HQ
   heartbeat reports), and appends one line to logs/backup.log.

Exit status 0 only when every step succeeded. No password, key or DSN is
ever written to the status file or the log.

Configuration (.env): everything backup_database.py reads, plus
    QJ_BACKUP_OFFSITE_DIR   optional second copy, off this disk
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import backup_database  # noqa: E402  (loads .env)
from scripts._backup_common import BackupError, atomic_write_bytes, sha256_file  # noqa: E402

STATUS_FILE = ROOT / "instance" / "backup_status.json"
LOG_FILE = ROOT / "logs" / "backup.log"


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def copy_offsite(backup_dir: Path, meta, offsite_dir: Path, retention: int) -> Path:
    """Copy one backup (data + metadata) to ``offsite_dir`` and prove the
    copy is intact. Raises BackupError, leaving no half-written file under
    the final name."""
    offsite_dir.mkdir(parents=True, exist_ok=True)
    source = backup_dir / meta.file_name
    target = offsite_dir / meta.file_name
    partial = target.with_name(target.name + ".partial")
    shutil.copyfile(source, partial)
    if sha256_file(partial) != meta.sha256:
        partial.unlink(missing_ok=True)
        raise BackupError(f"Off-machine copy in {offsite_dir} does not match its checksum.")
    os.replace(partial, target)
    meta_name = Path(meta.file_name).name.split(".sql")[0] + ".json"
    atomic_write_bytes(offsite_dir / meta_name, (backup_dir / meta_name).read_bytes())
    backup_database.apply_retention(offsite_dir, meta.database, retention)
    return target


def write_status(status: dict) -> None:
    previous = read_status(STATUS_FILE)
    if not status["ok"]:
        status["last_success_at"] = previous.get("last_success_at")
    STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(STATUS_FILE, json.dumps(status, indent=2).encode())
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as log:
        log.write(f"{status['last_attempt_at']} {'OK' if status['ok'] else 'FAILED'} "
                  f"{status.get('file_name') or status.get('error')}\n")


def read_status(path: Path = STATUS_FILE) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def run(database_url: str | None, backup_dir: Path, key_file: Path | None, retention: int,
        offsite_dir: Path | None) -> dict:
    status = {"last_attempt_at": _now(), "ok": False, "offsite": bool(offsite_dir)}
    try:
        if not database_url:
            raise BackupError("DATABASE_URL is not set.")
        meta = backup_database.create_backup(database_url=database_url, backup_dir=backup_dir,
                                             key_file=key_file, encrypt=True, retention=retention)
        status.update(file_name=meta.file_name, size_bytes=meta.file_size_bytes)
        if offsite_dir:
            copy_offsite(backup_dir, meta, offsite_dir, retention)
        status.update(ok=True, last_success_at=status["last_attempt_at"])
    except (BackupError, OSError) as exc:
        # BackupError text is safe to log by contract; for OSError only the
        # class and the path-free errno text are kept.
        status["error"] = str(exc) if isinstance(exc, BackupError) else f"{type(exc).__name__}: {exc.strerror}"
    write_status(status)
    return status


def main() -> int:
    key = os.environ.get("QJ_BACKUP_ENCRYPTION_KEY_FILE")
    offsite = os.environ.get("QJ_BACKUP_OFFSITE_DIR")
    status = run(os.environ.get("DATABASE_URL"),
                 Path(os.environ.get("QJ_BACKUP_DIR", str(backup_database.DEFAULT_BACKUP_DIR))),
                 Path(key) if key else None,
                 int(os.environ.get("QJ_BACKUP_RETENTION_COUNT", "7")),
                 Path(offsite) if offsite else None)
    return 0 if status["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
