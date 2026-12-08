# Proposed commit breakdown — awaiting approval

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**Prepared 2026-11-20. Nothing has been staged, committed or pushed.**
HEAD is `af7105d`; the working tree holds **189 changed paths**
(114 modified, 75 untracked) — see the DC15–DC17 notes below. *Regenerated after DC14 (the MySQL
verification): `.github/workflows/ci.yml` gained the sixth guard, the
owner-slot migration and `tests/test_mysql_concurrency.py` were fixed, and
`docs/RMS_FINAL_COMPLETION_REPORT.md` and `docs/HQ_HANDOFF.md` are new.*
*Re-checked after DC15 (the browser pass, 2026-11-21): **the path counts are
unchanged** -- DC15 created no new file. It edited `app/static/css/app.css`,
four templates (`reports/operations.html`, `admin/payments.html`,
`admin/account_detail.html`, `ai/assistant.html`) and
`tests/test_responsive_and_empty_states.py`, every one of which the lists
below already name, directly or through `app/templates/ai/`.*
*Re-checked again after DC16 (capacity on MySQL, 2026-11-21): **one new
path**, `tests/test_capacity_probe_safety.py`, added to commit 6 below;
`scripts/capacity_probe.py` is already named in commit 7. The working tree
is therefore **187 changed paths** (112 modified, 75 untracked).*
*And after DC17 (known issue #13, 2026-11-21): **two paths that the
campaign had never touched before**, `migrations/env.py` (commit 5) and
`tests/test_migrations.py` (commit 6), are now modified. The working tree
is **189 changed paths** (114 modified, 75 untracked).*
*And after **UI-1**, the product-wide interface redesign (2026-11-21):
**four new paths** -- `app/static/css/qj-ui.css` (commit 2),
`tests/test_design_system.py` (commit 6) and three documents (commit 9) --
plus five modified: `app/templates/base.html`,
`app/templates/partials/_dashboard.html`,
`app/templates/partials/_forms.html`,
`app/templates/staff/order_new.html` and `app/static/js/theme.js`, all in
commit 2, and `tests/test_m6_design.py` in commit 6. The working tree is
**199 changed paths** (119 modified, 80 untracked).*

## The honest constraint on splitting this

A reader would prefer one commit per milestone (DC1 … DC12). **That is not
achievable without rewriting the changes**, because most files carry edits from
several milestones at once — `app/routes/staff_orders.py`, for example, was
touched by the POS work, the authorization migration and the paging work. Git
can only split a file across commits through interactive staging, which is not
available here, and hand-splitting hunks in the most financially sensitive code
in the project is a worse risk than a larger commit.

So the breakdown below is **by subsystem**, which is honest about what the
changes are, and each commit is independently reviewable. They are ordered so
that each builds on the last.

**Recommended alternative:** one commit for the whole campaign with a detailed
message, since the tree has never been committed as intermediate states and the
suite is only green as a whole. The split below exists because it was asked for;
it is not safer, only more granular.

**Before any commit:** run the MySQL verification
(`docs/MYSQL_VERIFICATION.md`). Committing first is fine; pushing to a branch CI
will run is where the unverified migrations start to matter.

## 1. Authorization (O3.6, AUTH)

9 path(s): 5 modified, 4 new.

```
new app/routes/organization.py
new app/services/access.py
mod app/services/authz_shadow.py
mod app/services/organization.py
new app/templates/admin/organization.html
new app/templates/errors/workplace_access.html
mod app/utils/authorization.py
mod app/utils/permissions.py
mod app/utils/role_matrix.py
```

## 2. Application (POS, kitchen, customer, inventory, admin, UX)

70 path(s): 53 modified, 17 new.

```
new .agents/
mod app/__init__.py
mod app/cli.py
mod app/models/__init__.py
mod app/models/audit_log.py
mod app/models/enums.py
mod app/models/order.py
new app/models/reservation_settings.py
mod app/models/restaurant_profile.py
mod app/routes/__init__.py
mod app/routes/account.py
mod app/routes/admin_accounts.py
mod app/routes/admin_menu.py
mod app/routes/admin_settings.py
mod app/routes/admin_staff.py
mod app/routes/admin_views.py
mod app/routes/auth.py
new app/routes/branding.py
mod app/routes/forms.py
mod app/routes/inventory.py
mod app/routes/kitchen.py
mod app/routes/menu.py
mod app/routes/orders.py
new app/routes/readiness.py
mod app/routes/reservations.py
mod app/routes/staff_menu.py
mod app/routes/staff_orders.py
mod app/routes/tables.py
mod app/services/accounts.py
new app/services/audit_retention.py
new app/services/branding.py
mod app/services/inventory.py
mod app/services/menu.py
mod app/services/orders.py
new app/services/ownership.py
mod app/services/reservations.py
new app/services/receipt.py
mod app/services/restaurant.py
mod app/services/tables.py
new app/services/workforce.py
mod app/static/css/app.css
new app/static/css/qj-ui.css
new app/static/js/kitchen.js
new app/static/js/receipt.js
new app/templates/account/profile.html
new app/templates/admin/account_detail.html
mod app/templates/admin/accounts.html
mod app/templates/admin/audit.html
mod app/templates/admin/menu_list.html
new app/templates/admin/reservation_settings.html
mod app/templates/admin/restaurant.html
mod app/templates/admin/settings.html
mod app/templates/base.html
mod app/templates/dashboard/admin.html
mod app/templates/dashboard/staff.html
mod app/templates/inventory/detail.html
mod app/templates/inventory/list.html
mod app/templates/inventory/recipe.html
mod app/templates/kitchen/board.html
mod app/templates/menu/index.html
mod app/templates/orders/detail.html
mod app/templates/orders/history.html
new app/templates/partials/_pager.html
mod app/templates/staff/order_detail.html
mod app/templates/staff/order_list.html
new app/templates/staff/receipt.html
mod app/templates/tables/board.html
mod app/utils/cart.py
mod app/utils/errors.py
new app/utils/paging.py
mod config.py
```

## 3. Financial (FIN, reports)

11 path(s): 8 modified, 3 new.

```
mod app/models/payment_ledger.py
mod app/routes/reports.py
mod app/services/payment_ledger.py
mod app/services/pricing.py
mod app/services/sales.py
mod app/templates/admin/payments.html
new app/templates/orders/payments.html
mod app/templates/partials/_payment_badge.html
new app/templates/reports/inventory.html
new app/templates/reports/operations.html
mod app/templates/reports/sales.html
```

## 4. AI assistant (DC8)

5 path(s): 0 modified, 5 new.

```
new app/models/ai_usage.py
new app/routes/ai.py
new app/services/ai_assistant.py
new app/services/ai_provider.py
new app/templates/ai/
```

## 5. Database migrations

8 path(s): 2 modified, 6 new. *(DC17 modified `migrations/env.py`.)*

```
mod migrations/env.py
mod migrations/versions/6c2d9e4f7a13_add_owner_slot_and_manager_roles.py
new migrations/versions/7d3e1f5a9c20_add_completion_campaign_audit_events.py
new migrations/versions/8e4f2a6b1d37_add_order_and_item_notes.py
new migrations/versions/9b7c3e5d8f21_add_ai_usage_events.py
new migrations/versions/a4c8e2f6b905_add_reservation_settings.py
new migrations/versions/b7d1f4a9c382_add_restaurant_logo.py
new migrations/versions/c3a9e5d17f64_add_receipt_paper_width.py
```

## 6. Tests

54 path(s): 30 modified, 24 new. *(DC16 added `test_capacity_probe_safety.py`; DC17 modified `test_migrations.py`.)*

```
mod tests/conftest.py
new tests/test_admin_operations.py
new tests/test_ai_assistant.py
new tests/test_audit_retention.py
mod tests/test_auth_context.py
mod tests/test_authz_baseline_routes.py
mod tests/test_authz_baseline_services.py
mod tests/test_authz_shadow.py
new tests/test_branding.py
new tests/test_campaign_events_migration.py
new tests/test_cross_role_consistency.py
new tests/test_customer_experience.py
new tests/test_customer_payment_history.py
mod tests/test_final_audit.py
mod tests/test_foundation.py
mod tests/test_installation_migration.py
mod tests/test_inventory.py
new tests/test_inventory_reporting.py
new tests/test_kitchen_display.py
new tests/test_ledger_corrections.py
mod tests/test_m2_security.py
mod tests/test_m3_staff_orders.py
mod tests/test_m4_account_security.py
mod tests/test_m5_catalog.py
mod tests/test_m5_migration.py
mod tests/test_membership_roles.py
mod tests/test_membership_roles_migration.py
new tests/test_order_balances.py
mod tests/test_orders.py
mod tests/test_organization.py
new tests/test_organization_overview.py
mod tests/test_owner_slot_migration.py
new tests/test_ownership.py
mod tests/test_payment_ledger_audit.py
mod tests/test_payment_ledger_backup_restore_drill.py
mod tests/test_payment_ledger_service.py
mod tests/test_payments.py
new tests/test_permission_resolution.py
mod tests/test_permissions.py
new tests/test_pos_workflow.py
mod tests/test_pricing.py
new tests/test_readiness.py
mod tests/test_mysql_concurrency.py
new tests/test_receipt_paper_width.py
new tests/test_receipt_paper_width_migration.py
new tests/test_reservation_settings.py
new tests/test_capacity_probe_safety.py
new tests/test_design_system.py
mod tests/test_migrations.py
new tests/test_responsive_and_empty_states.py
mod tests/test_role_matrix.py
mod tests/test_sales.py
new tests/test_service_authorization.py
mod tests/test_staff_orders.py
new tests/test_workforce_roles.py
```

## 7. Operational scripts and CI

4 path(s): 1 modified, 3 new.

```
mod .github/workflows/ci.yml
new scripts/capacity_probe.py
new scripts/http_smoke.py
new scripts/verify_mysql.py
```

The workflow change is the **sixth** MySQL guard, for the DC-campaign
migrations. They had none, which is why the two migration defects the first
real MySQL run found (known issues #44, #45) survived undetected.

## 9. Documentation

28 path(s): 15 modified, 13 new.

```
mod CHANGELOG.md
mod HANDOFF.md
mod README.md
mod docs/AI.md
mod docs/ARCHITECTURE.md
mod docs/DATABASE.md
mod docs/DATABASE_SETUP_GUIDE.md
new docs/DECISIONS_PENDING.md
new docs/DEPLOYMENT_AND_PILOT.md
new docs/DEVELOPMENT_MEGA_PROMPT.md
mod docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md
mod docs/MYSQL_SETUP_HANDOFF.md
new docs/MYSQL_VERIFICATION.md
mod docs/PHASE3_PRODUCT_IMPROVEMENTS.md
mod docs/PRODUCTION_READINESS.md
new docs/PROJECT_COMPLETION_EXECUTION.md
mod docs/PROJECT_PROGRESS.md
new docs/PROPOSED_COMMITS.md
new docs/RELEASE_READINESS.md
new docs/HQ_HANDOFF.md
new docs/RMS_DEVELOPMENT_COMPLETION_REPORT.md
new docs/RMS_FINAL_COMPLETION_REPORT.md
new docs/RMS_FEATURE_INVENTORY.md
mod docs/SECURITY.md
mod docs/STATUS.md
mod docs/TECHNICAL_HANDOFF.md
new docs/TECHNICAL_RISKS.md
new docs/VERIFICATION_CHECKLIST.md
new docs/UI_REDESIGN_TEMPLATE_INVENTORY.md
new docs/UI_REDESIGN_PROGRESS.md
new docs/UI_REDESIGN_FINAL_REPORT.md
```

## Excluded from every commit

Anything already ignored stays ignored. **No `git add .` and no `git add -A`** —
each commit should name its paths explicitly from the lists above, so nothing
user-created is swept in.

