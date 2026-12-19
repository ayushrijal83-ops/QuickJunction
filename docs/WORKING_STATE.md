# Working state

**Last updated:** 2026-12-19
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
| QuickJunction | `main` | `15a94cb` + this docs commit, local only; `origin/main` is still `8b8d74d` |
| TavoraHQ | `main` @ `3f17690` | local only, no remote |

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

## In progress: QR table ordering (2026-12-19, uncommitted, user has not approved a commit)

Guests scan a table QR, order from their phone and see their own bill and PDF.
Built in `app/services/table_qr.py`, `app/routes/table_order.py` (guest,
`/t/...`), admin routes in `app/routes/tables.py`, migration `a9c4e2f7b1d3`
(new head), templates `app/templates/table_order/` and `tables/qr_*.html`.
New deps: segno, fpdf2 (+Pillow, fonttools, defusedxml). Guest pages run over
plain HTTP on the LAN (port 80 listener passes `/t/` through), D-QR-01..04
recorded. Guide `docs/guides/QR_ORDERING.md`; status in the tracker. Pins
updated: routes 93→110, workforce map 74→83, rate limits +2, decisions 33→37,
migration head.

QR tests (local): SQLite full suite 5692 passed, 0 failed, 103 skipped
(environmental). MySQL 8.0.46 (disposable), the 40 affected test files (orders,
checkout, payments, kitchen, POS, MySQL drills, every migration, QR): 674
passed, 30 skipped (SQLite-only), 1 xfailed, 0 failed. A full MySQL run was not
completed locally (the matrix test crawls on the scratch server); CI will run it.
Redis tests not run locally (Docker daemon off). Installer not rebuilt with QR.

## Next steps (in order)

0. **QR table ordering is uncommitted:** ask the user to approve a commit; then rebuild `TAVORA-Setup.exe`.
1. **Ask the user before pushing RMS**, then confirm CI `test-mysql` is green.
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
| TavoraHQ | 33 passed |
| Real-browser checks (headless Chrome) | kitchen reconnect drill; form sign-in over LAN HTTPS |
| pip-audit, shipped runtime | no known vulnerabilities |

## Where the detail is

- Mission status: `docs/PILOT_COMPLETION_TRACKER.md`
- Operator guides: `docs/guides/`
- Open decisions: `docs/DECISIONS_PENDING.md`
- Known issues: `docs/STATUS.md`
- HQ: `D:\Projects\TavoraHQ\README.md`
