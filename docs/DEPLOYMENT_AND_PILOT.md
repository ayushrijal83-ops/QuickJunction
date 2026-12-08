# Deployment preparation and pilot package

**Written 2026-11-20, at the close of the DC1–DC11 completion campaign.**

This document is the hand-over for the three phases the campaign does not
and cannot complete: deployment, security hardening and the real-world
pilot. It exists because those phases need **credentials, hardware and a
real restaurant**, none of which a development campaign has, and leaving
them as a list of bullet points in a register would hand the next person a
research task rather than a plan.

**Nothing in this document has been executed.** No server has been
provisioned, no TLS certificate obtained, no Redis deployed, no restaurant
installed. Every command below is written to be run by an operator and has
**not** been run here. Where something is untested, it says so.

---

## 1. What is ready, and what that means

| Area | State | Evidence |
| --- | --- | --- |
| Application | Feature-complete for the approved scope | `docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md` |
| Test suite | 4,987 passing, 94 skipped, 1 xfailed, 0 failing — local SQLite | the full run at the campaign close |
| Migrations | 26 linear revisions, head `c3a9e5d17f64`, schema matches the models | `tests/test_migrations.py` |
| MySQL | Verified in CI on `mysql:8.0` up to the campaign's start | `docs/STATUS.md` MySQL rows |
| Capacity | Measured at 1,000 customers / 10,000 orders on **SQLite and MySQL 8.0.46** (DC16, 2026-11-21); the two engines agree to within ~1 %. Single-threaded, no HTTP, no concurrency, development machine — **no target exists to compare it against** (D-NFR-01) | `scripts/capacity_probe.py`, NFR-001, `docs/TECHNICAL_RISKS.md` §2 |
| Backups | Scripts exist and a live drill ran in CI | `scripts/backup_database.py`, P4 |
| Readiness probe | `/readyz`, token-gated, checks database, migrations, Redis | `tests/test_readiness.py` |
| Version | In code and on the admin organization page | `app/__init__.py`, R1 |

**The campaign's own test figures are from SQLite.** The MySQL runs in
`docs/STATUS.md` predate DC1–DC11, so **the DC-era work has not been
verified on MySQL**. That is the first thing the deployment phase should
do, and §3.1 says how.

---

## 2. Known-unverified, before anybody trusts this in a restaurant

These are not bugs. They are things this project has **never observed
working**, and each would be a bad surprise to discover with a customer
waiting.

1. ~~**MySQL for the DC1–DC11 work.**~~ **Observed working 2026-11-21** —
   MySQL 8.0.46, head `c3a9e5d17f64`, full suite 5,176 passed, 0 failed, all
   six CI guards exact. It was worth doing: the run found two migrations that
   **could not have been deployed on MySQL at all** (known issues #44, #45),
   plus seven further defects. Detail in
   `docs/PROJECT_COMPLETION_EXECUTION.md` (DC14).

   Two things are still unobserved here: the run was **local**, so CI has
   never executed this work (nothing is committed), and it did not use the
   `qj_app`/`qj_migrator` privilege split. The migration list below is kept
   as the record of what had never run. *(Figure corrected 2026-11-20: an
   earlier draft of this document said "eleven migrations", which was
   wrong. The exact set is below.)*

   The last MySQL verification was at head **`9a3e6c1d7b54`** (CI, after
   O3.5: 3,314 passed). The head is now **`c3a9e5d17f64`**, so what has
   **never run on MySQL** is:

   | Migration | What it does | State |
   | --- | --- | --- |
   | `6c2d9e4f7a13` | Owner slot and Owner/Manager roles | in unpushed commit `0491892` |
   | `7d3e1f5a9c20` | campaign audit event types | untracked |
   | `8e4f2a6b1d37` | order and item notes, edit stamp | untracked |
   | `9b7c3e5d8f21` | AI usage events | untracked |
   | `a4c8e2f6b905` | reservation settings | untracked |
   | `b7d1f4a9c382` | restaurant logo filename | untracked |
   | `c3a9e5d17f64` | receipt paper width (D-POS-02) | untracked |

   — **seven new migrations**, plus one **modified** one: `e39e6dffcb5d` (the
   payment ledger) was changed by unpushed commit `ba946cd` to preserve
   SQLite foreign keys during downgrade, and that change has never run on
   MySQL either.

   The larger gap is the tests: **5,146 now against the 3,314 that last ran
   on MySQL, so roughly 1,800 have never run there.** SQLite is forgiving
   about things MySQL is not — constrained-string CHECKs, case- and
   accent-insensitive collations, `SELECT … FOR UPDATE`, decimal arithmetic
   — and this project's suite has a MySQL mode precisely because they
   differ. Two of the three causes of the one historical CI failure on
   MySQL (O3.3) were collation and CHECK-text differences.
2. **The Gemini integration against the real service.** No API key has ever
   been available, so the cloud AI path has only ever spoken to a stub.
   Treat it as unexercised, not as working.
3. **Live privilege separation.** `tests/test_privilege_separation.py`'s
   live drill has never run against a real server (it needs
   `QJ_MYSQL_ADMIN_PASSWORD`). The separation is proven by mocked tests
   only.
4. **Redis.** The shared rate limiter has CI evidence against `redis:7.4`,
   but **no installation has ever had a Redis deployed**. Without one the
   limiter degrades to per-worker, which the readiness probe now reports.
5. **A narrow screen.** DC15 (2026-11-21) rendered every page in Chrome at
   a desktop viewport of 1265 px (the admin console in both themes), with a clean console —
   and found one real layout defect doing it (#53). **No layout has been
   verified at a phone or tablet size, and no kitchen display has been seen
   on a wall.** UX-012, CUST-019 and KITCHEN-007 record this, and
   `docs/TECHNICAL_RISKS.md` section 6 carries the procedure.
6. **Restore onto a fresh machine.** Backup and restore have been drilled
   in CI, never as part of "this restaurant's server died".

---

## 3. Deployment preparation

### 3.1 First: verify on MySQL

Before anything else, run the suite against MySQL 8.0 and migrate a copy of
a realistic database.

```bash
# A disposable MySQL 8.0, not a server anybody depends on.
docker run --rm -d --name qj-mysql -e MYSQL_ROOT_PASSWORD=... -p 3306:3306 mysql:8.0

# Create the database and the two accounts (runtime + migrator).
python scripts/db_setup.py setup

# The full suite against MySQL.
set TEST_DATABASE_URL=mysql+pymysql://...   # or export, on a POSIX shell
python -m pytest

# And the migration chain, forwards and back, on a populated copy.
flask db upgrade
flask db downgrade <previous>
flask db upgrade
```

Expect `tests/test_migrations.py` and every `*_migration.py` module to be
the ones that matter. **Known:** a full downgrade to base fails on MySQL
for pre-M10 revisions (issue #32) — that is recorded, not new.

### 3.2 Service configuration

The project has no WSGI service configuration, by decision: it depends on
the host. What a configuration must do:

* run `wsgi:app` (or `app:create_app()`) under a production server —
  Waitress on Windows, Gunicorn on Linux;
* set `SECRET_KEY`, `DATABASE_URL` and `MIGRATION_DATABASE_URL` from the
  environment, never from a file in the repository;
* set `TRUSTED_PROXY_COUNT` when behind a reverse proxy, or the rate
  limiter and audit log record the proxy's address instead of the client's;
* set `READINESS_TOKEN` so `/readyz` is usable, and **not** expose `/readyz`
  publicly;
* expose `/health` to the load balancer and nothing else;
* **not** set `LLM_WARMUP` without checking the memory budget: each worker
  warms its own ~1.2 GB copy of the model;
* leave `AI_ENABLED` unset unless cloud AI is wanted, and then supply
  `GEMINI_API_KEY` and a non-zero `AI_MONTHLY_REQUEST_ALLOWANCE` — zero
  means nothing may be spent.

Worker count is a memory decision, not a CPU one, if the local model is
enabled. With `LLM_ENABLED` unset, ordinary sizing applies.

### 3.3 Reverse proxy and TLS

* Terminate TLS at the proxy; the application does not serve HTTPS itself.
* Forward `X-Forwarded-For` and `X-Forwarded-Proto`, and set
  `TRUSTED_PROXY_COUNT` to the number of proxies in front, so `ProxyFix`
  trusts exactly that many hops and no more.
* `MAX_CONTENT_LENGTH` is 2 MiB in the application; the proxy's own body
  limit should be no smaller, or a logo upload fails before the
  application's own message can explain why.
* Serve `/static` from the proxy if convenient; nothing depends on Flask
  serving it.

### 3.4 Probes

| Probe | Path | Expect | Notes |
| --- | --- | --- | --- |
| Liveness | `GET /health` | `200 {"status":"ok"}` | Public. Reveals nothing. |
| Readiness | `GET /readyz` | `200` ready, `503` not | **Requires `X-Readiness-Token`.** 404 without it, including with a wrong token. |

A readiness `503` means this instance cannot do its job: the database is
unreachable, the schema is not at the head the code expects, or a
configured Redis cannot be reached. The payload names which.

### 3.5 Still outstanding (not produced here)

* Monitoring and alerting (D9): uptime, error tracking, disk/CPU/memory,
  backup-job success, certificate expiry. Each alert should be fired once
  deliberately to prove it arrives.
* Unattended backup scheduling, off-machine copies and key escrow (P1–P6).
  The scripts exist; nothing runs them.
* A disaster-recovery runbook, written against a real restore on real
  hardware rather than in CI.
* Upgrade and rollback procedures, and a release artifact with hash-locked
  requirements (R-items).

---

## 4. Security hardening

Three items are closed by this campaign; the rest need credentials or
outside help.

**Closed:** the audit-log retention job (`flask audit retention`, STATUS
issue #8 / S9) — a dry run by default, a 90-day floor however it is asked
for, security events kept longer than operational ones, batched deletion,
and the deletion itself audited so the gap in the log explains itself.

**Outstanding:**

* **Penetration testing.** Not something this project can do to itself.
* **A security review of the Gemini integration.** Cannot be completed
  until a key exists: what needs checking against reality is the live
  request and response shape, the provider's own error bodies, and that no
  real failure path echoes the key. `docs/SECURITY.md` documents the design
  to review against.
* **The live privilege-separation drill** (S10), which needs
  `QJ_MYSQL_ADMIN_PASSWORD` and a real server. Also: an installation
  created before M7.3 keeps its DDL grants until an operator runs the
  opt-in `scripts/db_setup.py narrow-runtime`, which is never automatic.
* **AI-stack advisories** — 13, report-only, in `torch`, `transformers` and
  `accelerate`. Unchanged since M0 and only present when the optional local
  model is installed. The runtime audit is clean.
* **CI maintenance** — Node.js 20 and `ubuntu-latest` deprecation notices.

---

## 5. Pilot package

### 5.1 Before going to the restaurant

- [ ] MySQL verification complete (§3.1), including a downgrade/re-upgrade.
- [ ] A backup taken and **restored onto a different machine**, with the
      row counts checked. Not the CI drill: this one.
- [ ] `READINESS_TOKEN` set and `/readyz` returning `200`.
- [ ] `SECRET_KEY` generated for this installation and stored where the
      operator can find it again.
- [ ] `TRUSTED_PROXY_COUNT` set to match the actual proxy chain.
- [ ] Decide whether cloud AI is wanted. If so: key, allowance, and
      somebody who understands that usage costs money. If not, leave
      `AI_ENABLED` unset and the feature is absent.
- [ ] Decide whether the local recommendation model is wanted
      (`LLM_ENABLED`), and check the memory budget against the worker count.

### 5.2 On the day

- [ ] `python scripts/db_setup.py setup` — database and the two accounts.
- [ ] `flask db upgrade` — expect head `c3a9e5d17f64`.
- [ ] `flask create-admin` — the first administrator. Record who.
- [ ] `flask installation show` — confirm the organization, branch and
      installation identity exist, then confirm the same on
      `/admin/organization`.
- [ ] Designate the Owner (`flask owner designate`). **CLI-only by
      decision** (D-AUTH-06); there is no web path, and at most one Owner
      can exist.
- [ ] Restaurant profile: name, address, phone, email, default language.
- [ ] Logo, if they have one — PNG, JPEG or WebP, under 512 KB. **Not SVG**,
      and the upload page explains why.
- [ ] Tax rate and staff discount cap (`/admin/settings`).
- [ ] Booking times, if they take reservations (`/admin/settings/reservations`).
- [ ] The real menu: categories, items, prices, availability. Nepali
      translations if wanted.
- [ ] Tables, with real names and capacities.
- [ ] Ingredients and recipes, if they want stock tracking. **Stock is
      deducted at completion**, so a recipe with no ingredients tracks
      nothing — which is a valid choice.
- [ ] Staff accounts, by invitation. Each needs approving before they can
      sign in.

### 5.3 Smoke test, as the restaurant

Do this with the real menu, before service.

- [ ] A customer registers, browses, adds to the cart, and places an order.
- [ ] Staff see it on the queue and on the kitchen board.
- [ ] Add a note and an extra item to the open order; confirm the kitchen
      sees both and the "items changed" flag.
- [ ] Walk it to completed; confirm stock moved once.
- [ ] Take payment; confirm the order reads settled on the staff page, the
      receipt, the customer's page, the payments list and the sales report.
- [ ] **Print the receipt on the actual printer** they will use. This has
      never been tested on hardware.
- [ ] Take a partial payment on a second order; confirm it shows as owing
      in the unpaid filter and on the report.
- [ ] Refund it; confirm every view moves together.
- [ ] Book a reservation; confirm it appears for staff.
- [ ] Sign in as each role and confirm nobody sees more than they should —
      particularly that a Manager cannot reach the AI assistant, the
      organization page or the booking-times settings.
- [ ] **Open the kitchen board on the wall display they will actually use**
      and read it from where the cooks will stand. This has never been
      verified at a real display size.
- [ ] Open the staff queue on the phone or tablet staff will carry.
- [ ] Take a backup, and restore it somewhere else.

### 5.4 Training, and the things worth saying out loud

* **Ownership is CLI-only.** If the Owner leaves, somebody with server
  access runs `flask owner transfer` or `flask owner recover`. There is no
  button, deliberately.
* **An audit log exists and is append-only.** Retention is manual
  (`flask audit retention`) and deletes nothing without `--apply`.
* **The payment ledger is append-only too.** Mistakes are corrected by
  adding a correction with a reason, never by editing history — which is
  why every correction asks for one.
* **Editing is refused once money or a discount exists on an order.** Staff
  should expect that and refund first.
* **Cancelling needs a reason.** It is recorded against the person who did
  it.
* **No email or SMS.** Password resets go through an administrator and a
  one-time code. Nobody will receive a notification about anything.
* **Backups are only as good as the last one somebody took.** Nothing is
  scheduled.

### 5.5 What to watch in the first week

* The sales statement over a long range. DC12 replaced the three
  correlated subqueries behind it with one grouped aggregate (`totals_for`
  247 ms → 91 ms at 10,000 orders); the full twelve-month report is ~232 ms
  warm, most of what is left being the day/source/hour breakdown aggregated
  in Python. The monthly statement is the common case and is fast. These
  are **SQLite** figures — worth re-timing once the installation is on
  MySQL.
* Audit-log growth, and whether the retention defaults suit them.
* If cloud AI is on: the allowance figure on the assistant page. It is a
  hard limit and pauses at 100%.
* Whether the kitchen's 30-second refresh is fast enough in practice. It is
  one line to change (D-UX-02 permits a different mechanism).

---

## 6. Decisions still blocking approved scope

These are **product decisions, not engineering work**, and each is holding
up machinery that is otherwise finished. They are listed in full in
`docs/PROJECT_COMPLETION_EXECUTION.md`; in brief:

| Decision | Blocks |
| --- | --- |
| D-ORG-01 | whether operational rows carry a branch id (ORG-005) |
| D-ORG-02 | shared customer identity across branches (ORG-006) |
| D-ORG-03 | shared menu templates and override rules (ORG-007) |
| D-AI-03 | AI cost in money (AI-008) |
| D-POS-02 / D-POS-03 | receipt contents and open-order rules — **already built under stated assumptions; these need confirming, not deciding** |
| D-KIT-02 | an audible or hardware kitchen alert |
| D-INV-01 | stock valuation, and therefore ingredient costs |
| D-CUST-02 | a Nepali interface and per-account language (UX-009) |
| D-CFG-01…04 | configurable currency, menu display, operational settings, guided onboarding (UX-003/005/010/011) |
| D-NFR-01 | the capacity targets NFR-001 would be measured against |
