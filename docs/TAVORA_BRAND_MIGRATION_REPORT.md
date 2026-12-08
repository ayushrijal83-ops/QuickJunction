# TAVORA Brand Migration Report

> Quick Junction was the former product name. The product was subsequently rebranded as TAVORA.

Scope: **naming only.** No schema, behaviour, financial logic, design or infrastructure change.

## 1. Names

| | |
|---|---|
| Old | Quick Junction |
| New | TAVORA (platform: TAVORA RMS) |
| Unchanged | Yusha Foundation (corporate) |

## 2. Inspected

Whole repository (excluding `.git`, virtualenvs, caches): source, templates, CSS/JS, tests, migrations, scripts, CI, env examples, docs, model folders, logs. Starting state: branch `main`, HEAD `af7105d`, 224 changed paths, nothing staged.

## 3. Completed brand changes

- **App shell / wordmark** (`app/templates/base.html`): logo mark `Q` -> `T`, stacked wordmark `QUICK / JUNCTION` -> `TAVORA / RMS` (same two-line layout, no CSS change), `aria-label`, default `<title>`, footer "Powered by TAVORA".
- **Page titles** in ~35 templates: "... — Quick Junction Admin/Staff" -> "... — TAVORA Admin/Staff".
- **Copy:** registration welcome flash, organization/restaurant/assistant help text, "Calculated by TAVORA".
- **Default restaurant name** constant `DEFAULT_RESTAURANT_NAME` -> `TAVORA` (`app/models/restaurant_profile.py`).
- **Outgoing AI User-Agent** `QuickJunction/1.0` -> `TAVORA/1.0`.
- **Code comments / docstrings / headers** in `app/`, `config.py`, `scripts/`, `training/`, CSS, JS, requirements files, setup scripts, `.env.example`, CI comment.
- **Current docs** (README, `data/README.md`, `.agents/product-marketing.md`, and `docs/`: AI, ARCHITECTURE, BACKUP_AND_RECOVERY_RUNBOOK, DATABASE_SETUP_GUIDE, DEPLOYMENT_AND_PILOT, PRIVILEGE_DRILL_PROCEDURE, RELEASE_PROCESS, SECURITY, STATUS, VERIFICATION_CHECKLIST).
- **Tests:** brand assertions and fixture organisation/branch names updated (`test_ui`, `test_demo_polish`, `test_m5_catalog`, `test_branding`, `conftest`, `authz_baseline_world`, `test_organization`, `test_membership_roles`, `test_payment_ledger_backup_restore_drill`).
- **New:** this report and a CHANGELOG entry.

## 4. Historical documents (not rewritten)

A "former product name" note was inserted under the title; body text is unchanged: `CHANGELOG.md`, `HANDOFF.md`, and in `docs/`: DEVELOPMENT_MEGA_PROMPT, HQ_HANDOFF, MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER, MYSQL_SETUP_HANDOFF, MYSQL_VERIFICATION, PRODUCTION_READINESS, PROJECT_COMPLETION_EXECUTION, PROJECT_PROGRESS, PROPOSED_COMMITS, RELEASE_READINESS, RMS_* (4 files), TECHNICAL_HANDOFF, TECHNICAL_RISKS, UI_REDESIGN_* (3 files). No status or pending decision was changed.

## 5. Intentionally preserved (technical identifiers)

| Identifier | Reason |
|---|---|
| `quick_junction`, `quick_junction_test`, `quickjunction_test` DB names; `qj_user`, `qj_migrator`, `qj_test`, `qj_limiter` accounts; `QJ_*` env vars | Existing installations, grants, backups, `.env` files. |
| `qj-*` CSS classes, `--qj-*` variables, `qj-ui.css`, `.qj-site` | Internal design-system identifiers (thousands of uses, not user-visible). Renaming would risk the finished UI redesign. |
| `qj-theme` localStorage key | Renaming would reset every user's saved theme. |
| `quickjunction.security` logger, `quickjunction.auth_contexts` environ key | Log routing/internal key compatibility. |
| `models/qwen3-0.6b-quickjunction-lora*` folders and references | Filesystem paths and adapter metadata; asserted by tests. |
| Alembic migrations (incl. `'Quick Junction'` seed/fallback in `b1c4e7f9a2d5`, `4c7e2a9f1b38`) | History must not be rewritten. Their tests still expect that value. |
| `RESET QUICK JUNCTION` / `RESTORE quick_junction` confirmation phrases | Operator procedure strings; changing them alters documented behaviour. |
| `setup_quick_junction.bat` filename, `../quickjunction_backups` default dir, `quick-junction` clone dir in README | Existing paths/scripts. |
| Project directory, Git remote, repo URL | Out of scope. |

## 6. Remaining old-brand references

- `app/templates/base.html`: footer check `restaurant.name not in ("TAVORA", "Quick Junction")`. Existing installations have a profile row named "Quick Junction" (seeded by migration). This keeps them from showing "© Quick Junction · Powered by TAVORA". Intentional.
- Identifiers in section 5.
- Historical docs in section 4.
- Local-only files not part of the project (`.claude/settings.local.json`, logs, `PASSWORDS.txt`, `.env*`) were not touched.

## 7. Needs separate owner approval

1. Data migration to rename the existing `restaurant_profile` / organization / branch rows still named "Quick Junction" on installed databases.
2. Renaming DB/accounts/env vars/CSS prefix/model folders/logger names (infrastructure migration).
3. Renaming the project directory, setup script, and repository.
4. Whether the confirmation phrases should become `RESET TAVORA`.

## 8. Verification

See the results recorded below (filled in after the run).

- Full SQLite suite (`pytest tests -x`, `.venv_new`): completed with exit code 0, no failures (run stopped on first failure by design; none occurred). The summary line is not printed because `pytest.ini` uses `-q` and the run was invoked with `-q`.
- All 71 Jinja templates compile.
- App startup on a temporary SQLite DB: `/`, `/login`, `/register`, `/menu` return 200, contain "TAVORA", contain no "Quick Junction".
- Not run: real-MySQL/Redis CI jobs, 58mm/80mm receipt visual check, browser checks of the three shells and dark/light themes (covered only by the existing automated tests).

## 9. Git state

Branch `main`, HEAD `af7105d`. Nothing staged, committed, pushed or deployed. All edits are uncommitted working-tree changes on top of the pre-existing uncommitted work.
