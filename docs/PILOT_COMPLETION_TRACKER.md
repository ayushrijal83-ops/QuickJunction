# Pilot completion tracker

**Updated 2026-12-19.** One line per mission item. The statuses are kept
apart on purpose:

- **IMPL**: code/scripts/docs exist.
- **AUTO**: automated tests exercise it and pass.
- **MANUAL**: checked by hand or in a real browser/server on the dev PC (named).
- **PROD**: running at a real restaurant. *Nothing is PROD yet.*
- **BLOCKED**: needs something outside engineering (named).

| # | Item | IMPL | AUTO | MANUAL | BLOCKED by |
|---|---|---|---|---|---|
| 1 | MySQL rollback failure (`d5f1a8c3e297`, FK-backed index) | ✓ | ✓ 149 migration tests on MySQL 8.0.46 | ✓ disposable MySQL | — |
| 2 | Known issue #32 (3 older revisions, same defect); full base round trip on MySQL un-skipped | ✓ | ✓ | ✓ | — |
| 3 | CI test leak (`alembic_version` left behind by the heartbeat fixture) | ✓ | ✓ | — | CI run needs a push (not authorized) |
| 4 | AUTH-008 route enforcement | ✓ (already live since DC1; docs were stale) | ✓ 74/74 workforce routes pinned to their permission | ✓ staff → admin reports = 403 over LAN | — |
| 5 | Gemini default model (`gemini-2.0-flash` shut down 2026-06-01) | ✓ `gemini-3.6-flash` | ✓ | — | live call needs a real key |
| 6 | LAN HTTPS with local CA, no internet | ✓ `tavora_lan.py` | ✓ 9 tests on the real LAN address | ✓ real Chrome form sign-in over LAN HTTPS; bundled runtime in production mode | real devices on a restaurant router |
| 7 | Live pages recover after Wi-Fi drop / server restart | ✓ shared `app.js` handler, 5 pages | ✓ templates | ✓ real headless Chrome: server stopped → banner → restarted → auto-reload | real kitchen screen |
| 8 | Internet / HQ / Gemini outage: core flow keeps working | ✓ (by design) | ✓ `test_offline_operation.py` (all non-local connections fail) | — | on-site drill |
| 9 | Windows service (WinSW, LocalService, auto-start, restart on crash, clean stop) | ✓ | — | ✗ not installed on any PC | clean test PC/VM |
| 10 | First-run setup (`flask first-run`) | ✓ | ✓ 6 tests | — | — |
| 11 | `TAVORA-Setup.exe` (private Python 3.11, offline deps, Inno Setup, upgrade/uninstall keep data) | ✓ built `dist\TAVORA-Setup.exe` | payload smoke test | ✓ payload runtime served the app in production mode against MySQL | **never run as an installer**: clean test PC/VM |
| 12 | MySQL provisioning (winget or existing; local-only; root password chosen) | ✓ | — | — | test PC; D-OPS-01 to bundle |
| 13 | Scheduled backups, off-machine copy, status, dashboard + HQ alerts | ✓ | ✓ 8 tests | ✓ real backup with DML-only account, off-site copy, corrupt copy refused, restore verified | on-site restore drill |
| 14 | HQ: versioned migrations, adopt v1 DB with data | ✓ | ✓ | ✓ `serve.py` migrated a fresh DB | — |
| 15 | HQ: backup status, DB health check, logs, startup guard | ✓ | ✓ 33 HQ tests | ✓ live branch → HQ heartbeat: Online, backup OK | — |
| 16 | HQ deployment (HTTPS, service, Git remote docs) | ✓ docs | — | — | server, domain, private repo |
| 17 | Security: dependency audit | ✓ dnspython pinned (2 CVEs) | ✓ shipped runtime: no known vulns | — | — |
| 18 | Security: LAN listener header injection, forged X-Forwarded-For | ✓ | ✓ | — | — |
| 19 | HQ in-process migration silenced HQ logging | ✓ fixed | ✓ regression test proven to fail without the fix | — | — |
| 19b | Database privilege separation, live drill (never run before; cleanup bug in the test fixed) | ✓ | ✓ `test_live_privilege_separation_drill` passed on MySQL 8.0.46 | ✓ disposable MySQL | — |
| 20 | Guides (install, LAN/outage, backup, update/uninstall, staff/POS/kitchen/payments, admin/AI, hardware, troubleshooting, pilot checklist, HQ) | ✓ `docs/guides/`, HQ README | — | — | — |
| 21 | Legal (IRD enlistment, receipt fields, retention, numbering) | recorded D-LEGAL-01..04 | — | — | **accountant / IRD** |
| 22 | Hardware (printers, touch, kitchen screen, Android/iOS) | print path + checklist | — | — | **physical devices** |

## The 20 class-C features (decisions, not code)

From `docs/RMS_FEATURE_INVENTORY.md`; recommendations are the ones already on
file in `docs/DECISIONS_PENDING.md`. Nothing is discarded.

| Classification | Decisions (features) |
|---|---|
| Needed before the pilot | none of the 20 blocks trading. **D-INV-02** should be answered before any SQLite→MySQL move (fresh MySQL installs are unaffected); **D-NFR-01** before any capacity claim. |
| Now implemented, needs confirming | **D-CFG-04 / UX-011** onboarding: built as `flask first-run` + installer (2026-12-19) |
| Intentionally deferred (recommendation on file) | D-FIN-02, D-FIN-03, D-FIN-05, D-POS-01, D-ORG-01, D-ORG-02, D-ORG-03, D-CFG-02, D-AI-03, D-UX-01, D-INV-01 |
| Waiting on an owner choice (cheap either way) | D-CUST-01, D-CUST-02 (Nepali UI), D-KIT-01, D-CFG-01, D-CFG-03 |
| No longer necessary | none identified |

## Not done in this mission, and why

- **Installer and service never executed on a Windows PC**: installing a
  service on the development PC was outside the authorization; needs a
  spare PC or VM (`docs/guides/PILOT_CHECKLIST.md` §1).
- **No live Gemini call**: no key available.
- **CI not re-run**: pushing was not authorized. Local evidence only.
- **Redis tests** skipped locally (no Redis); the installed product runs one
  process and does not use Redis.
- **UI/accessibility**: no redesign; the only UI change is the
  connection-lost banner (`role="alert"`).

## QR table ordering and guest bills (2026-12-19, `f1a4d58`; hardened 2026-12-23)

Guide: `docs/guides/QR_ORDERING.md`. Decisions: D-QR-01..04.

| Item | IMPL | AUTO | MANUAL | BLOCKED by |
|---|---|---|---|---|
| Table QR tokens (random, unique, auto on create, kept on rename, regenerate invalidates, switch off/on, out of service refuses) | ✓ | ✓ | — | — |
| QR PNG, single PDF, all-tables PDF, preview page, management + settings page | ✓ | ✓ | — | print legibility on real paper |
| Migration a9c4e2f7b1d3 (additive; SQLite rebuild keeps CHECKs and child rows; guarded downgrade) | ✓ | ✓ SQLite + MySQL 8.0.46 | — | — |
| Guest scan → session (hashed secret, 8 h, cookie HttpOnly/Lax) → menu "You're ordering from Table X" | ✓ | ✓ | ✓ headless Chrome at 390 px | real phone cameras |
| Server-side cart, review with tax estimate, order via shared `checkout()`, no duplicates on resubmit | ✓ | ✓ | ✓ headless Chrome | — |
| Staff queue "QR order", kitchen "QR" badge, normal status flow | ✓ | ✓ | — | — |
| Live bill: discounts, partial/full payment, refunds, status; auto-refresh + reconnect | ✓ | ✓ | ✓ headless Chrome | — |
| Finalized bill PDF from snapshots (old prices kept), per-session authorization | ✓ | ✓ | — | legal fields (D-LEGAL-02) |
| Isolation: other guest/session/table/staff pages unreachable; CSRF; rate limits | ✓ | ✓ | — | — |
| Shared session by member link (setting, off by default) | ✓ | ✓ | — | owner decision D-QR-03 |
| LAN over plain HTTP for guests, staff stays HTTPS | ✓ | ✓ real listener on this PC's LAN address | — | D-QR-01; real router |
| Works with no internet (HQ/Gemini down) | ✓ | ✓ | — | on-site drill |
| Online payment by guests | — | — | — | not built: no payment provider (D-QR-04) |
| Menu item images / item customisation | — | — | — | not in the data model; not built |
