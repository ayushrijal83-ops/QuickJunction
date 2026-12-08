# Quick Junction RMS — complete feature inventory

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**Generated 2026-11-20 from `docs/MASTER_REQUIREMENTS_AND_DELIVERY_REGISTER.md`,
which remains the authoritative register.** Regenerating it is how this file
stays true; nothing here is typed by hand, so it cannot quietly drift from the
register the way a hand-maintained summary does.

This is the per-feature evidence view the completion campaign asked for:
every feature, its domain, its requirement id, where it stands, what remains,
what it depends on and the tests that hold it up.
`docs/VERIFICATION_CHECKLIST.md` is the same population grouped by *what would
clear it*; this one is grouped by *domain, with evidence*.

## Totals

| Class | Meaning | Count |
| --- | --- | --- |
| A | Implemented and locally verified (SQLite) | 76 |
| B | Implemented, awaiting product-owner review / CI | 24 |
| C | Blocked by an unresolved product decision | 20 |
| D | Implemented; needs credentials to verify | 1 |
| E | Implemented; needs real-world/device evidence | 4 |
| **Total** | | **125** |

Plus **5** requirement ids that are cross-references to another
entry rather than separate work (listed at the end), for **130** ids in all.

**Implemented in the working tree: 105 of 125.**
The remaining **20** are deliberately not built because a product
decision is open — they are questions, not unfinished code. No feature is
partially built and reported as complete.

## By domain

| Domain | A | B | C | D | E | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AUTH — Workforce authorization | 6 | 13 | 0 | 0 | 0 | 19 |
| CUST — Customer | 10 | 5 | 4 | 0 | 1 | 20 |
| POS — Point of sale | 12 | 0 | 1 | 0 | 1 | 14 |
| KITCHEN — Kitchen | 5 | 0 | 1 | 0 | 1 | 7 |
| ADMIN — Administration | 15 | 1 | 1 | 0 | 0 | 17 |
| FIN — Financial | 3 | 4 | 2 | 0 | 0 | 9 |
| INV — Inventory | 6 | 0 | 1 | 0 | 0 | 7 |
| AI — AI | 7 | 0 | 1 | 1 | 0 | 9 |
| ORG — Organization | 3 | 0 | 3 | 0 | 0 | 6 |
| UX — Configuration and UX | 4 | 0 | 5 | 0 | 1 | 10 |
| INT — Integration | 5 | 1 | 0 | 0 | 0 | 6 |
| NFR — Non-functional | 0 | 0 | 1 | 0 | 0 | 1 |

---

## AUTH — Workforce authorization

### AUTH-001 — Global-role authentication, sessions and portals

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Depends on:** —
- **Tests:** `tests/test_auth.py`, `tests/test_authz_baseline_routes.py`, `tests/test_session_revocation.py`, `tests/test_staff_approval.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AUTH-002 — Permission catalog and evaluation helpers (O3.2)

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` (the foundation; **used by every workforce route since DC1** — AUTH-008)
- **Tests:** `tests/test_permissions.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AUTH-003 — Membership role storage and backfill (O3.3)

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` (storage only — grants nothing)
- **Tests:** `tests/test_membership_roles.py`, `tests/test_membership_roles_migration.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AUTH-004 — Membership-aware authorization context resolver (O3.4)

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` (**called by every workforce request since DC1** — AUTH-008/009)
- **Tests:** `tests/test_auth_context.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AUTH-005 — Workforce permission policy (O3.5)

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` (the authoritative policy; **enforced since DC1** through the runtime grant maps — AUTH-007/008)
- **Tests:** `tests/test_role_matrix.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AUTH-006 — Global-role representation of Owner and Branch Manager

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT COMMITTED` — resolver recognition complete; awaiting product-owner review. SQLite only; **MySQL not verified.**
- **Depends on:** D-AUTH-01
- **Tests:** `tests/test_auth_context.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-007 — How membership-role grants combine with compatibility grants

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT COMMITTED` — membership-based resolution complete; awaiting product-owner review. SQLite only; **MySQL not verified.**
- **Depends on:** D-AUTH-02
- **Tests:** `tests/test_authz_shadow.py`, `tests/test_membership_roles.py`, `tests/test_permission_resolution.py`, `tests/test_permissions.py`, `tests/test_role_matrix.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-008 — Runtime permission enforcement on routes

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Depends on:** AUTH-006, AUTH-007, AUTH-010, AUTH-011 — all met. - **Milestone:** DC1. - **Open / constraints:** the shadow disagreement log's review is the product owner's step (D-AUTH-05) and is not a code dependency any more
- **Tests:** `tests/test_authz_baseline_routes.py`, `tests/test_permission_resolution.py`, `tests/test_permissions.py`, `tests/test_service_authorization.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-009 — Service-level authorization for the O3.1 gap findings

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Depends on:** AUTH-007, D-AUTH-11 — met
- **Tests:** `tests/test_authz_baseline_services.py`, `tests/test_service_authorization.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-010 — HTTP handling of `WorkforceContextError`

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Depends on:** D-AUTH-04
- **Tests:** `tests/test_authz_baseline_services.py`, `tests/test_service_authorization.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-011 — Shadow evaluation before enforcement

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` for the shadow stage itself (implemented in commit `e472ef0`, CI-verified at that commit); **superseded by AUTH-008**, which made the policy answer authoritative. The MRDR previously recorded this entry as `APPROVED, NOT STARTED` while the code was already live — a documentation lag, corrected here.
- **Depends on:** D-AUTH-05
- **Tests:** `tests/test_authz_shadow.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AUTH-012 — Target-aware enforcement of R1–R3

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Depends on:** AUTH-006, AUTH-008, D-AUTH-03, D-AUTH-09
- **Tests:** `tests/test_authz_baseline_services.py`, `tests/test_service_authorization.py`, `tests/test_workforce_roles.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-013 — Enforcement of R5 (Branch Manager discount cap = staff cap)

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Depends on:** AUTH-006, AUTH-008
- **Tests:** `tests/test_authz_baseline_services.py`, `tests/test_service_authorization.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-014 — Owner designation and transfer (R4, CLI-only)

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Depends on:** AUTH-006, D-AUTH-06
- **Tests:** `tests/test_ownership.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-015 — Owner recovery

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Depends on:** D-AUTH-06
- **Tests:** `tests/test_ownership.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-016 — Branch Manager assignment and recognition

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Depends on:** AUTH-006, AUTH-008, D-AUTH-07
- **Tests:** `tests/test_workforce_roles.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-017 — Workforce management UI (memberships and branch assignments)

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Depends on:** AUTH-008, AUTH-012
- **Tests:** `tests/test_authz_baseline_routes.py`, `tests/test_workforce_roles.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-018 — Branch-scoped authorization

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Depends on:** AUTH-008
- **Tests:** `tests/test_auth_context.py`, `tests/test_permission_resolution.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### AUTH-019 — Policy representation once it decides access

- **Class:** B
- **Status (register):** `NOT DECIDED` (D-AUTH-08 open, non-blocking) — proceeding under the explicit trust statement in `docs/SECURITY.md` §4.3, as that decision allows.
- **Depends on:** D-AUTH-08
- **Tests:** — (see the register entry)
- **Remaining:** product-owner review, commit and CI. No code outstanding.


## CUST — Customer

### CUST-001 — Customer registration, sign-in and password change

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_auth.py`, `tests/test_m4_account_security.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### CUST-002 — Customer self-service password reset

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-CUST-01 (channel)
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### CUST-003 — Customer profile management

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Tests:** `tests/test_customer_experience.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### CUST-004 — Menu browsing, categories and dish detail

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_m5_catalog.py`, `tests/test_menu.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### CUST-005 — English and Nepali menu content

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_m5_catalog.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### CUST-006 — Nepali user-interface text

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-CUST-02
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### CUST-007 — In-page dish search

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.** (was `IMPLEMENTED, NOT VERIFIED` for lack of a test)
- **Tests:** `tests/test_customer_experience.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### CUST-008 — Server-side search and attribute filters

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Tests:** `tests/test_customer_experience.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### CUST-009 — Dietary preferences and recommendations

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_match_scoring.py`, `tests/test_preference_safeguard.py`, `tests/test_recommendations.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### CUST-010 — Session cart

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Tests:** `tests/test_customer_experience.py`, `tests/test_orders.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### CUST-011 — Checkout with server-side pricing and tax

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_orders.py`, `tests/test_pricing.py`, `tests/test_restaurant_ops.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### CUST-012 — Order history, detail and customer cancellation

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_orders.py`, `tests/test_restaurant_ops.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### CUST-013 — Live order status

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Tests:** `tests/test_customer_experience.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### CUST-014 — Customer payment history

- **Class:** A
- **Status (register):** `DELIVERED` (DC12)
- **Depends on:** FIN-005 for balance semantics (approved, D-FIN-01)
- **Tests:** `tests/test_customer_payment_history.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### CUST-015 — Outstanding balance visibility

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` (corrected in DC12 — the entry below was stale: the work landed with FIN-005/DC6 once D-FIN-01 was approved)
- **Depends on:** D-FIN-01 (approved 2026-11-19)
- **Tests:** `tests/test_customer_payment_history.py`, `tests/test_order_balances.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### CUST-016 — Customer-initiated payment (incl. partial)

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-FIN-03
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### CUST-017 — Reservations

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_reservations.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### CUST-018 — Customer notifications

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-UX-01 (channel; local-first, no email exists)
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### CUST-019 — Responsive customer interface

- **Class:** E
- **Status (register):** `DELIVERED, DEVICE CHECK OUTSTANDING` (DC10)
- **Tests:** `tests/test_m6_2_responsive.py`, `tests/test_m6_design.py`, `tests/test_responsive_and_empty_states.py`
- **Remaining:** physical evidence (device, display or printer).

### CUST-020 — Customer dashboard

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_reservations.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.


## POS — Point of sale

### POS-001 — Staff dashboard

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_reservations.py`, `tests/test_ui_overhaul.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### POS-002 — Staff order entry (dine-in and takeaway)

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_m3_staff_orders.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### POS-003 — Table assignment and table board

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_m3_staff_orders.py`, `tests/test_restaurant_ops.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### POS-004 — Order workflow (status transitions)

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_restaurant_ops.py`, `tests/test_staff_orders.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### POS-005 — Open-order editing (add/remove items)

- **Class:** A
- **Status (register):** `DELIVERED` (DC3)
- **Tests:** `tests/test_pos_workflow.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### POS-006 — Order notes and special instructions

- **Class:** A
- **Status (register):** `DELIVERED` (DC3)
- **Tests:** `tests/test_kitchen_display.py`, `tests/test_pos_workflow.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### POS-007 — Customer lookup and attribution at the POS

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-POS-01
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### POS-008 — Payment collection (full and partial)

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_payment_ledger.py`, `tests/test_payment_ledger_service.py`, `tests/test_payments.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### POS-009 — Authorized discounts

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` (global-role caps)
- **Tests:** `tests/test_pricing.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### POS-010 — Receipts and bill printing

- **Class:** E
- **Status (register):** `DELIVERED` (DC3; numbering and 58/80 mm paper
  width DC13, owner-approved 2026-11-20)
- **Tests:** `tests/test_pos_workflow.py`,
  `tests/test_receipt_paper_width.py`, `tests/test_receipt_paper_width_migration.py`
- **Remaining:** physical evidence — **a real 58 mm and 80 mm thermal
  printer**. Both layouts are implemented and tested as page geometry; no
  printer has been tested. Separately, D-POS-02's **statutory receipt
  fields are still unresolved** and still block the pilot; that is a
  decision, not unfinished code.

### POS-011 — Live operational updates for staff

- **Class:** A
- **Status (register):** `DELIVERED` (DC3)
- **Tests:** `tests/test_kitchen_display.py`, `tests/test_pos_workflow.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### POS-012 — Staff sold-out control

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_m5_catalog.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### POS-013 — Staff reservation handling

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_reservations.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### POS-014 — Staff order queue pagination

- **Class:** A
- **Status (register):** `DELIVERED` (DC3)
- **Tests:** `tests/test_pos_workflow.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.


## KITCHEN — Kitchen

### KITCHEN-001 — Kitchen display queue

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_kitchen.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### KITCHEN-002 — Preparation status, timestamps and stats

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_kitchen.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### KITCHEN-003 — Automatic refresh

- **Class:** A
- **Status (register):** `DELIVERED` (DC4 — verified)
- **Tests:** `tests/test_kitchen_display.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### KITCHEN-004 — New-order notification

- **Class:** A
- **Status (register):** `DELIVERED` (DC4)
- **Tests:** `tests/test_kitchen_display.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### KITCHEN-005 — Kitchen-visible order notes

- **Class:** A
- **Status (register):** `DELIVERED` (DC4; unblocked by POS-006)
- **Tests:** `tests/test_kitchen_display.py`, `tests/test_pos_workflow.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### KITCHEN-006 — Item-level preparation status

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-KIT-01
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### KITCHEN-007 — Screen-appropriate kitchen layout

- **Class:** E
- **Status (register):** `DELIVERED, DEVICE CHECK OUTSTANDING` (DC4)
- **Tests:** `tests/test_kitchen_display.py`
- **Remaining:** physical evidence (device, display or printer).


## ADMIN — Administration

### ADMIN-001 — Admin dashboard

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_sales.py`, `tests/test_ui_overhaul.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-002 — Account management (list, deactivate, reactivate, reset code)

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` (global-role rules)
- **Tests:** `tests/test_m4_account_security.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-003 — Staff invitation and onboarding

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_m4_account_security.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-004 — Staff approval and revocation

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_staff_approval.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-005 — Customer management

- **Class:** A
- **Status (register):** `DELIVERED` (DC5)
- **Tests:** `tests/test_admin_operations.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-006 — Role and permission management UI

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Tests:** `tests/test_workforce_roles.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### ADMIN-007 — Menu and category management

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_m5_catalog.py`, `tests/test_menu.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-008 — Ingredient and recipe management

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_inventory.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-009 — Table management

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_restaurant_ops.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-010 — Payments view and refunds

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_payment_ledger_service.py`, `tests/test_payments.py`, `tests/test_ui_overhaul.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-011 — Tax and discount-cap settings

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_pricing.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-012 — Sales reports

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_pricing.py`, `tests/test_sales.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-013 — Operational reports

- **Class:** A
- **Status (register):** `DELIVERED` (DC5)
- **Tests:** `tests/test_admin_operations.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-014 — Audit history view

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` (reclassified in the v1.0 correction pass from `IMPLEMENTED, NOT VERIFIED`: the content test below had been missed)
- **Tests:** `tests/test_ui_overhaul.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-015 — Restaurant profile

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_m5_catalog.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ADMIN-016 — Administrative notifications

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-UX-01
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### ADMIN-017 — Paginated admin lists

- **Class:** A
- **Status (register):** `DELIVERED` (DC5)
- **Tests:** `tests/test_admin_operations.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.


## FIN — Financial

### FIN-001 — Payment ledger as the only payment writer

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_mysql_concurrency.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### FIN-002 — Multiple partial payments per order

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` — see POS-008.
- **Tests:** — (see the register entry)
- **Remaining:** none, except the MySQL caveat that applies to every row.

### FIN-003 — Refunds against a specific payment

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` — see ADMIN-010.
- **Tests:** — (see the register entry)
- **Remaining:** none, except the MySQL caveat that applies to every row.

### FIN-004 — Ledger corrections and adjustments

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Tests:** `tests/test_ledger_corrections.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### FIN-005 — Post-completion order balance (one order)

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Tests:** `tests/test_order_balances.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### FIN-006 — Visit/table bills and split bills

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-FIN-02
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### FIN-007 — Customer-level outstanding balance (aggregate across orders)

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-FIN-05, FIN-005, POS-007
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### FIN-008 — Consistent financial figures across interfaces

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Tests:** `tests/test_order_balances.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### FIN-009 — Financial reporting for refunds/corrections

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Depends on:** FIN-004 — met
- **Tests:** `tests/test_ledger_corrections.py`, `tests/test_payments.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.


## INV — Inventory

### INV-002 — Stock movements (purchase, restock, waste, adjustment)

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_inventory.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### INV-003 — Stock movement history view

- **Class:** A
- **Status (register):** `DELIVERED` (DC7)
- **Tests:** `tests/test_inventory_reporting.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### INV-004 — Automatic deduction on completed sales

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_inventory.py`, `tests/test_mysql_concurrency.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### INV-005 — Low-stock indicators

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_inventory.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### INV-006 — Inventory and ingredient-usage reports

- **Class:** A
- **Status (register):** `DELIVERED` (DC7)
- **Tests:** `tests/test_inventory_reporting.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### INV-007 — Ingredient costs and stock valuation

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-INV-01
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### INV-008 — Consistent stock calculation

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** `tests/test_demo_flow.py`, `tests/test_inventory.py`, `tests/test_llm.py`, `tests/test_mysql_concurrency.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.


## AI — AI

### AI-001 — Local Qwen recommendation explanations

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` (the integration, guards and failure behaviour; not inference quality with the real weights)
- **Tests:** `tests/test_llm.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AI-002 — Gemini provider integration

- **Class:** D
- **Status (register):** `DELIVERED, LIVE CALL NOT VERIFIED` (DC8)
- **Tests:** `tests/test_ai_assistant.py`
- **Remaining:** a credential. The provider has never been contacted.

### AI-003 — AI provider configuration and AI-disabled mode

- **Class:** A
- **Status (register):** `DELIVERED` (DC8)
- **Tests:** `tests/test_ai_assistant.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AI-004 — Owner/Admin-only AI access

- **Class:** A
- **Status (register):** `DELIVERED` (DC8)
- **Tests:** `tests/test_ai_assistant.py`, `tests/test_permissions.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AI-005 — Restaurant-scoped system instructions

- **Class:** A
- **Status (register):** `DELIVERED` (DC8)
- **Tests:** `tests/test_ai_assistant.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AI-006 — Business, sales, menu and operational insights

- **Class:** A
- **Status (register):** `DELIVERED UNDER A STATED ASSUMPTION` (DC8)
- **Tests:** `tests/test_ai_assistant.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AI-007 — Usage metering (tokens, requests, model and provider records)

- **Class:** A
- **Status (register):** `DELIVERED` (DC8)
- **Tests:** `tests/test_ai_assistant.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### AI-008 — Cost estimates in USD and NPR

- **Class:** C
- **Status (register):** `NOT DECIDED — DELIBERATELY NOT BUILT`
- **Depends on:** D-AI-03
- **Tests:** `tests/test_ai_assistant.py`
- **Remaining:** the decision. Deliberately not built.

### AI-009 — Graceful offline behaviour

- **Class:** A
- **Status (register):** `DELIVERED` (DC8)
- **Tests:** `tests/test_ai_assistant.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.


## ORG — Organization

### ORG-001 — Installation, organization and branch identity (O1)

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE`
- **Tests:** — (see the register entry)
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ORG-002 — Memberships and branch assignments (O2)

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` (data and services; no UI — AUTH-017)
- **Tests:** — (see the register entry)
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ORG-004 — Organization and branch information in the admin interface

- **Class:** A
- **Status (register):** `DELIVERED` (DC9)
- **Tests:** `tests/test_organization_overview.py`, `tests/test_permission_resolution.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### ORG-005 — Branch data scoping

- **Class:** C
- **Status (register):** `NOT DECIDED — DELIBERATELY NOT BUILT`
- **Depends on:** D-ORG-01
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### ORG-006 — Organization-level shared customer identity foundation

- **Class:** C
- **Status (register):** `BLOCKED ON D-ORG-02 — DELIBERATELY NOT BUILT` (DC9)
- **Depends on:** D-ORG-02, AUTH-008 (done)
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### ORG-007 — Optional organization-level shared menu templates

- **Class:** C
- **Status (register):** `BLOCKED ON D-ORG-03 — DELIBERATELY NOT BUILT` (DC9)
- **Depends on:** D-ORG-03
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.


## UX — Configuration and UX

### UX-002 — Branding and logo

- **Class:** A
- **Status (register):** `DELIVERED` (DC10)
- **Tests:** `tests/test_branding.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### UX-003 — Currency configuration

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-CFG-01
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### UX-005 — Menu display settings

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-CFG-02
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### UX-006 — Reservation slot configuration

- **Class:** A
- **Status (register):** `DELIVERED` (DC10)
- **Tests:** `tests/test_reservation_settings.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### UX-008 — Receipt formatting

- **Class:** A
- **Status (register):** `DELIVERED with POS-010` (DC3; paper width DC13) — was `BLOCKED` by POS-010 and D-POS-02
- **Tests:** `tests/test_branding.py`, `tests/test_pos_workflow.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### UX-009 — Language preferences

- **Class:** C
- **Status (register):** `PARTIALLY IMPLEMENTED — the remainder is BLOCKED on D-CUST-02`
- **Depends on:** D-CUST-02
- **Tests:** `tests/test_m5_catalog.py`
- **Remaining:** the decision. Deliberately not built.

### UX-010 — Operational settings

- **Class:** C
- **Status (register):** `NOT DECIDED`
- **Depends on:** D-CFG-03
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### UX-011 — Installation and onboarding experience

- **Class:** C
- **Status (register):** `PARTIALLY IMPLEMENTED — the remainder is BLOCKED on D-CFG-04`
- **Depends on:** D-CFG-04
- **Tests:** — (see the register entry)
- **Remaining:** the decision. Deliberately not built.

### UX-012 — Responsive staff, admin and kitchen interfaces

- **Class:** E
- **Status (register):** `DELIVERED, DEVICE CHECK OUTSTANDING` (DC10)
- **Tests:** `tests/test_responsive_and_empty_states.py`
- **Remaining:** physical evidence (device, display or printer).

### UX-013 — Helpful errors and empty states

- **Class:** A
- **Status (register):** `DELIVERED` (DC10 — now verified)
- **Tests:** `tests/test_responsive_and_empty_states.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.


## INT — Integration

### INT-001 — Customer → staff → kitchen → payment → report flow

- **Class:** A
- **Status (register):** `VERIFIED COMPLETE` (test-client level)
- **Tests:** `tests/test_demo_flow.py`, `tests/test_m10_end_to_end.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### INT-002 — Access-aware navigation

- **Class:** B
- **Status (register):** `IMPLEMENTED, NOT VERIFIED` — complete in the working tree; awaiting product-owner review, commit and CI. **SQLite only; MySQL and CI not verified.**
- **Tests:** `tests/test_service_authorization.py`
- **Remaining:** product-owner review, commit and CI. No code outstanding.

### INT-003 — Live dashboard updates

- **Class:** A
- **Status (register):** `DELIVERED` (DC11)
- **Tests:** `tests/test_cross_role_consistency.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### INT-004 — Cross-role financial and stock consistency checks

- **Class:** A
- **Status (register):** `DELIVERED` (DC11)
- **Tests:** `tests/test_cross_role_consistency.py`
- **Remaining:** none, except the MySQL caveat that applies to every row.

### INT-005 — Documentation reconciliation

- **Class:** A
- **Status (register):** `DELIVERED` (DC11)
- **Tests:** — (see the register entry)
- **Remaining:** none, except the MySQL caveat that applies to every row.

### INT-006 — Final deferred-work list

- **Class:** A
- **Status (register):** `DELIVERED` (DC11)
- **Tests:** — (see the register entry)
- **Remaining:** none, except the MySQL caveat that applies to every row.


## NFR — Non-functional

### NFR-001 — Minimum customer capacity

- **Class:** C
- **Status (register):** `MEASURED AT SCALE, ACCEPTANCE BLOCKED ON D-NFR-01`
- **Depends on:** D-NFR-01; POS-014, ADMIN-017 for the known pagination obstacles. - **MEASURED 2026-11-20 — at the approved scale, with no capacity claim
- **Tests:** `tests/test_authz_baseline_services.py`, `tests/test_backup_restore.py`, `tests/test_m4_account_security.py`
- **Remaining:** the decision. Deliberately not built.


## Cross-referenced requirement ids

These ids exist in the register but delegate to another entry, so they
carry no separate status and are not counted above.

| ID | Delegates to |
| --- | --- |
| INV-001 | Ingredients and recipes — `VERIFIED COMPLETE` (see ADMIN-008). |
| ORG-003 | Workforce permission integration |
| UX-001 | Restaurant profile — `VERIFIED COMPLETE` (see ADMIN-015). |
| UX-004 | Tax configuration — `VERIFIED COMPLETE` (see ADMIN-011). |
| UX-007 | Table configuration — `VERIFIED COMPLETE` (see ADMIN-009). |

## The caveat that applies to every class-A row

**Class A now means "verified on SQLite and MySQL 8.0.46".**
`docs/MYSQL_VERIFICATION.md` was executed on 2026-11-21 at head
`c3a9e5d17f64`: full suite **5,176 passed, 0 failed** on MySQL (5,151 on
SQLite), campaign migrations 76, ledger concurrency 53, backup and restore 48
(real `mysqldump` round trips among them), all six CI guards exact. It found nine real defects, two of which had
made the campaign undeployable on MySQL (known issues #44, #45); one finding
stays open as a product question (#51, **D-INV-02**). The run was **local**,
not CI, and covers neither privilege separation nor any device, printer,
live AI call, deployment or pilot.

**Since then (DC15–DC17, same day), three narrower claims can be added.**
Every page was **rendered in a real browser** at one desktop viewport with
a clean console, which found and closed one layout defect the whole suite
could not see (#53). Capacity was **measured on MySQL** as well as SQLite
at the approved scale, the two engines agreeing to within about 1 %. And
known issue **#13** was closed, with the migration chain re-verified clean
under `-W error::DeprecationWarning` on both engines. The SQLite suite
figure above is DC14's; the current one is in
`docs/RMS_FINAL_COMPLETION_REPORT.md` §3. **Narrow-width layout, devices,
printers, a live AI call, CI, deployment and a pilot all remain
unevidenced.**

