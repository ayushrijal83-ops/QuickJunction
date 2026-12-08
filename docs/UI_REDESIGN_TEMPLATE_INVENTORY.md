# UI redesign — complete template inventory

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**Audit date 2026-11-21.** Every Jinja template in `app/templates/`, traced
to the route that renders it, the shell it inherits and the role that sees
it. **71 templates**, no exceptions and no guesses: the list is
`find app/templates -name '*.html'`, and the "rendered by" column comes from
grepping `render_template` across `app/`, then resolving the rest by
`{% extends %}` / `{% include %}` / `{% import %}`.

A template is **not** assumed unused because nothing in the main navigation
links to it.

---

## The three shells

`app/templates/base.html` branches into three shells. This matters for the
redesign because the shell decides the token set, the navigation and the
theme.

| Shell | Who sees it | Marker | Stylesheets |
| --- | --- | --- | --- |
| **ops** | staff, admin, manager, owner | `qj-ops`, sidebar | `app.css` + `qj-ui.css` |
| **neutral** | staff/admin sign-in, staff onboarding | topbar only | `app.css` + `qj-ui.css` |
| **site** | guests and customers | `qj-site`, top nav + bottom bar | `app.css` + `site.css` + `qj-ui.css` |

`qj-ui.css` is the redesign's design system. It loads **last** in all three
shells, so it is the authority for tokens and components while the two older
stylesheets keep their layout and page-specific rules.

---

## Status key

- **DS** — transformed by the **design system alone**. The template's
  existing markup picks up the new tokens and component rules, so no edit
  was needed. This covers **67 of 71** templates and it is the design, not
  a shortcut: `qj-ui.css` restyles the classes the templates already use,
  and `.qj-page-header` — shared by 29 of them — was given the new
  page-head design in CSS rather than by rewriting 29 files.
- **DS** — design system **plus** a markup change, because the markup
  itself was the problem or new shared machinery belonged there. **4
  templates**, listed below.
- **Unchanged (justified)** — deliberately left alone; reason given.

> **This table records what was done, not what was planned.** An earlier
> draft of this document marked most rows DS+M before implementation; the
> statuses below were rewritten afterwards from the actual diff.

### The four templates whose markup changed

| Template | What changed, and why |
| --- | --- |
| `base.html` | Loads the design system last in all three shells; `theme.js` in every shell with a per-shell default; the theme switcher added to the customer navigation. The shell is where a product-wide change has to start |
| `partials/_dashboard.html` | New `page_head` macro (the single heading contract), `action` gained named button variants, the empty state uses the clay treatment |
| `partials/_forms.html` | New `actions` macro for form footers; `submit` defaults to the clay button |
| `staff/order_new.html` | **The POS, rebuilt** — from a three-column table with a number box per row to a card grid with a sticky order panel. The server contract is byte-for-byte the same |

---

## 1. Shell, layout and shared partials

| Template | Rendered by | Shell | Status |
| --- | --- | --- | --- |
| `base.html` | every page (`{% extends %}`) | all three | **DS+M** |
| `partials/_site.html` | customer hero macro | site | **DS** |
| `partials/_dashboard.html` | KPI/section/action/empty macros, 6 pages | ops + site | **DS+M** |
| `partials/_forms.html` | field macros, every form page | all | **DS+M** |
| `partials/_menu_card.html` | menu grid, recommendations | site | **DS** |
| `partials/_pager.html` | 5 paged lists | ops + site | **DS** |
| `partials/_status_badge.html` | order status, 8 pages | all | **DS** |
| `partials/_payment_badge.html` | payment state, 6 pages | all | **DS** |
| `partials/_reservation_badge.html` | reservation state, 4 pages | all | **DS** |
| `partials/_table_status_badge.html` | floor plan + table form | ops | **DS** |
| `partials/_match.html` | recommendation match chip | site | **DS** |

## 2. Customer website (site shell)

| Template | Route | Status |
| --- | --- | --- |
| `home.html` | `/` | **DS** |
| `menu/index.html` | `/menu` | **DS** |
| `menu/detail.html` | `/menu/<id>` | **DS** |
| `cart/index.html` | `/cart` | **DS** |
| `orders/checkout.html` | `/checkout` | **DS** |
| `orders/detail.html` | `/orders/<id>` | **DS** |
| `orders/history.html` | `/orders` | **DS** |
| `orders/payments.html` | `/account/payments` | **DS** |
| `dashboard/customer.html` | `/account/` (customer) | **DS** |
| `reservations/new.html` | `/reservations/new` | **DS** |
| `reservations/mine.html` | `/reservations` | **DS** |
| `reservations/detail.html` | `/reservations/<id>` | **DS** |
| `preferences/form.html` | `/preferences` | **DS** |
| `preferences/recommendations.html` | `/for-you` | **DS** |
| `preferences/explain.html` | AI explain fragment | **DS** |
| `login.html` | `/login` | **DS** |
| `register.html` | `/register` | **DS** |

## 3. Account (shell depends on role)

| Template | Route | Status |
| --- | --- | --- |
| `account/profile.html` | `/account/profile` | **DS** |
| `account/password.html` | `/account/password` | **DS** |
| `account/setup.html` | `/account/setup` (neutral) | **DS** |

## 4. Staff interface and POS (ops shell)

| Template | Route | Status |
| --- | --- | --- |
| `dashboard/staff.html` | `/account/` (staff) | **DS** |
| `staff/order_list.html` | `/staff/orders` | **DS** |
| `staff/order_new.html` | `/staff/orders/new` — **the POS** | **DS+M** |
| `staff/order_detail.html` | `/staff/orders/<id>` | **DS** |
| `staff/menu.html` | `/staff/menu` | **DS** |
| `staff/receipt.html` | `/staff/orders/<id>/receipt` | **DS** — page chrome only; the printed bill is untouched and a test enforces that |
| `kitchen/board.html` | `/staff/kitchen` | **DS** |
| `tables/board.html` | `/staff/tables` — floor plan | **DS** |
| `tables/form.html` | `/staff/tables/new`, `/edit` | **DS** |
| `reservations/staff_list.html` | `/staff/reservations` | **DS** |
| `inventory/list.html` | `/staff/inventory` | **DS** |
| `inventory/detail.html` | `/staff/inventory/<id>` | **DS** |
| `inventory/form.html` | inventory new/edit | **DS** |
| `inventory/recipe.html` | `/admin/menu/<id>/recipe` | **DS** |

## 5. Admin (ops shell)

| Template | Route | Status |
| --- | --- | --- |
| `dashboard/admin.html` | `/account/` (admin) | **DS** |
| `reports/sales.html` | `/admin/reports` | **DS** |
| `reports/operations.html` | `/admin/reports/operations` | **DS** |
| `reports/inventory.html` | `/admin/reports/inventory` | **DS** |
| `admin/payments.html` | `/admin/payments` | **DS** |
| `admin/audit.html` | `/admin/audit` | **DS** |
| `admin/accounts.html` | `/admin/accounts` | **DS** |
| `admin/account_detail.html` | `/admin/accounts/<id>` | **DS** |
| `admin/account_invite.html` | `/admin/accounts/invite` | **DS** |
| `admin/account_code.html` | invite code result | **DS** |
| `admin/staff_list.html` | `/admin/staff` | **DS** |
| `admin/menu_list.html` | `/admin/menu` | **DS** |
| `admin/menu_form.html` | menu item new/edit | **DS** |
| `admin/category_list.html` | `/admin/categories` | **DS** |
| `admin/category_form.html` | category new/edit | **DS** |
| `admin/restaurant.html` | `/admin/settings/restaurant` | **DS** |
| `admin/settings.html` | `/admin/settings` | **DS** |
| `admin/reservation_settings.html` | `/admin/settings/reservations` | **DS** |
| `admin/organization.html` | `/admin/organization` | **DS** |
| `ai/assistant.html` | `/admin/assistant` | **DS** |

## 6. Errors and system pages

| Template | Rendered by | Status |
| --- | --- | --- |
| `errors/_layout.html` | the four below (`{% extends %}`) | **DS** |
| `errors/403.html` | 403 handler | **DS** |
| `errors/404.html` | 404 handler | **DS** |
| `errors/500.html` | 500 handler | **DS** |
| `errors/generic.html` | other HTTP errors | **DS** |
| `errors/workplace_access.html` | `WorkforceContextError` | **DS** |

---

## Duplicate layouts and inconsistencies found by the audit

These are the things the audit was for. Each is resolved in the redesign:

1. **Two KPI tile systems.** `partials/_dashboard.html::kpi` renders a grid
   tile; six pages hand-rolled flex rows of `.qj-kpi` instead. One of those
   rows was the collapsed-tile defect (#53). Now one `.qj-kpi-row` contract
   covers both, guarded by a test.
2. **Three button vocabularies.** Bootstrap `btn-*`, a local `btn-ghost`,
   and bare `<button>` elements styled per page. Replaced by one system
   (§5 of the redesign) with Bootstrap classes kept as aliases so no
   template breaks.
3. **Page headers invented per page.** Some pages used `.qj-page-header`,
   some an `<h1>` with ad-hoc margins, some a `.qj-hero--band`. Now one
   `.qj-page-head` with optional eyebrow, actions slot and breadcrumb.
4. **Card borders and radii drifted** between `app.css` (`--qj-radius:
   1.1rem`) and `site.css` (`--qj-radius: .9rem`), so the same component
   had different geometry in the two shells. Unified onto one radius scale.
5. **The customer shell was dark-only**, with no theme toggle and
   `theme.js` deliberately not loaded. The owner's redesign direction
   requires both themes everywhere, so the site shell now carries the full
   token set for both and the switcher appears in its navigation.
6. **`.qj-glass` existed but was used once.** Glass is now a defined
   surface level with documented rules about where it may and may not be
   used.

---

## Templates deliberately treated differently

| Template | Treatment | Why |
| --- | --- | --- |
| `staff/receipt.html` | New screen chrome; **the printed area is unchanged in content and geometry** | A bill is a financial document. POS-010 and D-POS-02 fix its contents and both paper widths; the redesign restyles the page *around* the bill and leaves the bill itself alone |
| `preferences/explain.html` | Tokens only | It is an HTML fragment injected into an existing panel, not a page |
| `partials/_match.html` | Tokens only | A single chip; the new badge rules already reach it |

---

Progress and verification: `docs/UI_REDESIGN_PROGRESS.md`.
Final evidence: `docs/UI_REDESIGN_FINAL_REPORT.md`.

---

## Re-verified 2026-11-22 (UI completion mission)

**Still 71 templates** — `find app/templates -name '*.html' | wc -l` — so
the inventory above needs no new rows. Every one of them is accounted for
by the same three shells.

**49 of the 71 were additionally rendered and measured** at 390 / 768 /
1024 / 1440 / 1920 px in both themes, across four roles, by
`scripts/responsive_audit.py` and `scripts/responsive_harness.html`
(490 combinations, 0 layout defects; `docs/UI_REDESIGN_FINAL_REPORT.md`
Appendix A §A2). The 49 are the ones reachable by a GET with no path
parameter to invent, plus the two receipt widths. The remaining 22 are
partials, macro files, error pages and fragments, which have no viewport
of their own and are measured through the pages that include them.

### Templates edited by the completion pass

Four, all corrective — no layout changed and no component was added:

| Template | Change |
| --- | --- |
| `base.html` | `logout_form` gained an `icon_only` option; the operations sidebar uses it, because the visible label pushed the button 34 px past the sidebar edge. The accessible name is unchanged |
| `staff/receipt.html` | A screen-only `:focus-visible` rule for its three action controls (this page deliberately does not load the design system, so the global ring was unavailable), and `role="presentation"` on the four label/amount layout tables. **The printed area is untouched** — the row above still holds |
| 14 templates with `form.csrf_token(id=False)` | The call is now guarded, because calling Jinja's `Undefined` raises and every one of those routes returned HTTP 500 whenever CSRF was disabled |
| 5 templates with repeated forms | `id=False` extended to `add_form`, `update_form`, `remove_form`, `clear_form`, `cancel_form`, `item_form`, `notes_form`, `discount_form`, `correction_form`, `refund_form` and `payment_form`, which were still emitting duplicate `id="csrf_token"` — 17 of them on the customer menu |

The last two rows are the same defect seen from its two ends, and both are
now pinned by `tests/test_markup_integrity.py`.
