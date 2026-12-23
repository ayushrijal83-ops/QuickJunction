# Working state

**Last updated:** 2026-12-23
**Read this first; update it at the end of every session.**

## Where things stand

RMS v1 is feature-complete for its approved scope. The 2026-12-19 session
built the restaurant install path (installer, Windows service, LAN HTTPS
without internet, first-run wizard, scheduled backups) and finished HQ's
migrations and backup monitoring. **Committed locally on 2026-12-19
(user-approved); not pushed.** Item-by-item status:
`docs/PILOT_COMPLETION_TRACKER.md`.

### Git

| Repo | Branch | State |
|---|---|---|
| QuickJunction | `main` | QR ordering (`f1a4d58`) and its 2026-12-23 hardening committed and pushed (user-approved) |
| TavoraHQ | `main` @ `3f17690` | local only, no remote |
| TavoraHQ | `feature/hq-ui-overhaul` @ `3f17690` | created 2026-12-19 from `main`; holds the **uncommitted HQ platform build** (below). No commits, push or merge to `main` without user approval |

## HQ platform build (2026-12-19, TavoraHQ, uncommitted, awaiting commit approval)

Session sign-in with users, 9 built-in roles + custom roles, restaurant/branch
tenant scope; restaurants, branch lifecycle and token issue/rotate in the web
app; monitoring, health history, backups, RMS versions; plans,
subscriptions, licenses, manual payments with verification; AI relay
switch/limits/usage; alerts; audit log; security centre; settings; search;
CSV exports; light/dark design system. Migration `0003_hq_platform`. Needs
`HQ_SECRET_KEY` in HQ's `.env` now. Detail: `TavoraHQ/docs/ARCHITECTURE.md`
(decisions HQ-D1..D12), `docs/TRACKER.md`, `docs/RMS_INTEGRATION_CONTRACT.md`.
Tests 74 passed; ruff clean; browser-checked on a scratch DB (desktop, light
and dark; mobile not verified). No RMS code changed. Blocked by decision:
sales analytics (HQ-D3), invoices (legal fields).

## Done on 2026-12-19

1. **CI failure fixed.** `d5f1a8c3e297.downgrade()` dropped the FK-backing
   index `ix_ai_chat_messages_user_id_id` before the table (MySQL 1553). Now
   drops the table alone. Same defect fixed in `abf997064564`,
   `8d5ba0171efe`, `d8f3bfd0e2a9` (known issue #32, closed), so the full
   base round trip runs on MySQL again (skip removed). The heartbeat test
   fixture leaked `alembic_version` between MySQL tests; it now drops it.
2. **AUTH-008 was already enforced** (all 74 workforce routes use
   `permission_required`); WORKING_STATE and a test docstring were stale.
   Corrected, plus a test pinning every workforce route to its permission.
3. **Gemini default model** `gemini-2.0-flash` (shut down 2026-06-01) →
   `gemini-3.6-flash` in RMS and HQ `.env.example`.
4. **LAN access without internet:** `tavora_lan.py` (local CA, HTTPS on
   443, device-setup page on 80, strips forged `X-Forwarded-*`), started by
   `tavora_server.py`. New dependency `cheroot` (+2 pinned deps).
5. **Live pages self-recover** (kitchen, tables, order list, open order,
   staff dashboard): shared handler in `app/static/js/app.js`; meta refresh
   kept as `<noscript>` fallback.
6. **Installer:** `installer/` (build.ps1, tavora.iss, install.ps1,
   uninstall.ps1, TavoraService.xml). Build: `powershell -File
   installer\build.ps1` → `dist\TAVORA-Setup.exe`.
7. **First-run wizard:** `flask first-run` (CLI only, keeps Admin/Owner
   creation off the web).
8. **Backups:** `scripts/scheduled_backup.py` (daily task, off-site copy
   with checksum, `instance/backup_status.json`), admin dashboard banner,
   heartbeat fields `backup_ok`/`last_backup_at`.
9. **HQ:** Flask-Migrate (`0001_baseline` adopts a v1 DB, `0002` backup
   columns), backup column on the dashboard, `/healthz` checks the DB,
   `serve.py` (startup guard, rotating log, migrate on start), README.
   Fixed: in-process migration silenced HQ's logger.
10. **Privilege separation proven live** on MySQL (drill test fixed and run).
11. **Security:** dnspython pinned (2 CVEs; marker for py3.11+), LAN
    listener CRLF/redirect hardening. Shipped runtime: pip-audit clean.
12. **Docs:** `docs/guides/` (10 guides), decisions D-LEGAL-01..04,
    D-OPS-01..02 added to `docs/DECISIONS_PENDING.md`, STATUS #32 closed.

**Tests (local):** see "Test results" below.

## QR ordering hardening (2026-12-23, committed and pushed)

QR ordering itself is committed (`f1a4d58`). This session reviewed it and
fixed, each with a test that failed first:

- **Double orders on a shared cart.** The cart was emptied in a second commit
  after the order. It is now claimed inside the order's transaction by a
  conditional UPDATE; cart edits use the same compare-and-swap.
- **Visits never ended** (`revoked_at` was never set): the last party could
  order to a cleared table, and a returning guest got the old bill. A visit is
  now over when its orders are completed and paid and the table is Available.
- **HTTP 500 on downloads** for table names in Nepali script (header encoding).
- **The kitchen note was lost** when an order was refused.
- Guest pages are `no-store`; PDF money uses the same digit grouping as screens.

Added: English/Nepali switch, search, photos, +/- buttons without a page
reload (`static/js/table_order.js`, optional), progress on the bill, and *This
guest's bill* on the staff order page. No migration, route, permission or
dependency change. Guide and D-QR-04 updated.

Also fixed: `migrations/env.py` switched off the app's own loggers after an
in-process migration, which made `test_authz_shadow` fail when it ran after a
migration test (already so on `f1a4d58`).

Tests (local, 2026-12-23): SQLite full suite on the final code, 5703 passed,
104 skipped, 1 xfailed, 0 failed. MySQL 8.0.46 (disposable): `test_mysql_concurrency.py` (new shared-cart
race test included) and the QR tests pass. Guest pages checked in Chrome at
390 px, light and dark. Not checked: real phones, the new staff panel in a
browser, Redis tests. Installer not rebuilt.

### Independent review of the above (2026-12-23, committed and pushed)

A fresh reviewer found ten faults in the pushed hardening; all are fixed. The
worst: a visit ended when orders were *completed*, so a seated guest was
refused dessert and their unpaid first round dropped off the bill. Also: fast
taps lost, Send racing a tap, one phone overwriting another's quantity, a page
reload resending a refused order, notes lost on a deadlock or the rate limit,
guest pages too wide with a long restaurant name. Rule: `tables.finished_visits`,
`table_qr.visit_ended`, `tables.takes_guest_orders`. `static/js/table_order.js`
has **no automated test** (checked by script in headless Chrome only).

Tests (local): SQLite full suite 5715 passed, 104 skipped, 1 xfailed, 0 failed
(run in batches: five or more parallel shards can exhaust this PC's memory).
MySQL 8.0.46: concurrency and QR files, 70 passed. CI was green for `4bc7737`,
which still has these ten faults: **build the installer from a later commit.**

## Next steps (in order)

0. Rebuild `TAVORA-Setup.exe` (it predates QR ordering).
1. Confirm CI is green. On `510b65f` SQLite, MySQL (5716 passed, all guards)
   and Redis passed; only the dependency audit failed, on Pillow
   CVE-2026-137940 (no fixed release; not reachable from TAVORA). It is
   ignored by ID in `ci.yml` (user-approved): **remove that flag and raise the
   Pillow pins in `requirements.txt` when Pillow releases a fix.**
2. **Run the installer on a clean Windows PC/VM** and tick
   `docs/guides/PILOT_CHECKLIST.md` §1. It has been built, never executed.
3. **Answer D-LEGAL-01 / D-POS-02** (accountant or IRD): possibly blocks the pilot.
4. **Real Gemini call** through HQ with a real key.
5. Deploy HQ (server, HTTPS, private Git remote).

## Open items and risks

- Installer, service, MySQL provisioning and firewall steps: **never run**.
- Physical hardware: untested (`docs/guides/HARDWARE.md` checklist).
- Windows `curl` (Schannel) rejects the local CA certificate (no revocation
  list); browsers accepted it in the headless-Chrome checks.
- D-INV-02 must be decided before any SQLite→MySQL move.
- Test runs rewrite `data/processed/v*/` files with identical content (pre-existing).

## Local test environment notes

- A disposable MySQL 8.0.46 can run from the installed binaries on port
  3399 (scratch data dir); never touch the installed server. Start it with
  `--skip-log-bin --innodb-flush-log-at-trx-commit=0` or the full suite
  takes hours.
- HQ tests run with the RMS venv: `cd ..\TavoraHQ && ..\QuickJunction\.venv_new\Scripts\python -m pytest`.

## Test results (2026-12-19, local, not CI)

| Suite | Result |
|---|---|
| RMS, SQLite (Python 3.10) | **5407 passed, 103 skipped, 1 xfailed, 0 failed** (skips: 48 MySQL-only, 23 Redis, 32 permission cases N/A to legacy roles) |
| RMS, MySQL 8.0.46 disposable | **5426 passed, 82 skipped, 1 xfailed, 2 failed**; the 2 were `test_decision_register` collected with the old pins mid-run; rerun on MySQL: 7/7 pass |
| RMS migration files on MySQL | 149 passed, 21 skipped (SQLite-only), 1 xfailed; full base round trip included |
| Privilege-separation live drill (MySQL) | passed (first time ever run) |
| TavoraHQ | 74 passed (feature/hq-ui-overhaul, uncommitted) |
| Real-browser checks (headless Chrome) | kitchen reconnect drill; form sign-in over LAN HTTPS |
| pip-audit, shipped runtime | no known vulnerabilities |

## Where the detail is

- Mission status: `docs/PILOT_COMPLETION_TRACKER.md`
- Operator guides: `docs/guides/`
- Open decisions: `docs/DECISIONS_PENDING.md`
- Known issues: `docs/STATUS.md`
- HQ: `D:\Projects\TavoraHQ\README.md`
