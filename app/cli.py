"""Operator commands (``flask <command>``).

``flask create-admin`` is the only supported way to create an administrator:
no HTTP route can (see app/services/auth.py). It is for creating the first
admin on a new installation, or another admin when none can sign in.

The password is only ever read from an interactive prompt with echo off --
never from a command-line argument (visible in ``ps`` and shell history) and
never from piped input -- and it is not printed or logged.

``flask installation show`` (O1) prints this installation's local
organization, branch and installation identity. It only reads; it never
creates or repairs an identity (see app/services/installation.py).

``flask organization members`` (O2) lists this organization's members, their
account role and status, their branch assignments, and any missing or
inconsistent relationship. It only reads; exit status 1 means it found an
inconsistency. Since DC1 the membership is what grants workforce access.

``flask owner show|designate|transfer|recover`` (AUTH-014/015, D-AUTH-06)
are the only way to create or move the Organization Owner: no web route
can. Every change needs a reason and an operator name, and transfer and
recovery need the new Owner's username typed again to confirm.
"""

from __future__ import annotations

import sys

import click
from flask import Flask
from sqlalchemy.exc import SQLAlchemyError

from app.services.auth import RegistrationError, RegistrationInput, create_admin
from app.services.installation import InstallationIdentityError, get_installation
from app.services.organization import check_consistency, list_members


def _is_interactive() -> bool:
    """A real terminal on stdin. Separate so tests can stand one in."""
    return sys.stdin.isatty()


def set_env_values(path, values: dict[str, str]) -> None:
    """Set ``KEY=value`` lines in a .env file, replacing existing keys and
    appending new ones; every other line is kept as it was."""
    for key, value in values.items():
        if "\n" in value or "\r" in value:
            raise click.ClickException(f"{key} cannot contain a line break.")
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    pending = dict(values)
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in pending:
            lines[i] = f"{key}={pending.pop(key)}"
    lines += [f"{k}={v}" for k, v in pending.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _first_run() -> None:
    """The guided setup. Creates the first administrator and makes them the
    Owner, saves the restaurant details, and records the optional HQ link and
    off-machine backup folder in .env. Admin and Owner creation stay CLI-only
    on purpose (no web route can create either); nothing secret is echoed or
    logged. Running it again on a set-up installation changes nothing."""
    from config import BASE_DIR, hq_url_is_safe
    from app.models.enums import ReceiptPaperWidth
    from app.services.ownership import OwnershipError, current_owner, designate_owner
    from app.services.restaurant import RestaurantError, RestaurantInput, get_restaurant, update_restaurant
    from app.models.user import Role, User
    from app.extensions import db

    if current_owner() is not None or db.session.query(User).filter_by(role=Role.ADMIN).first():
        click.echo("TAVORA is already set up: an administrator exists. Nothing was changed.")
        click.echo("Use the Settings pages after signing in, or 'flask create-admin' for another admin.")
        return

    click.echo("\n== 1/4  Restaurant ==")
    name = click.prompt("Restaurant name").strip()
    phone = click.prompt("Phone (optional)", default="", show_default=False).strip()
    address = click.prompt("Address (optional)", default="", show_default=False).strip()
    width = click.prompt("Receipt paper width", type=click.Choice([w.value for w in ReceiptPaperWidth]),
                         default=ReceiptPaperWidth.MM80.value)

    click.echo("\n== 2/4  Owner account (the person who runs the restaurant) ==")
    while True:
        username = click.prompt("Username").strip()
        email = click.prompt("Email").strip()
        password = click.prompt("Password", hide_input=True)
        confirm = click.prompt("Confirm password", hide_input=True)
        try:
            admin = create_admin(RegistrationInput(username=username, email=email,
                                                   password=password, password_confirm=confirm))
            break
        except RegistrationError as exc:
            for messages in exc.errors.values():
                for message in messages:
                    click.echo(f"  - {message}", err=True)
            click.echo("Please try again.")
    try:
        designate_owner(admin.username, operator=admin.username, reason="First-run setup")
    except OwnershipError as exc:
        _ownership_failed_echo(exc)
    current = get_restaurant()
    try:
        update_restaurant(admin, RestaurantInput(
            name=name, tagline=current.tagline, address=address or None, phone=phone or None,
            email=current.email, default_locale=getattr(current.default_locale, "value", "en"),
            receipt_paper_width=width))
    except RestaurantError as exc:
        for field, messages in exc.errors.items():
            click.echo(f"  - {field}: {'; '.join(messages)} (fix it later in Settings > Restaurant)", err=True)

    env_path = BASE_DIR / ".env"
    click.echo("\n== 3/4  Backups ==")
    click.echo("A backup runs every night on this PC. A second copy on a USB drive or another")
    click.echo("computer protects you if this PC's disk fails.")
    offsite = click.prompt("Folder for the second copy (blank to skip)", default="", show_default=False).strip()
    if offsite:
        set_env_values(env_path, {"QJ_BACKUP_OFFSITE_DIR": offsite})

    click.echo("\n== 4/4  TAVORA HQ (optional: remote monitoring and the AI assistant) ==")
    click.echo("The restaurant works fully without HQ. Leave blank if you have no HQ link yet.")
    hq_url = click.prompt("HQ address (https://...)", default="", show_default=False).strip()
    if hq_url:
        if not hq_url_is_safe(hq_url):
            click.echo("  - HQ must be an https:// address. Skipped; add HQ_URL to .env later.", err=True)
        else:
            token = click.prompt("HQ branch token", hide_input=True).strip()
            values = {"HQ_URL": hq_url, "HQ_TOKEN": token}
            if click.confirm("Turn on the AI business assistant (questions and sales summaries go through HQ to Gemini)?",
                             default=False):
                values["AI_ENABLED"] = "true"
            set_env_values(env_path, values)

    click.echo("\nSetup complete. Sign in as the owner at http://localhost:5000")
    click.echo("Other devices: open http://<this PC's address>/ once to install the certificate.")
    click.echo("If you entered HQ or backup settings, restart the TAVORA service to apply them.")


def _ownership_failed_echo(exc) -> None:
    for messages in exc.errors.values():
        for message in messages:
            click.echo(f"  - {message}", err=True)


def register_cli(app: Flask) -> None:
    @app.cli.command("create-admin")
    def create_admin_command() -> None:
        """Create an administrator account (prompts for every value)."""
        if not _is_interactive():
            # Without a terminal, getpass falls back to reading stdin in the
            # clear; refuse rather than accept a piped or empty password.
            raise click.ClickException(
                "create-admin must be run from an interactive terminal; it does not read "
                "passwords from piped input or arguments."
            )

        username = click.prompt("Username").strip()
        email = click.prompt("Email").strip()
        password = click.prompt("Password", hide_input=True)
        password_confirm = click.prompt("Confirm password", hide_input=True)

        try:
            user = create_admin(RegistrationInput(username=username, email=email,
                                                  password=password, password_confirm=password_confirm))
        except RegistrationError as exc:
            click.echo("Administrator NOT created:", err=True)
            for messages in exc.errors.values():
                for message in messages:
                    click.echo(f"  - {message}", err=True)
            sys.exit(1)
        except SQLAlchemyError as exc:
            # The service has rolled back. Only the error class is shown: a
            # SQLAlchemy message can embed statement parameters, which here
            # include the password hash.
            click.echo(
                f"Administrator NOT created: database error ({type(exc).__name__}). "
                "Check that the database is reachable and fully migrated (flask db upgrade).",
                err=True,
            )
            sys.exit(1)

        click.echo("Administrator created successfully.")
        click.echo(f"Username: {user.username}")

    @app.cli.command("first-run")
    def first_run_command() -> None:
        """Guided first-run setup on the server (the installer starts it)."""
        if not _is_interactive():
            raise click.ClickException("first-run must be run from an interactive terminal.")
        _first_run()

    @app.cli.group("installation")
    def installation_group() -> None:
        """This installation's local organization and branch identity."""

    @installation_group.command("show")
    def installation_show_command() -> None:
        """Show the installation identity (read-only)."""
        try:
            identity = get_installation()
        except InstallationIdentityError as exc:
            raise click.ClickException(str(exc))

        def hq(value: str | None) -> str:
            return value if value is not None else "not linked"

        click.echo(f"Organization:       {identity.organization_name}")
        click.echo(f"  Public ID:        {identity.organization_public_id}")
        click.echo(f"  HQ ID:            {hq(identity.organization_hq_id)}")
        click.echo(f"Branch:             {identity.branch_name}")
        click.echo(f"  Public ID:        {identity.branch_public_id}")
        click.echo(f"  HQ ID:            {hq(identity.branch_hq_id)}")
        click.echo(f"Installation ID:    {identity.installation_public_id}")
        click.echo(f"  Created:          {identity.installation_created_at:%Y-%m-%d %H:%M:%S}")
        click.echo(f"HQ linked:          {'yes' if identity.hq_linked else 'no'}")

    @app.cli.group("organization")
    def organization_group() -> None:
        """Organization membership and branch assignments (read-only)."""

    @organization_group.command("members")
    def organization_members_command() -> None:
        """List members, assignments and inconsistencies (read-only)."""
        from app.extensions import db
        from app.services.accounts import open_invitation_user_ids

        try:
            identity = get_installation()
            members = list_members()
            issues = check_consistency()
            invited = open_invitation_user_ids()
        except InstallationIdentityError as exc:
            raise click.ClickException(str(exc))
        finally:
            db.session.rollback()  # nothing was written; end the read transaction

        def account_state(m) -> str:
            if m.user_id in invited:
                return "invited"
            if not m.account_active:
                return "inactive"
            if m.role.value == "staff" and not m.staff_approved:
                return "pending approval"
            return "active"

        click.echo(f"Organization: {identity.organization_name}")
        click.echo(f"Branch:       {identity.branch_name}")
        click.echo(f"Members:      {len(members)}")
        click.echo("Workforce access follows the membership: an active membership and branch assignment, "
                   "with the stored role, decide what each account may do.")
        for m in members:
            click.echo("")
            click.echo(f"  {m.username}  (account: {m.role.value}, {account_state(m)})")
            org_role = m.organization_role.value if m.organization_role else "none"
            click.echo(f"    Membership:  {m.status.value} (organization role: {org_role})")
            if not m.assignments:
                click.echo("    Branches:    none")
            for a in m.assignments:
                branch_role = a.branch_role.value if a.branch_role else "none"
                click.echo(f"    Branch:      {a.branch_name} -- {a.status.value} (branch role: {branch_role})")
        click.echo("")
        if not issues:
            click.echo("Consistency:  OK")
            return
        click.echo(f"Consistency:  {len(issues)} issue(s)")
        for issue in issues:
            click.echo(f"  - [{issue.kind}] {issue.message}")
        sys.exit(1)

    @app.cli.group("owner")
    def owner_group() -> None:
        """Organization Owner designation, transfer and recovery (CLI-only)."""

    def _ownership_failed(exc) -> None:
        click.echo("Nothing was changed:", err=True)
        for messages in exc.errors.values():
            for message in messages:
                click.echo(f"  - {message}", err=True)
        sys.exit(1)

    @owner_group.command("show")
    def owner_show_command() -> None:
        """Show the current Owner and the Admins eligible to become one."""
        from app.services.ownership import current_owner, eligible_admins

        try:
            owner = current_owner()
            admins = eligible_admins()
        except (InstallationIdentityError, SQLAlchemyError) as exc:
            raise click.ClickException(f"Could not read ownership: {type(exc).__name__}")
        if owner is None:
            click.echo("Owner:            none")
        else:
            state = "active" if owner.is_active else "DEACTIVATED"
            click.echo(f"Owner:            {owner.username} ({state})")
        click.echo(f"Eligible admins:  {', '.join(a.username for a in admins) or 'none'}")

    def _change(action, username, operator, reason, needs_confirm):
        from app.services.ownership import OwnershipError

        confirm = click.prompt(f"Type {username} again to confirm") if needs_confirm else None
        try:
            if needs_confirm:
                change = action(username, operator=operator, reason=reason, confirm=confirm)
            else:
                change = action(username, operator=operator, reason=reason)
        except OwnershipError as exc:
            _ownership_failed(exc)
            return
        click.echo(f"{change.event.value}: {change.previous_owner or '-'} -> {change.new_owner}")

    _owner_options = [
        click.argument("username"),
        click.option("--operator", required=True, help="Who is carrying this out (recorded)."),
        click.option("--reason", required=True, help="Why (recorded)."),
    ]

    def _with_options(func):
        for option in reversed(_owner_options):
            func = option(func)
        return func

    @owner_group.command("designate")
    @_with_options
    def owner_designate_command(username: str, operator: str, reason: str) -> None:
        """Make an active, eligible Admin the first Owner."""
        from app.services.ownership import designate_owner

        _change(designate_owner, username, operator, reason, needs_confirm=False)

    @owner_group.command("transfer")
    @_with_options
    def owner_transfer_command(username: str, operator: str, reason: str) -> None:
        """Hand ownership from the active Owner to an eligible Admin."""
        from app.services.ownership import transfer_ownership

        _change(transfer_ownership, username, operator, reason, needs_confirm=True)

    @owner_group.command("recover")
    @_with_options
    def owner_recover_command(username: str, operator: str, reason: str) -> None:
        """Move ownership to an eligible Admin when the Owner cannot act."""
        from app.services.ownership import recover_ownership

        _change(recover_ownership, username, operator, reason, needs_confirm=True)

    @app.cli.group("audit")
    def audit_group() -> None:
        """The audit log: retention (STATUS #8, PRODUCTION_READINESS S9)."""

    @audit_group.command("retention")
    @click.option("--days", default=None,
                  help="Keep operational events this many days (default 365).")
    @click.option("--security-days", default=None,
                  help="Keep security events this many days (default 730).")
    @click.option("--apply", "do_apply", is_flag=True,
                  help="Actually delete. Without this it is a dry run.")
    @click.option("--operator", default=None,
                  help="Username of the operator running this, recorded in the audit row.")
    def audit_retention_command(days, security_days, do_apply, operator) -> None:
        """Report, or apply, audit-log retention.

        A dry run by default, because deleting an audit row destroys
        evidence and the first thing an operator should see is the size of
        the decision.
        """
        from app.extensions import db
        from app.models.user import User
        from app.services.audit_retention import apply_retention, plan
        from app.services.errors import ValidationError

        try:
            intended = plan(days, security_days)
        except ValidationError as exc:
            raise click.ClickException("; ".join(
                m for messages in exc.errors.values() for m in messages))

        click.echo(f"Operational events older than {intended.cutoff:%Y-%m-%d %H:%M}: "
                   f"{intended.operational_removed:,}")
        click.echo(f"Security events older than    {intended.security_cutoff:%Y-%m-%d %H:%M}: "
                   f"{intended.security_removed:,}")
        if intended.by_event:
            click.echo("\nBy event type:")
            for name, count in sorted(intended.by_event.items(), key=lambda kv: -kv[1]):
                click.echo(f"  {count:>8,}  {name}")

        if intended.total == 0:
            click.echo("\nNothing to remove.")
            return

        if not do_apply:
            click.echo(f"\n{intended.total:,} row(s) would be removed. "
                       "This was a dry run; nothing has been deleted.")
            click.echo("Take a backup first (scripts/backup_database.py) -- there is no "
                       "archive step, so a backup is the only way back.")
            click.echo("Re-run with --apply to delete.")
            return

        actor = None
        if operator:
            actor = db.session.query(User).filter_by(username=operator).first()
            if actor is None:
                raise click.ClickException(f"No account named {operator!r}.")

        try:
            result = apply_retention(days, security_days, actor=actor)
        except ValidationError as exc:
            raise click.ClickException("; ".join(
                m for messages in exc.errors.values() for m in messages))

        click.echo(f"\nRemoved {result.total:,} row(s). The deletion is recorded in the "
                   "audit log as 'audit_retention_applied', so the gap explains itself.")

    # ---------------------------------------------------------------- authz
    @app.cli.group("authz")
    def authz_group() -> None:
        """Workforce authorization (O3): review the shadow-mode evidence."""

    @authz_group.command("disagreements")
    @click.option("--days", default=None, type=int,
                  help="Only rows from the last N days. A log spanning a policy "
                       "change is two populations mixed together.")
    @click.option("--limit", default=25, show_default=True,
                  help="How many groups to print.")
    def authz_disagreements_command(days, limit) -> None:
        """Summarise the O3.6 shadow-mode disagreement log.

        AUTH-008 enforcement stays off until this log has been reviewed.
        This is that review, in a form a person can actually read: the
        disagreements grouped, and split by which way they differ.

        Read-only. One SELECT, nothing written, no policy changed, and
        this command cannot switch enforcement on.
        """
        from app.services.authz_review import NARROWS, WIDENS, coverage, summarise

        report = summarise(window_days=days)
        window = f"last {days} day(s)" if days else "all time"

        click.echo(f"O3.6 shadow-mode disagreements -- {window}")
        click.echo("=" * 72)

        if report.total == 0 and report.malformed == 0:
            click.echo("\nThe log is EMPTY.")
            click.echo("\nThat is not evidence of agreement -- it is the absence of evidence.")
            cover = coverage()
            click.echo("Shadow mode only records a row when the two answers differ, and only")
            click.echo(f"on the {cover['shadowed_routes']} workforce routes, so an empty log means")
            click.echo("either genuine agreement or no workforce traffic at all. Check the")
            click.echo("second before reading anything into the first.")
            click.echo(f"\nShadowed routes: {cover['shadowed_routes']}")
            click.echo("Accounts that have produced a disagreement: 0")
            return

        click.echo(f"\n  Total disagreements : {report.total:,}")
        click.echo(f"  WIDENS  (policy would ALLOW where the gate DENIED) : {report.widens:,}")
        click.echo(f"  NARROWS (policy would DENY  where the gate ALLOWED): {report.narrows:,}")
        click.echo(f"     of which expected (Owner/Manager, by design)    : {report.expected:,}")
        click.echo(f"     of which unexplained                            : {report.unexplained:,}")
        if report.malformed:
            click.echo(f"  Malformed rows (skipped, not guessed)              : {report.malformed:,}")
        if report.first_seen:
            click.echo(f"\n  Window observed: {report.first_seen:%Y-%m-%d %H:%M} "
                       f"to {report.last_seen:%Y-%m-%d %H:%M} (UTC)")

        click.echo("\nGroups, widening first:")
        click.echo("-" * 72)
        for group in report.groups[:limit]:
            flag = "WIDENS " if group.direction == WIDENS else "narrows"
            tag = "  (expected)" if group.expected else ""
            click.echo(f"\n[{flag}] x{group.count:<5} {group.permission}{tag}")
            click.echo(f"    route      : {group.route}")
            click.echo(f"    roles      : global={group.global_role} "
                       f"membership={group.membership_role or '-'}")
            click.echo(f"    reason     : {group.reason}")
            click.echo(f"    accounts   : {group.actors}")
            click.echo(f"    seen       : {group.first_seen:%Y-%m-%d} to {group.last_seen:%Y-%m-%d}")
        if len(report.groups) > limit:
            click.echo(f"\n... and {len(report.groups) - limit} more group(s); raise --limit.")

        cover = coverage()
        click.echo("\n" + "-" * 72)
        click.echo(f"Coverage: {cover['routes_with_disagreements']} of "
                   f"{cover['shadowed_routes']} shadowed routes have produced a "
                   f"disagreement, across {cover['accounts_with_disagreements']} account(s).")
        click.echo("Routes with no row are routes where the two answers agreed OR that "
                   "nobody exercised. This command cannot tell those apart.")

        click.echo("\n" + "=" * 72)
        if report.widens:
            click.echo("VERDICT: do NOT consider enforcement yet.")
            click.echo(f"{report.widens:,} disagreement(s) would GRANT access that nobody holds")
            click.echo("today. Each must be understood before AUTH-008 is discussed.")
        elif report.unexplained:
            click.echo("VERDICT: not yet.")
            click.echo(f"{report.unexplained:,} narrowing disagreement(s) are not the documented")
            click.echo("Owner/Manager case. Enforcing would withdraw access that is in use.")
        else:
            click.echo("The evidence holds no surprise: nothing would be widened, and every")
            click.echo("narrowing is the documented Owner/Manager case.")
            click.echo("\nThis is NOT an instruction to enforce. Switching AUTH-008 on is a")
            click.echo("product decision (D-AUTH-05) and needs the owner, not a clean report.")
