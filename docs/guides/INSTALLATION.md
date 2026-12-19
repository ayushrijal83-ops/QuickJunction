# Installing TAVORA on the restaurant's server PC

**Status (2026-12-19):** `TAVORA-Setup.exe` is built by `installer\build.ps1`
and its payload passes a start-up smoke test. **The installer has not yet been
run on a clean Windows PC.** Do that once (see "Before the first pilot")
before installing at a restaurant.

## What you need

- One Windows 10 or 11 (64-bit) PC that stays on during trading: the
  **server**. A wired network connection is best.
- The restaurant's own Wi-Fi/router. Tills, phones, tablets and the kitchen
  screen connect to the server through it. **No internet is needed to trade.**
- Internet **once**, during installation, only if the PC has no MySQL 8 yet.
- An administrator account on the PC.

## Install

1. Run `TAVORA-Setup.exe` and accept the defaults (installs to
   `C:\Program Files\TAVORA`).
2. A console window opens and configures everything. It asks:
   - a **MySQL administrator (root) password**. On a new MySQL it asks you to
     choose one: write it down and keep it safe; updates and repairs ask for
     it. It is not saved on the PC.
   - whether to mark the network **Private** if Windows marked it Public
     (only say yes on the restaurant's own network).
3. It then runs the **first-run setup** (below) and prints the addresses
   other devices use.

What the configurator does, in order (`installer\install.ps1`; safe to run
again at any time from Start > TAVORA > *Repair or reconfigure TAVORA*):

| Step | Detail |
|---|---|
| Runtime | Checks the private Python 3.11 bundled in `runtime\python` (nothing is installed system-wide). |
| `.env` | Creates it with a random `SECRET_KEY`, `APP_ENV=production` and backup settings. An existing `.env` is kept. |
| MySQL | Uses an existing MySQL 8 service, or installs MySQL with `winget` and creates a local-only service (`bind-address=127.0.0.1`). |
| Database | `scripts\db_setup.py setup`: creates the database, a DML-only **runtime** account (written to `.env`) and a **migration** account whose password is new on every run and never stored; applies migrations; verifies the schema; checks `/health` and `/menu`. |
| Backup key | Creates `%ProgramData%\TAVORA\keys\tavora-backup.key` (Administrators and SYSTEM only). **Copy it to a USB stick kept off-site.** |
| Permissions | The service runs as the low-privilege `LocalService` account with write access to `instance\` and `logs\` only; `.env` is readable by Administrators, SYSTEM and the service only. |
| Firewall | Rule *TAVORA (LAN)*: TCP 80 and 443 inbound, private/domain networks only. |
| Service | Installs and starts the **TAVORA** Windows service (starts with Windows, restarts after a crash), waits for `/health`. |
| Backups | Scheduled task *TAVORA Backup*, daily 23:30, as SYSTEM. |
| First run | `flask first-run` (below). |

## First-run setup

Runs in the same console (or later: `runtime\python\python.exe -m flask --app run.py first-run`
from the install folder, in an administrator console). It asks for:

1. **Restaurant**: name, phone, address, receipt paper width (58 mm or 80 mm).
2. **Owner account**: username, email, password (hidden; at least the length
   the password rules require). This account becomes the Organization Owner.
3. **Backups**: an optional folder for a second copy on another disk, USB
   drive or network share.
4. **TAVORA HQ** (optional): the HQ address (`https://` only) and the branch
   token HQ issued, and whether to turn on the AI assistant.

Administrator and Owner accounts can be created **only** here or with
`flask create-admin` / `flask owner ...` on the server itself; no web page can
create them. Running first-run again on a set-up installation changes nothing.

## The Windows service

| Task | How |
|---|---|
| Status | `services.msc` > *TAVORA Restaurant Server*, or `"C:\Program Files\TAVORA\TavoraService.exe" status` |
| Restart (after editing `.env`) | `TavoraService.exe restart` (administrator console) |
| Logs | `logs\app.log`, `logs\security.log`, `logs\backup.log`, `logs\install.log`, and the service console in `logs\service\` |

Stopping sends the server a clean shutdown; it is killed only if it has not
stopped after 20 seconds. After a crash Windows restarts it after 10 s, then
30 s, then 60 s.

## MySQL: supported provisioning

- **Automatic:** no MySQL on the PC → `winget install Oracle.MySQL` (needs
  internet once), then a local-only service is created.
- **Existing MySQL 8:** used as-is; you are asked for its root password.
- **Offline PC with no MySQL:** install *MySQL Community Server 8.0* from a
  USB copy of the MSI first, then run the installer.
- MySQL is not bundled inside `TAVORA-Setup.exe` (size, and its GPL licence
  needs an owner decision before redistribution).

## Upgrading

Run the new `TAVORA-Setup.exe` on the server. It stops the service, replaces
the program files (never `.env`, `instance\`, `logs\` or the database), then
the configurator **takes a backup before migrating** and stops the upgrade if
that backup fails. Rollback: `UPDATE_AND_UNINSTALL.md`.

## Before the first pilot

The installer has been built but never run end to end. On a spare Windows
PC (or a fresh VM), run it once and tick every line of
`PILOT_CHECKLIST.md` § "Installer acceptance".
