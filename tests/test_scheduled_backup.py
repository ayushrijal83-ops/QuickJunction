"""Unattended backups (scripts/scheduled_backup.py) and the dashboard alert
that reports them. The dump itself is backup_database.create_backup, which
has its own real-MySQL drills; here it is stood in for so the scheduling,
off-machine copy, status and alert logic can be tested on any engine."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from scripts import scheduled_backup
from scripts._backup_common import BackupError, BackupMetadata, sha256_file


@pytest.fixture
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduled_backup, "STATUS_FILE", tmp_path / "instance" / "backup_status.json")
    monkeypatch.setattr(scheduled_backup, "LOG_FILE", tmp_path / "logs" / "backup.log")
    return tmp_path


def _fake_backup(monkeypatch, counter=[0]):
    def create_backup(*, database_url, backup_dir, key_file, encrypt, retention):
        counter[0] += 1
        backup_dir.mkdir(parents=True, exist_ok=True)
        stem = f"tavora_2026010{counter[0]}T000000Z"
        data = backup_dir / f"{stem}.sql.enc"
        data.write_bytes(b"encrypted dump %d" % counter[0])
        meta = BackupMetadata("1", "2026", "tavora", "127.0.0.1", 3306, data.name, data.stat().st_size,
                              sha256_file(data), True, "fp", None, {})
        (backup_dir / f"{stem}.json").write_text(meta.to_json(), encoding="utf-8")
        return meta
    monkeypatch.setattr(scheduled_backup.backup_database, "create_backup", create_backup)


def test_a_successful_run_copies_off_machine_and_records_success(paths, monkeypatch):
    _fake_backup(monkeypatch)
    status = scheduled_backup.run("mysql+pymysql://u:p@h/tavora", paths / "local", None, 7, paths / "usb")
    assert status["ok"] and status["last_success_at"] == status["last_attempt_at"]
    copied = paths / "usb" / status["file_name"]
    assert copied.read_bytes() == (paths / "local" / status["file_name"]).read_bytes()
    assert (paths / "usb" / status["file_name"].replace(".sql.enc", ".json")).exists()
    assert json.loads(scheduled_backup.STATUS_FILE.read_text())["ok"] is True
    assert " OK " in scheduled_backup.LOG_FILE.read_text()


def test_a_failed_run_keeps_the_last_success_and_logs_no_secret(paths, monkeypatch):
    _fake_backup(monkeypatch)
    first = scheduled_backup.run("mysql+pymysql://u:p@h/tavora", paths / "local", None, 7, None)

    def broken(**kwargs):
        raise BackupError("mysqldump failed")
    monkeypatch.setattr(scheduled_backup.backup_database, "create_backup", broken)
    status = scheduled_backup.run("mysql+pymysql://u:s3cret@h/tavora", paths / "local", None, 7, None)
    assert not status["ok"] and status["error"] == "mysqldump failed"
    assert status["last_success_at"] == first["last_success_at"]
    for text in (scheduled_backup.STATUS_FILE.read_text(), scheduled_backup.LOG_FILE.read_text()):
        assert "s3cret" not in text
    assert "FAILED mysqldump failed" in scheduled_backup.LOG_FILE.read_text()


def test_a_corrupted_off_machine_copy_is_detected_and_not_left_behind(paths, monkeypatch):
    _fake_backup(monkeypatch)
    real_copy = scheduled_backup.shutil.copyfile

    def corrupting_copy(src, dst):
        real_copy(src, dst)
        with open(dst, "ab") as f:
            f.write(b"bit rot")
    monkeypatch.setattr(scheduled_backup.shutil, "copyfile", corrupting_copy)
    status = scheduled_backup.run("mysql+pymysql://u:p@h/tavora", paths / "local", None, 7, paths / "usb")
    assert not status["ok"] and "checksum" in status["error"]
    assert not any((paths / "usb").iterdir()), "no partial or corrupt file may remain"


def test_an_unreachable_off_machine_folder_is_a_failure(paths, monkeypatch):
    _fake_backup(monkeypatch)
    blocker = paths / "not-a-folder"
    blocker.write_text("x")
    status = scheduled_backup.run("mysql+pymysql://u:p@h/tavora", paths / "local", None, 7, blocker / "sub")
    assert not status["ok"] and status["error"]


def test_missing_database_url_is_a_recorded_failure(paths):
    status = scheduled_backup.run(None, paths / "local", None, 7, None)
    assert not status["ok"] and "DATABASE_URL" in status["error"]


# --- the dashboard alert -----------------------------------------------------------------

def _write_status(app, **status):
    from pathlib import Path

    path = Path(app.instance_path) / "backup_status.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(status), encoding="utf-8")
    return path


@pytest.fixture
def instance(app, tmp_path):
    original = app.instance_path
    app.instance_path = str(tmp_path / "instance")
    yield app
    app.instance_path = original


def test_alert_is_silent_when_backups_are_healthy(instance):
    from app.services.dashboard import backup_alert

    now = datetime.now(timezone.utc)
    _write_status(instance, ok=True, last_success_at=now.isoformat())
    with instance.app_context():
        assert backup_alert(now) is None


def test_alert_reports_a_failure_and_a_stale_backup(instance):
    from app.services.dashboard import backup_alert

    now = datetime.now(timezone.utc)
    with instance.app_context():
        _write_status(instance, ok=False, error="mysqldump failed")
        assert "failed: mysqldump failed" in backup_alert(now)
        _write_status(instance, ok=True, last_success_at=(now - timedelta(hours=30)).isoformat())
        assert "No successful backup since" in backup_alert(now)


def test_no_status_file_alerts_only_in_production(instance):
    from app.services.dashboard import backup_alert

    with instance.app_context():
        assert backup_alert() is None
        instance.config["ENV_NAME"] = "production"
        try:
            assert "No backup has run yet" in backup_alert()
        finally:
            instance.config["ENV_NAME"] = "testing"
