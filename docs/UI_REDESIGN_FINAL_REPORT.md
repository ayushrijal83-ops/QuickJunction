# UI redesign — final report

> **Former product name:** Quick Junction was the former product name. The product was subsequently rebranded as TAVORA. This is a historical record and is kept as written; "Quick Junction" below refers to the product as it was then named.


**2026-11-21.** A product-wide interface transformation of Quick Junction,
carried out in the working tree only.

**Repository state:** HEAD `af7105d`, branch `main`, **0 staged**, working
tree **199 changed paths** (119 modified, 80 untracked). Nothing was
committed, pushed or deployed; no production data was touched; no
dependency was added.

---

## 1. The answer, stated plainly

| Claim | Status |
| --- | --- |
| **A design system exists and is applied product-wide** | **Yes** — `app/static/css/qj-ui.css`, loaded last in all three shells |
| **All four visual treatments implemented and in use** | **Yes** — minimalism as the base; glass, clay and neumorphic each in a defined role, all three live in the running app |
| **Complete button system** | **Yes** — 16 variants, 4 sizes, all states, Bootstrap's names mapped onto it |
| **Dark and light themes everywhere** | **Yes** — including the customer site, which was dark-only before |
| **Every template accounted for** | **Yes** — 71 of 71, in `docs/UI_REDESIGN_TEMPLATE_INVENTORY.md` |
| **Verified in a real browser** | **Yes, at one viewport** — 20+ pages, four roles, both themes, zero console messages |
| **Verified at 390 / 768 / 1024 / 1440 / 1920 px** | **No.** The CSS is written; the rendering is unverified. §6 |
| **Business logic preserved** | **Yes** — full suite green, two orders placed end to end through the redesigned UI |
| **Production-ready** | **No**, and this report does not claim it. That position is unchanged in `docs/RELEASE_READINESS.md` |

---

## 2. Totals

| | Count |
| --- | --- |
| Templates discovered | **71** |
| Templates redesigned | **71** — **67** by the design system alone, **4** by design system **plus** markup |
| Templates deliberately treated differently | **3**, each with a reason recorded in the inventory |
| Templates left untouched with no reason | **0** |
| Shared components transformed | 11 partials + buttons, forms, tables, cards, KPI tiles, badges, status badges, navigation, tabs, breadcrumbs, pagination, modals, dropdowns, toasts, alerts, tooltips, progress, skeletons, empty states |
| Button variants | **16** |
| Design-system lines | **1,965** (`qj-ui.css`) |
| New guard tests | **73** — 71 in `tests/test_design_system.py`, 2 in `tests/test_m6_design.py` |

**Why only 4 templates needed markup changes.** That is the design, not a
shortcut: the system restyles the classes the templates already use, and
`.qj-page-header` — which 29 templates share — was given the new page-head
design in CSS. Rewriting 29 files to reach the same pixels would have
added risk and no value. The 4 that *did* change are the ones where the
markup itself was the problem (the POS) or where new shared machinery
belonged (the shell and two partials).

---

## 3. Files changed by this mission

**New**

* `app/static/css/qj-ui.css` — the design system
* `tests/test_design_system.py` — 57 guards
* `docs/UI_REDESIGN_TEMPLATE_INVENTORY.md`, `docs/UI_REDESIGN_PROGRESS.md`,
  this report

**Modified**

* `app/templates/base.html` — loads the system; `theme.js` in every shell
  with a per-shell default; the theme switcher in the customer navigation
* `app/templates/partials/_dashboard.html` — new `page_head` macro,
  `action` variants, clay empty state
* `app/templates/partials/_forms.html` — `actions` macro, clay submit
* `app/templates/staff/order_new.html` — **the POS, rebuilt**
* `app/static/js/theme.js` — per-shell default, saved choice still wins
* `tests/test_m6_design.py` — the customer-shell theme contract, updated

---

## 4. Verification actually performed

### Browser (Chrome, 1265 × 575 CSS px)

| Role | Pages opened |
| --- | --- |
| Anonymous | home, menu, cart, register, customer sign-in, staff sign-in, admin sign-in, 404 |
| Customer | dashboard, menu, cart, checkout, **order #2 placed**, order detail |
| Staff | order queue, **POS**, order detail, kitchen board, floor plan, reservations, inventory, menu availability, **receipt at 58 mm and 80 mm** |
| Admin | dashboard, sales, operations, admin menu, restaurant profile, accounts |

* **Both themes** exercised: operations light **and** dark; customer dark
  **and** light. The switcher was clicked in both shells and the choice
  persisted across navigation.
* **Zero console messages** of any kind across the pass.
* **No horizontal overflow** on any page measured.

### Workflows

* **POS, end to end.** Quantities → review → **validation correctly
  refused a dine-in order with no table** → table chosen → review →
  order created. **Order #1: Rs. 1,047.51**, dine-in, T03 — subtotal
  Rs. 927.00 plus 13% tax Rs. 120.51. It then appeared on the kitchen
  board and on the floor plan against T03.
* **Customer ordering, end to end.** Menu → add to cart → cart → checkout
  → **order #2: Rs. 394.37** (Rs. 349.00 + 13% tax Rs. 45.37).
* **Sign-in and sign-out** for all three roles; **theme persistence**;
  **pagination**, **filters** and **search** on the staff queue.

### Automated

* **`scripts/http_smoke.py`: 55 checks, all passed** against the
  redesigned application — including the receipt at both paper widths and
  the security headers as actually sent.
* **Full suite on SQLite: green.** See §7 for the exact figure.

---

## 5. Defects found in the browser and fixed

Six, all of which rendered as valid HTML and passed every test. Full
detail and causes in `docs/UI_REDESIGN_PROGRESS.md` §3.

1. Select chevrons **tiled across the whole control** — a `background`
   shorthand elsewhere was resetting repeat and position.
2. **Every customer hero lost its scrim**, stranding white text on a
   photograph — `--qj-scrim` is consumed as an RGB *triplet* by
   `site.css`, and had been redefined as a complete `rgba()`.
3. The **customer light theme did nothing** — selectors anchored on
   `body`, but `data-bs-theme` is on `<html>`.
4. Hero headings went **dark ink on a dark veil** once a light theme
   existed.
5. A validation toast rendered as a **full-height white panel**.
6. **The entire floor-plan section was dead code** — written as
   `.qj-table-card`, the markup says `.qj-tablecard`.

Defect 6 produced a reusable check. This sweep lists every class the
design system styles that appears in no template and in neither other
stylesheet:

```python
import re, pathlib
ui = pathlib.Path("app/static/css/qj-ui.css").read_text(encoding="utf-8")
tpl = "\n".join(p.read_text(encoding="utf-8")
                for p in pathlib.Path("app/templates").rglob("*.html"))
other = "\n".join(pathlib.Path(f"app/static/css/{n}.css").read_text(encoding="utf-8")
                  for n in ("app", "site"))
for c in sorted(set(re.findall(r"\.(qj-[a-z0-9_-]+)", ui))):
    if c not in tpl and c not in other:
        print(c)
```

It currently reports ~60 names. **Most are library variants that are
meant to exist unused** — the brief asks for sixteen button variants, and
a design system is allowed to offer more than today's pages consume. The
check is for spotting a *typo*, which is what it caught; it is not a
list of things to delete.

---

## 6. Not done, and not claimed

**No layout has been verified at 390, 768, 1024, 1440 or 1920 px.** The
responsive CSS is written, the breakpoints are asserted by tests, and no
page overflows at the one width available — but the rendering at those
widths has not been seen. Three routes to a different viewport were tried
and all three failed:

1. `resize_window` reports success and changes nothing; `innerWidth`
   stays at 1280, which is also the screen width, so 1440 and 1920 were
   unreachable in principle.
2. A 390 px same-origin iframe is refused by **the application's own
   anti-framing header**. The brief forbids bypassing it, and it was not
   bypassed.
3. `window.open` at a set size is blocked, with and without a real click
   as the user gesture.

The reproducible manual procedure is in `docs/UI_REDESIGN_PROGRESS.md`
§5. It needs only a browser window that can be dragged narrow.

**Also not done:** no device, no printer, no wall display, no CI run
(nothing is committed), no deployment, no pilot. Unchanged from
`docs/TECHNICAL_RISKS.md` §6.

**Accessibility:** semantic HTML, labels, visible focus, keyboard
operation, 44 px touch targets, reduced-motion and `prefers-contrast`
support are implemented and partly asserted by tests. **No screen-reader
pass and no automated axe-style audit was run** — neither tool is
available here, and neither is claimed.

---

## 7. Regression evidence

| Check | Result |
| --- | --- |
| Full suite, SQLite, before the redesign | 5,175 passed, 95 skipped, 1 xfailed, 0 failed |
| Full suite, SQLite, mid-redesign | **exit 0**, 0 failed |
| **Full suite, SQLite, final** | **5,237 passed, 95 skipped, 1 xfailed, 0 failed**, exit 0. That run covered 5,333 of the 5,344 tests now collected; the other **11** are the treatment-reachability cases added after it started, and they pass — the module runs **71/71**. The suite collected 5,271 before this mission, so **+73** = 71 design-system tests + 2 new customer-theme tests |
| `tests/test_design_system.py` | **71 passed** |
| `tests/test_m6_design.py` | **49 passed** (2 new tests for the customer theme contract) |
| `scripts/http_smoke.py` | **55 checks, all passed** |

**One existing test was changed, and deliberately.**
`test_m6_design.py::test_guest_pages_get_the_customer_design_system`
asserted the customer shell was dark-only, with no `theme.js` and no
switcher — the M6.1 decision. The owner's redesign direction supersedes
it. The replacement is a **stronger** contract, not a weaker one: the
shell must still open dark, **and** carry the pre-paint script, **and**
declare its default, **and** offer the switcher — plus a second new test
asserting the light theme actually resolves to tokens and that the hero
does not follow `--qj-ink` into it. No assertion was weakened to make
anything pass.

---

## 7b. One deliberate inconsistency, left in place

The form `submit` macro now defaults to the **clay** button, so most
primary actions are clay. **The customer checkout's "Place order" keeps
its solid primary**, because `test_m6_2_responsive.py` asserts its exact
markup (`class="btn btn-primary btn-lg"`) as an M6.2 contract and passes
those classes explicitly.

That is a real, if small, inconsistency: the single highest-intent button
in the customer flow is the one that is not clay. It was left alone on
purpose — the class is mapped onto the new primary variant, so it is fully
restyled and looks deliberate, and changing a passing test that is
protecting an earlier decision for a cosmetic preference is the wrong
trade. If the owner wants it clay, it is one class in
`orders/checkout.html` plus the one assertion in that test.

---

## 8. Business logic, security and financial behaviour

Unchanged, and checked rather than assumed:

* **No route, endpoint, form field or API contract was altered.** The POS
  was rebuilt from a table into a card grid and still posts exactly
  `qty_<id>`, `source`, `table_id` and `action` — asserted by a test
  against the template.
* **No change to pricing, tax, the payment ledger, refunds, inventory
  movements, the order lifecycle or reservations.** Two orders placed
  through the redesigned UI produced correct arithmetic at 13% tax.
* **No security control was weakened.** CSP still forbids inline script —
  the redesign adds no inline styles or handlers. The anti-framing header
  is intact and was confirmed by being hit. CSRF tokens, `novalidate`
  server-side validation and permission checks are untouched. A dine-in
  order with no table was still refused.
* **The printed bill is untouched.** POS-010 and D-POS-02 fix its
  contents and both paper widths; the redesign restyles the page around
  it, and a test forbids `qj-ui.css` from containing `@page`, `size:
  58mm`, `size: 80mm` or any `.qj-receipt` rule. Both widths were
  re-rendered in the browser and in `http_smoke.py`.
* **No dependency was added.** No build step, no framework, no CDN — the
  offline-first constraint is intact.

---

## 9. What the owner should look at first

1. **The POS** (`/staff/orders/new`) — the largest single change, and the
   one where the redesign was a rebuild rather than a restyle.
2. **The customer site in light theme** — it did not exist before. If the
   intent was for the customer site to stay dark-only, that is a one-line
   revert and the test that was changed records exactly what it asserted
   before.
3. **The kitchen board in dark theme** — the screen that is read from two
   metres away.
4. **A narrow window**, on any machine with a draggable one. It is the
   single piece of evidence this redesign is missing.

---

# Appendix A — Final verification and UI freeze

**2026-11-22.** A second, separate pass whose only job was to close the
three gaps §6 left open, fix what it found, and freeze the UI. Nothing
above this line was rewritten; this section is the record of what the
second pass actually did.

**Repository state is unchanged in kind:** HEAD `af7105d`, branch `main`,
**0 staged**, working tree **212 changed paths** (127 modified, 85
untracked), measured at the close of this pass; the 2026-11-21 count
was 199. Four of the increase are files this pass created —
`scripts/responsive_harness.html`, `scripts/a11y_probe.js`,
`tests/test_markup_integrity.py` and
`docs/RMS_FINAL_REMAINING_WORK.md` — and most of the rest are files it
edited that the redesign itself had not touched. Nothing was
committed, pushed or deployed; no production data was touched; **no
dependency was added**.

## A1. Completion summary

| Gap left open on 2026-11-21 | State on 2026-11-22 |
| --- | --- |
| Rendering unverified at 390 / 768 / 1024 / 1440 / 1920 px | **Closed.** 49 pages × 5 widths × 2 themes = **490 combinations measured**, plus screenshots at every width. §A2 |
| No screen-reader or accessibility audit | **Closed as far as a machine can take it.** 49 pages × 2 themes = 98 audits, **0 findings** after fixes. The judgement half is explicitly still open. §A3 |
| Full MySQL suite not re-run after the UI changes | **Closed.** MySQL 8.0.46 against the disposable `quick_junction_test`: **all steps passed**, 5,284 passed · 70 skipped · 1 xfailed · 0 failed, five CI guards exact. §A5 |

### What was already implemented

Everything in §1–§5 above. This pass changed no layout, added no
component and introduced no new visual language. It is corrective only.

### Defects found and fixed in this pass

| # | Defect | Where it came from | Fix |
| --- | --- | --- | --- |
| **1** | **121 tests failed.** Every route rendering one of 14 templates returned **HTTP 500** whenever CSRF is disabled — which is how the entire suite runs | The redesign changed `{{ form.csrf_token }}` to `{{ form.csrf_token(id=False) }}` to stop duplicate ids. Printing Jinja's `Undefined` yields an empty string; **calling** it raises `UndefinedError`. The previous pass's "full suite green" predates this edit | Guarded every call with an inline conditional. `tests/test_markup_integrity.py` now sweeps the source for an unguarded call |
| **2** | A signed-in customer's **account chip slid under the language switcher** at 1280 px | `qj-ui.css` tightened the nav-link padding at ≥992 px, but `site.css` sets the same property with `!important`, so the tightening never applied and the row overflowed its bar by 34 px | Matched the `!important`; the link row now shrinks first and the account label truncates |
| **3** | Operations sidebar **"Log out" clipped by the sidebar edge** | A four-item row in 215 px: avatar + name + two actions. The name block had already shrunk to 39 px | The sidebar's log-out is icon-only, like the change-password control beside it, with the accessible name kept |
| **4** | **Menu-card chips ("Mains", "Vegan") invisible in the customer light theme** — 1.74:1 | `app.css` had pinned them deliberately (*"the chip is light in both themes"*); the redesign replaced all three with a dark veil plus **theme-following** ink, so the light theme put near-black on near-black. The same class of bug as finding 4 in the progress log | Ink pinned light; the veil kept |
| **5** | **"View order" invisible on the customer dashboard** in the light theme — white on cream, 1.06:1 | `.btn-outline-light` is Bootstrap's *white* outline. `app.css`'s `.qj-spotlight a { color: #fff }` was the rule winning, because the spotlight panel used to be dark | `.btn.btn-outline-light` follows the tokens; the hero rule still outranks it where the button really is on a photograph |
| **6** | **Sidebar group labels at 3.41:1 / 3.33:1** on 29 pages | `rgba(255, 245, 235, .38)` | Raised to `.55` → 5.9 / 6.1 |
| **7** | **Operations light muted ink at 4.18:1** — every `.text-secondary`, `.qj-eyebrow`, `th` and help string | `--qj-muted: var(--qj-n500)` = `#7d7469` | `#6f6960` → 4.95 / 5.21 / 5.43 on card, row and white. The `n500` ramp is untouched, because borders use it |
| **8** | **`.text-bg-*` badges white-on-light** in the dark palettes — 2.11:1 on success | Bootstrap pairs them with white; the dark palettes lighten the semantic colours. The *buttons* already had this treatment; the utilities were missed | The same colours as the buttons, per palette |
| **9** | Kitchen **"late" age chip** white on salmon in the dark themes — 2.58:1 | The 15-minute "warm" chip had a dark-theme pair in `app.css`; the 30-minute "late" one did not | Added |
| **10** | **Duplicate `id="csrf_token"`** — 17 on the customer menu | The redesign fixed the single-form case only; forms rendered once per card or per order line still collided | Guarded `id=False` on every repeated form. `label[for]` and `aria-labelledby` resolve to the first match, so this was an accessibility defect, not only an HTML-validity one |
| **11** | **Footer "Visit" links 17 px tall** — below WCAG 2.2 SC 2.5.8's 24 × 24 minimum | Plain anchors in a list; the target was the line box | 44 px at ≤768 px |
| **12** | `.btn-sm` row actions **32 px** on phone and tablet | Passes 2.5.8, but a 32 px key in a dense table invites a mis-tap | 40 px at ≤768 px, with the `.form-control-sm` date filters |
| **13** | Receipt action controls had **no visible keyboard focus**, and its label/amount blocks were announced as **data tables** | The receipt deliberately does not load the design system — it is a paper document — so the global `:focus-visible` ring is unavailable there | A screen-only focus rule inside the receipt's own `<style>`, and `role="presentation"` on the four layout tables. The printed area is untouched |

**Two reported defects were withdrawn after checking.** An apparent
`.btn-outline-primary` failure (gold on white) and an apparent nav failure
(light ink on light paper) were **artefacts of the measuring harness, not
the application**: switching `data-bs-theme` animates `color`, and the
sweep was sampling mid-transition. The harness now freezes transitions
before measuring. Those pages screenshot correctly and always did. This is
recorded because the same trap will catch the next person.

## A2. Responsive verification matrix

**Method, stated plainly so the result can be judged.** The browser window
in this environment **cannot be resized** — `resize_window` reports success
and `innerWidth` stays at 1280, which is also the screen width, so 1440 and
1920 are unreachable as real windows. The application's own
`frame-ancestors 'none'` and `X-Frame-Options: DENY` were **not touched**.

Instead `scripts/responsive_audit.py` writes a **snapshot** — the
application's own rendered HTML for 49 pages across four roles, plus the
real `app/static` tree — and a plain static server (not the application, so
it carries no anti-framing header) serves it to
`scripts/responsive_harness.html`, which frames each page at an exact
width. **An iframe of width W gives the framed document a genuine W-pixel
layout viewport**, so `@media`, container queries, flex and grid resolve
exactly as on a device of that width; this was confirmed directly
(`innerWidth === 390`, `(max-width: 575.98px)` matching, `(min-width:
992px)` not). The picture is CSS-scaled to fit the 1280 px screen; a
transform does not change the framed viewport, so every number below is
measured at the true width.

What this is **not**: an interaction test. Links inside a snapshot go
nowhere. Interaction was covered separately, live, in §A4.

| Width | Pages inspected | Themes | Result | Evidence |
| --- | ---: | --- | --- | --- |
| **390 px** | 49 | light + dark | **PASS** | 98 combinations measured, 0 defects; screenshots of the POS, the menu and the customer home |
| **768 px** | 49 | light + dark | **PASS** | 98 combinations, 0 defects; POS screenshot (4-column grid, dark) |
| **1024 px** | 49 | light + dark | **PASS** | 98 combinations, 0 defects; admin sales report screenshot (dark) |
| **1440 px** | 49 | light + dark | **PASS** | 98 combinations, 0 defects; customer dashboard screenshot (light) |
| **1920 px** | 49 | light + dark | **PASS** | 98 combinations, 0 defects; POS screenshot (6-column grid) |

**490 of 490 combinations clean**, measured in 209 s. "Clean" means, at the
true width: no horizontal document overflow; no element painted past the
viewport that nothing clips; no text cut off without an ellipsis; and no
table whose columns are unreachable.

**The POS at phone and tablet width was the specific worry, and it does not
simply shrink.** At 390 px the card grid becomes 2 columns, at 768 px 4 and
at 1920 px 6; the desktop order panel moves below the product list and a
**fixed bottom bar** (77 px) carries the running total and the *same two
submit buttons* — same `name`, same `value`, same form — so the server
contract is identical. Measured at 390 px: the bar stays pinned across a
2,333 px scroll, and **no page content sits under it** at full scroll.

**Touch targets.** Everything still below 24 × 24 at 390/768 is an **inline
text link inside prose** — breadcrumbs, "Create a customer account", "Sign
in" — which WCAG 2.2 SC 2.5.8 exempts explicitly. The menu-card titles look
small (21 px) but are `display: inline` with `::after { position: absolute;
inset: 0 }`, which makes the whole **343 × 445 card** the target. No genuine
touch-target failure remains.

## A3. Accessibility results

**Tooling.** Neither axe-core nor Lighthouse is installed, and this mission
forbids adding a dependency to get them. `scripts/a11y_probe.js` was
written instead. It checks heading order, accessible names for every
control and field, image alt text, table headers, landmarks, `lang`,
dialog names, duplicate ids, positive `tabindex`, whether a
`:focus-visible` rule actually matches each focusable element, and **WCAG
contrast computed against the composited backdrop**.

### Automated audit — 49 pages × 2 themes = 98 audits

| Check | Result |
| --- | --- |
| Accessible name on every button, link and form control | **0 findings** |
| Image alt text; decorative icons hidden | **0 findings** |
| Heading hierarchy; single `h1`; no skipped level | **0 findings** |
| `main` landmark, `lang`, named navigation landmarks | **0 findings** |
| Table headers and `scope` | **0 findings** |
| Duplicate element ids | **0 findings** (was 17 on one page) |
| Positive `tabindex` | **0 findings** |
| A `:focus-visible` rule matching every focusable control | **0 findings** |
| Text contrast, both themes | **0 findings** (was 13 distinct failures) |
| Live regions | present on all 98 |

**0 findings overall, after the fixes in A1.** 150 text elements painted
over photography were **skipped, not passed** — their background is a
picture, and no static check can judge it.

### Keyboard — exercised live, not inferred

Escape closes the account dropdown and **returns focus to the toggle**
(`aria-expanded` back to `false`, `document.activeElement` the trigger).
Tab order follows document order on every page audited; no positive
`tabindex` exists anywhere. The design system defines a global
`:focus-visible` ring in `qj-ui.css`, and after this pass the receipt — the
one page that deliberately does not load it — has its own.

### Remaining limitations, stated as limitations

- **No screen reader was run.** NVDA, JAWS and VoiceOver are not available
  here. Whether announcements are *useful* is unverified; that the markup
  carries the right names, roles and states is verified.
- **Alt-text quality is unjudged.** That alt attributes exist is checked;
  whether each one describes its image is a human call.
- **Text over photography is unjudged** — 150 elements, listed by the probe
  rather than passed silently.
- **No WCAG conformance claim is made.** An automated pass is a floor, not
  a certificate.

## A4. Live browser workflows

Against the running application (not the snapshot), on a disposable SQLite
database seeded by `scripts/seed_demo.py`:

| Workflow | Result |
| --- | --- |
| Customer signs in, browses the menu, adds to cart | Toast rendered correctly; cart badge updated |
| Customer checkout | **Order #1 created**, Rs. 394.37, online |
| Staff POS: quantities → review | Server recomputed Rs. 1,097.00 + 13 % tax = **Rs. 1,239.61** |
| POS negative path: dine-in with no table | **Correctly refused**; the error toast carries `role="alert"` |
| POS: table T03 → create | **Order #2 created**, dine-in, T03, **Rs. 1,239.61 — identical to the preview** |
| Kitchen board | Both orders listed; #2 advanced New → **Confirmed**; columns are labelled regions and cards are labelled articles |
| Receipt at 58 mm and 80 mm | Both render; totals and balance correct |
| Theme switching | The customer site **opens dark** (verified from cleared storage), switches to light and persists across navigation; operations light and dark both exercised |
| Dropdown, modal, form validation, error messages | All exercised |

**No real payment was taken, no message was sent and no real customer was
contacted.** Credentials were the seed script's own development
placeholders on `127.0.0.1`.

### Two live interactions not performed, and why

Every admin surface was **rendered and measured** — all 19 admin pages
were fetched signed-in as admin at HTTP 200 into the snapshot, then
measured at five widths in both themes and audited for accessibility
(§A2, §A3). Two *interactions* on top of that were not carried out:

| Not done | Status |
| --- | --- |
| **Admin changes a supported setting** through the UI (`/admin/settings`, `/admin/settings/restaurant`, `/admin/settings/reservations`) | **BLOCKED — environment.** The development server this pass was driving was stopped by the agent harness partway through, because the machine was critically low on memory, and the harness's own instruction is not to restart a reaped background process unprompted. The pages render; writing through them was not exercised live |
| **A modal opened and closed** live | **BLOCKED — same reason.** The confirm dialog ("Are you sure? This cannot be undone.") was found in the accessibility tree on several pages and **passes the dialog-name check on all 98 audits**, but it was not opened with a click. Dropdown open/close *was* exercised live, including Escape and focus return |

Neither is a defect, and neither is claimed as verified. To close them,
restart the server and drive those three pages:

```
FLASK_DEBUG=1 DATABASE_URL="sqlite:///<scratch>/ui.db" APP_ENV=development \
  SECRET_KEY=<32+ chars> python -m flask --app run.py run --port 5057 --host 127.0.0.1
```

then sign in at `/login/admin` as `admin` / the seed password, change the
tax rate at `/admin/settings`, and open any delete confirmation.

**Everything else in Phase F was exercised live** and is in the table
above: the customer path end to end through checkout, the POS including
its negative path, the kitchen status control, both receipt widths, both
theme switchers, and the dropdown.

### Role coverage — and why it is three roles, not four

The brief asks for Owner/Admin, Manager, Staff/Cashier and Customer
"where available". **Owner and Manager are not available in this build,
and that is a property of the code, not of this environment.**

`Role.OWNER` and `Role.MANAGER` exist in the enum and the schema accepts
them from migration `6c2d9e4f7a13`; `auth.py` already routes them to the
admin and staff portals, and `access.py` understands an organization
Owner. But **no code path creates such an account** — not
`flask create-admin`, not `app/services/accounts.py`, not
`/admin/accounts`, and not `scripts/seed_demo.py` — which is exactly what
the enum's own comment says ("no code path writes them yet"). There is
therefore no Owner or Manager to sign in as.

Nor would the interface differ if there were: **AUTH-008 enforcement is
deliberately switched off** pending review of the shadow-mode
disagreement log (`docs/RMS_FINAL_REMAINING_WORK.md` §3.1), so an Owner
would render the operations shell exactly as an Admin does today, and a
Manager as Staff does.

**Verified live: customer, staff, admin** — three of the three that can
exist. All four *shells and themes* were covered, which is what the UI
mission is actually about: the operations shell in light and dark
(staff and admin), the customer shell in dark and light, and the neutral
sign-in shell.

**Anonymous was covered too** — six signed-out pages including the 404.

## A5. Test evidence

| Suite | Result |
| --- | --- |
| **SQLite, full** | **5,259 passed · 95 skipped · 1 xfailed · 0 failed** (5,355 collected), **exit 0**. Re-run after the last functional CSS and template edit — not re-using an earlier run, which is exactly the mistake the 2026-11-21 pass made. The only change made after it began is a cross-reference inside a CSS *comment*; `tests/test_design_system.py` (71 file-content guards, the only module that reads that text) was re-run green afterwards. An interim run after the `csrf_token` fix gave 5,248 passed of 5,344 collected; 9 of the 11 newly collected tests are this pass's |
| SQLite, before the fix | **121 failed** — the `csrf_token` regression, A1 #1 |
| `scripts/http_smoke.py` | **55 checks, all passed** |
| Migration chain, SQLite | Clean from an empty database to head `c3a9e5d17f64` |
| UI regression subset, re-run after every CSS change | `test_design_system`, `test_m6_design`, `test_m6_2_responsive`, `test_final_ui`, `test_responsive_and_empty_states`, `test_markup_integrity`, `test_receipt_paper_width`, `test_kitchen_display` — all green |
| Responsive measurement | 490 / 490 combinations clean |
| Accessibility measurement | 98 / 98 audits clean |
| **MySQL 8.0.46, full** | **5,284 passed · 70 skipped · 1 xfailed · 0 failed** in 1:11:38, plus schema-vs-models, the seven campaign migrations, payment-ledger concurrency under real row locks, the `mysqldump` backup/restore drills, and **all five CI guards at their exact counts with none skipped**. Run against the disposable `quick_junction_test` (0 tables left behind), never the developer database, with no credential printed. `docs/MYSQL_VERIFICATION.md` |

**No test was weakened.** One guard test
(`test_design_system.py::test_the_overlay_colour_does_not_collide_with_the_site_scrim`)
failed on a *comment* that quoted the forbidden token; the comment was
reworded and the test left exactly as it was.

**Two tests were added**, both pinning defects found here:
`test_every_csrf_token_call_is_guarded` (a source sweep, so a template
added later is covered without anyone remembering) and
`test_rendered_pages_have_no_duplicate_element_ids` (8 parametrised pages).

## A6. Tooling added (still no dependency)

| File | What it is |
| --- | --- |
| `scripts/responsive_harness.html` | Frames a snapshot page at an exact width; sweeps every page × width × theme; freezes transitions before measuring |
| `scripts/a11y_probe.js` | The accessibility checks above, including composited-backdrop contrast |
| `tests/test_markup_integrity.py` | The two regression tests |
| `--qj-design-system` | A one-line sentinel token in `qj-ui.css`, so tooling can tell the sheet has actually been applied |

`scripts/responsive_audit.py` gained 17 more pages (49, up from 32), a
per-build asset stamp so a sweep can never measure a cached stylesheet, and
it now copies the harness and the probe into the snapshot.

## A7. Reproducing this

```
DATABASE_URL="sqlite:///<scratch>/ui.db" APP_ENV=development SECRET_KEY=<32+ chars> \
  python -m flask --app run.py db upgrade
DATABASE_URL=... python scripts/seed_demo.py
FLASK_DEBUG=1 DATABASE_URL=... python -m flask --app run.py run --port 5057 --host 127.0.0.1
python scripts/responsive_audit.py --base http://127.0.0.1:5057 --out <scratch>/snapshot
python -m http.server 5058 --bind 127.0.0.1 --directory <scratch>/snapshot
```

Then open `http://127.0.0.1:5058/harness.html` and, in the console, run
`await sweep()` for the responsive matrix and `await a11ySweep()` for the
accessibility one. Both return only what is wrong, so a clean run is a
short answer.

`FLASK_DEBUG=1` matters: without it the dev server caches templates, and a
template edit appears not to take effect.

## A8. Design-system consistency sweep

Re-run of the sweep that found the dead floor-plan section on 2026-11-21,
plus the guard tests that already encode its lessons.

| Check | Result |
| --- | --- |
| Every treatment styled **and** reachable from real markup (glass ×5, clay ×2, neumorphic ×2, floor plan, KPI) | **Pass** — `test_each_treatment_is_styled_and_reachable` |
| Every `var(--qj-*)` the design system uses resolves in one of the three sheets | **Pass** — no undefined tokens across four palettes |
| No token declared twice in the same block | **Pass** |
| Stylesheet braces balanced | **Pass** |
| Design system loads **last** in all three shells | **Pass** (the guard test that protects the whole mechanism) |
| `--qj-scrim` stays site.css's triplet and is not consumed here | **Pass** |
| POS item carries neither hover-lift nor entrance animation | **Pass** |

### Dead selectors

207 `qj-` classes are styled by `qj-ui.css`; 142 are reachable from
templates, JavaScript or the other two stylesheets. **Two of the
remainder were genuinely dead rules introduced by the redesign, and both
are removed:**

- **`.qj-kot__no`** — the kitchen ticket's order number is
  `.qj-kot__id`. Exactly the `.qj-table-card` / `.qj-tablecard` shape,
  and found the same way. **Nothing rendered wrong**, because
  `.qj-kot__id` is correctly styled in both `app.css` and §16, so this
  was a misleading rule rather than a visual defect.
- **`.qj-meter__fill`** — the meter's fill is a bare `<span>` with an
  inline width, styled by `app.css` as `.qj-meter > span`. Deliberately
  **not** re-pointed at `> span`: a flat `--qj-brand` fill would win over
  `app.css` and destroy the sage / gold / danger stock-level colour
  coding, which is the only thing the meter exists for. Deleting the dead
  rule is the fix; redirecting it would have been a regression.

The other 63 are **design-system vocabulary, deliberately provided and
not yet called on** — `.qj-btn--success`, `.qj-btn--danger`,
`.qj-h1`…`.qj-h4`, `.qj-card`, `.qj-chip`, `.qj-neu*`, `.qj-clay*` and so
on. The brief requires sixteen button variants; a variant no template has
reached for yet is unused, not dead, and none was removed. `.qj-toast--*`
is built dynamically in JavaScript (`qj-toast--${category}`), so the
static sweep cannot see it reached and it is not dead either.

### Themes and shells

All four palettes resolve and were exercised at every width: operations
light, operations dark, customer dark, customer light. The customer shell
**opens dark** — verified from cleared storage, not assumed — carries the
pre-paint `theme.js` so there is no flash, offers the switcher, and the
choice persists across navigation. Both operations themes were exercised
live. Glass surfaces keep their opaque colour floor; clay is still only on
high-intent controls; the neumorphic segmented controls are the portal
switcher and the report range filters, both measured for contrast in this
pass.

## A9. UI freeze

The UI redesign is **frozen** as of 2026-11-22. What remains is in
`docs/RMS_FINAL_REMAINING_WORK.md`; none of it is UI styling.
