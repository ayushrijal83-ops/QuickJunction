"""``flask first-run``: the guided setup the installer starts on the server.

Admin and Owner creation stay CLI-only; this drives the real command,
services and transaction through Flask's CLI runner."""

from __future__ import annotations

import pytest

from app import cli as cli_module
from app.extensions import db as _db
from app.models.user import Role, User

PASSWORD = "Bootstrap-pass-42"


@pytest.fixture
def run(app, monkeypatch, installation_identity, tmp_path):
    import config

    monkeypatch.setattr(cli_module, "_is_interactive", lambda: True)
    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    runner = app.test_cli_runner()

    def _run(answers):
        return runner.invoke(args=["first-run"], input="\n".join(answers) + "\n")

    return _run, tmp_path / ".env"


def _answers(*, password=PASSWORD, offsite="", hq="", token="", ai="n"):
    answers = ["Himalayan Kitchen", "01-5550000", "Thamel, Kathmandu", "58mm",
               "owner", "owner@example.com", password, password, offsite, hq]
    if hq:
        answers += [token, ai]
    return answers


def test_first_run_creates_the_owner_and_the_restaurant(run):
    invoke, env = run
    result = invoke(_answers(offsite="E:\\TAVORA-backups"))
    assert result.exit_code == 0, result.output
    assert PASSWORD not in result.output
    owner = _db.session.query(User).filter_by(username="owner").one()
    assert owner.role is Role.OWNER
    from app.services.restaurant import get_restaurant
    from flask import g

    g.pop("restaurant", None)
    profile = get_restaurant()
    assert profile.name == "Himalayan Kitchen" and profile.receipt_paper_width.value == "58mm"
    assert "QJ_BACKUP_OFFSITE_DIR=E:\\TAVORA-backups" in env.read_text()


def test_the_hq_link_is_written_and_ai_stays_off_unless_chosen(run):
    invoke, env = run
    result = invoke(_answers(hq="https://hq.example.com", token="branch-secret-token"))
    assert result.exit_code == 0, result.output
    text = env.read_text()
    assert "HQ_URL=https://hq.example.com" in text and "HQ_TOKEN=branch-secret-token" in text
    assert "AI_ENABLED" not in text
    assert "branch-secret-token" not in result.output


def test_a_plain_http_hq_address_is_refused(run):
    invoke, env = run
    result = invoke(_answers(hq="http://hq.example.com"))
    assert result.exit_code == 0, result.output
    assert not env.exists() or "HQ_URL" not in env.read_text()


def test_a_weak_password_is_asked_again_not_accepted(run):
    invoke, _ = run
    # username and email are asked again with the password on a retry
    answers = _answers()[:4] + ["owner", "owner@example.com", "short", "short",
                             "owner", "owner@example.com", PASSWORD, PASSWORD, "", ""]
    result = invoke(answers)
    assert result.exit_code == 0, result.output
    assert "Please try again." in result.output
    assert _db.session.query(User).filter_by(username="owner").one().role is Role.OWNER


def test_running_it_again_changes_nothing(run):
    invoke, _ = run
    assert invoke(_answers()).exit_code == 0
    result = invoke(_answers())
    assert "already set up" in result.output
    assert _db.session.query(User).count() == 1


def test_set_env_values_replaces_and_appends(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# keep\nSECRET_KEY=abc\nHQ_URL=old\n", encoding="utf-8")
    cli_module.set_env_values(env, {"HQ_URL": "https://new", "HQ_TOKEN": "t"})
    assert env.read_text() == "# keep\nSECRET_KEY=abc\nHQ_URL=https://new\nHQ_TOKEN=t\n"
    import click

    with pytest.raises(click.ClickException):
        cli_module.set_env_values(env, {"HQ_TOKEN": "a\nB=c"})
